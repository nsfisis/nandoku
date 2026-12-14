use std::collections::{HashMap, HashSet};
use std::f64::consts::PI;

use crate::ops::{Error, RULER_UNITS};
use crate::path::{self, Pt, Seg};
use crate::exact;
use crate::read::{Reading, Trail, STRAIGHT};

pub mod geom {
    use super::*;

    pub fn bez(s: &Seg, t: f64) -> Pt {
        let mt = 1.0 - t;
        let a = mt * mt * mt;
        let b = 3.0 * mt * mt * t;
        let c = 3.0 * mt * t * t;
        let d = t * t * t;
        [a * s[0][0] + b * s[1][0] + c * s[2][0] + d * s[3][0], a * s[0][1] + b * s[1][1] + c * s[2][1] + d * s[3][1]]
    }

    pub fn d1(s: &Seg, t: f64) -> Pt {
        let mt = 1.0 - t;
        let a = 3.0 * mt * mt;
        let b = 6.0 * mt * t;
        let c = 3.0 * t * t;
        [
            a * (s[1][0] - s[0][0]) + b * (s[2][0] - s[1][0]) + c * (s[3][0] - s[2][0]),
            a * (s[1][1] - s[0][1]) + b * (s[2][1] - s[1][1]) + c * (s[3][1] - s[2][1]),
        ]
    }

    pub fn d2(s: &Seg, t: f64) -> Pt {
        let mt = 1.0 - t;
        [
            6.0 * (mt * (s[2][0] - 2.0 * s[1][0] + s[0][0]) + t * (s[3][0] - 2.0 * s[2][0] + s[1][0])),
            6.0 * (mt * (s[2][1] - 2.0 * s[1][1] + s[0][1]) + t * (s[3][1] - 2.0 * s[2][1] + s[1][1])),
        ]
    }

    // N(t) = x'y'' - y'x'' : the numerator of the signed curvature. Quadratic in t.
    pub fn ncurv(s: &Seg, t: f64) -> f64 {
        let a = d1(s, t);
        let b = d2(s, t);
        a[0] * b[1] - a[1] * b[0]
    }

    // Coefficients of N(t) = A t^2 + B t + C, obtained exactly from three samples.
    pub fn ncoef(s: &Seg) -> [f64; 3] {
        let n0 = ncurv(s, 0.0);
        let nh = ncurv(s, 0.5);
        let n1 = ncurv(s, 1.0);
        let c = n0;
        let b = 4.0 * nh - 3.0 * n0 - n1;
        let a = n1 - n0 - b;
        [a, b, c]
    }

    // Parameters in (0,1) where the curvature changes sign.
    pub fn inflections(s: &Seg) -> Vec<f64> {
        let [a, b, c] = ncoef(s);
        let scale = exact::max([a.abs(), b.abs(), c.abs()]).unwrap();
        if scale < 1e-300 {
            return vec![];
        }
        let mut roots = Vec::new();
        if a.abs() < 1e-12 * scale {
            if b.abs() > 1e-12 * scale {
                roots.push(-c / b);
            }
        } else {
            let disc = b * b - 4.0 * a * c;
            if disc > 0.0 {
                let sq = disc.sqrt();
                roots.push((-b - sq) / (2.0 * a));
                roots.push((-b + sq) / (2.0 * a));
            }
        }
        let eps = 1e-6;
        roots.retain(|&t| t > eps && t < 1.0 - eps);
        // keep only genuine sign changes
        roots.retain(|&t| {
            let h = 1e-4;
            let lo = ncurv(s, exact::max2(t - h, 0.0));
            let hi = ncurv(s, exact::min2(t + h, 1.0));
            lo * hi < 0.0
        });
        roots.sort_by(|p, q| p.partial_cmp(q).unwrap());
        roots.dedup();
        roots
    }

    pub fn tangent_angle(s: &Seg, t: f64) -> f64 {
        let mut v = d1(s, t);
        if v[0].hypot(v[1]) < 1e-12 {
            // degenerate control point: look a hair to the inside
            let t2 = if t < 0.5 { t + 1e-5 } else { t - 1e-5 };
            v = d1(s, t2);
            if v[0].hypot(v[1]) < 1e-12 {
                let p = bez(s, exact::min2(t + 1e-3, 1.0));
                let q = bez(s, exact::max2(t - 1e-3, 0.0));
                v = [p[0] - q[0], p[1] - q[1]];
            }
        }
        v[1].atan2(v[0])
    }

    pub fn wrap(mut a: f64) -> f64 {
        while a > PI {
            a -= 2.0 * PI;
        }
        while a < -PI {
            a += 2.0 * PI;
        }
        a
    }
}

// ---------------------------------------------------------------------------
// The trail of the pen, from a curve (the one <path> of an SVG file).
//
// The curve is known exactly, so there is little to do: it is walked in small
// steps, the straight strokes are the straight segments, the tips are the
// joints where the curve turns right round, and the places where the line
// crosses itself are found by looking.  What the trail says is read in
// read.rs, the same as for a picture.
// ---------------------------------------------------------------------------
pub mod curve {
    use super::*;

    pub const CORNER: f64 = 45.0; // a joint that turns this much (deg) ends the start circle
    pub const TIP: f64 = 155.0; // a joint that turns this much is a tip
    pub const STEP: f64 = 0.05; // the curve is walked in steps of this (U) ...
    pub const STRIDE: f64 = 0.25; // ... and the straight strokes in steps of this

    /// how long a segment is, walked in 16 steps
    fn length16(s: &Seg) -> f64 {
        exact::sum((0..16).map(|k| {
            let a = geom::bez(s, k as f64 / 16.0);
            let b = geom::bez(s, (k + 1) as f64 / 16.0);
            (b[0] - a[0]).hypot(b[1] - a[1])
        }))
    }

    // segs: the one stroke, [[p0, p1, p2, p3], ...], y up.
    // stroke: the line width it is drawn with (a quarter of a unit if not given)
    pub fn trail(segs: &[Seg], stroke: Option<f64>) -> Result<Trail, Error> {
        if segs.is_empty() {
            return Err(Error("the curve is empty".to_string()));
        }
        let flat: Vec<bool> = segs.iter().map(path::straight).collect();
        let lens: Vec<f64> = segs.iter().map(length16).collect();
        let ins: Vec<f64> = segs.iter().map(|s| geom::tangent_angle(s, 0.0)).collect();
        let outs: Vec<f64> = segs.iter().map(|s| geom::tangent_angle(s, 1.0)).collect();
        // at the start of segment g
        let jump: Vec<f64> = (1..segs.len()).map(|g| geom::wrap(ins[g] - outs[g - 1]) * 180.0 / PI).collect();

        let (ring, unit) = start(segs)?;

        // the points
        let mut px = vec![segs[0][0][0]];
        let mut py = vec![segs[0][0][1]];
        let mut last = Vec::new(); // the index of the last point of each segment
        for (g, s) in segs.iter().enumerate() {
            let steps = (lens[g] / ((if flat[g] { STRIDE } else { STEP }) * unit)).ceil();
            let n = std::cmp::max(steps as i64, 1);
            for k in 1..=n {
                let q = if k == n { s[3] } else { geom::bez(s, k as f64 / n as f64) };
                px.push(q[0]);
                py.push(q[1]);
            }
            last.push(px.len() - 1);
        }
        let mut len = vec![0.0];
        for i in 1..px.len() {
            len.push(len[i - 1] + (px[i] - px[i - 1]).hypot(py[i] - py[i - 1]));
        }
        let mut first = vec![0];
        first.extend_from_slice(&last[..last.len() - 1]);

        // straight strokes: straight segments on end, long enough to be seen as such
        let mut straight = vec![false; px.len()];
        let mut g = 0;
        while g < segs.len() {
            if !flat[g] {
                g += 1;
                continue;
            }
            let mut h = g;
            while h + 1 < segs.len() && flat[h + 1] && jump[h].abs() < 1.0 {
                h += 1;
            }
            if len[last[h]] - len[first[g]] >= STRAIGHT * unit {
                for i in first[g]..=last[h] {
                    straight[i] = true;
                }
            }
            g = h + 1;
        }

        // tips: where the curve turns right round.  The pen was "at the tip" from
        // where its way up and its way back part company
        let width = match stroke {
            Some(w) if w > 0.0 => w,
            _ => unit / 4.0,
        };
        let tips: Vec<[usize; 3]> = (1..segs.len())
            .filter(|&k| jump[k - 1].abs() >= TIP)
            .map(|k| {
                let t = last[k - 1] as isize;
                let mut d = 1isize;
                while t - d - 1 >= 0
                    && ((t + d + 1) as usize) < px.len()
                    && len[t as usize] - len[(t - d) as usize] < 3.0 * unit
                    && (px[(t + d) as usize] - px[(t - d) as usize]).hypot(py[(t + d) as usize] - py[(t - d) as usize])
                        < width
                {
                    d += 1;
                }
                [(t - d) as usize, t as usize, (t + d) as usize]
            })
            .collect();

        // (the way up to a tip and the way back run so close that a shaky hand
        // makes them cross: that is no crossing)
        let xs: Vec<[usize; 2]> = meets(&px, &py, &len, unit)
            .into_iter()
            .filter(|&[i, j]| !(len[j] - len[i] < 3.0 * unit && tips.iter().any(|&[_, t, _]| i <= t && t <= j)))
            .collect();

        Ok(Trail { px, py, len, straight, tips, meets: xs, unit, width, from: last[ring - 1], grain: 0.0 })
    }

    // The start circle: everything up to the first corner.
    // -> [how many segments it is, the unit]
    pub fn start(segs: &[Seg]) -> Result<(usize, f64), Error> {
        let ring = (1..segs.len())
            .find(|&g| {
                (geom::wrap(geom::tangent_angle(&segs[g], 0.0) - geom::tangent_angle(&segs[g - 1], 1.0)) * 180.0 / PI)
                    .abs()
                    >= CORNER
            })
            .unwrap_or(segs.len());
        let turned = exact::sum((0..ring).map(|g| turning(&segs[g]))).abs();
        if turned < 230.0 {
            return Err(Error(format!(
                "the line does not start with a circle (its first stroke turns {} degrees)",
                exact::fmt_f(turned, 0)
            )));
        }
        let len = exact::sum(segs[..ring].iter().map(length16));
        if len <= 1e-9 {
            return Err(Error("the start circle has no size".to_string()));
        }
        Ok((ring, len / RULER_UNITS as f64))
    }

    // how much a segment turns from end to end (degrees, signed)
    pub fn turning(s: &Seg) -> f64 {
        if path::straight(s) {
            return 0.0;
        }
        let a: Vec<f64> = (0..=24).map(|k| geom::tangent_angle(s, k as f64 / 24.0)).collect();
        exact::sum(a.windows(2).map(|w| geom::wrap(w[1] - w[0]))) * 180.0 / PI
    }

    // where the line crosses itself: [[i, j], ...], i < j
    pub fn meets(px: &[f64], py: &[f64], len: &[f64], unit: f64) -> Vec<[usize; 2]> {
        // (the cells of the grid, in the order they were first come to)
        let mut cell_of: HashMap<(i64, i64), usize> = HashMap::new();
        let mut grid: Vec<Vec<usize>> = Vec::new();
        for i in 0..px.len().saturating_sub(1) {
            let (x0, x1) = (exact::min2(px[i], px[i + 1]), exact::max2(px[i], px[i + 1]));
            let (y0, y1) = (exact::min2(py[i], py[i + 1]), exact::max2(py[i], py[i + 1]));
            for cx in ((x0 / unit).floor() as i64)..=((x1 / unit).floor() as i64) {
                for cy in ((y0 / unit).floor() as i64)..=((y1 / unit).floor() as i64) {
                    let n = grid.len();
                    let k = *cell_of.entry((cx, cy)).or_insert(n);
                    if k == n {
                        grid.push(Vec::new());
                    }
                    grid[k].push(i);
                }
            }
        }
        let mut seen: HashSet<(usize, usize)> = HashSet::new();
        let mut out: Vec<[usize; 2]> = Vec::new();
        for ids in &grid {
            if ids.len() < 2 {
                continue;
            }
            for (n, &i) in ids.iter().enumerate() {
                for &j in &ids[n + 1..] {
                    let (a, b) = if i < j { (i, j) } else { (j, i) };
                    if b - a < 2 || len[b] - len[a + 1] < 1e-9 || seen.contains(&(a, b)) {
                        continue;
                    }
                    seen.insert((a, b));
                    if let Some(r) = cross(px, py, a, b) {
                        out.push([
                            (a as i64 + r[0].round() as i64) as usize,
                            (b as i64 + r[1].round() as i64) as usize,
                        ]);
                    }
                }
            }
        }
        out.sort();
        (0..out.len())
            .filter(|&k| {
                let [i, j] = out[k];
                !(k > 0 && (out[k - 1][0] as i64 - i as i64).abs() <= 1 && (out[k - 1][1] as i64 - j as i64).abs() <= 1)
            })
            .map(|k| out[k])
            .collect()
    }

    // do the pieces of line from point a and from point b cross? -> [how far
    // along the one, how far along the other] (each piece owns its first end,
    // not its last, so that a crossing right on a point is found once)
    pub fn cross(px: &[f64], py: &[f64], a: usize, b: usize) -> Option<[f64; 2]> {
        let dx1 = px[a + 1] - px[a];
        let dy1 = py[a + 1] - py[a];
        let dx2 = px[b + 1] - px[b];
        let dy2 = py[b + 1] - py[b];
        let den = dx1 * dy2 - dy1 * dx2;
        if den.abs() < 1e-12 {
            return None;
        }
        let dx = px[b] - px[a];
        let dy = py[b] - py[a];
        let u = (dx * dy2 - dy * dx2) / den;
        let v = (dx * dy1 - dy * dx1) / den;
        let e = 1e-9;
        if u > -e && u < 1.0 - e && v > -e && v < 1.0 - e {
            Some([u, v])
        } else {
            None
        }
    }
}

// segs: the one stroke of a program -> what it says
pub fn decode(segs: &[Seg], stroke: Option<f64>) -> Result<Reading, Error> {
    Reading::new(curve::trail(segs, stroke)?)
}
