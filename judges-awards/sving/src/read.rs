// ---------------------------------------------------------------------------
// Reading.
//
// A program is read from the TRAIL of the pen: the line as the pen went along
// it, point by point, from the start circle to the end.  Where the trail
// comes from does not matter -- decode.rs takes it from the curve in an SVG
// file, raster.rs from the pixels of a picture -- and nothing here measures
// an angle against a threshold to decide what a stroke says.  The line is
// read by what the eye sees in it:
//
//   * straight strokes say nothing;
//   * a TIP (the pen went up to a point and came back the way it came) says
//     add / sub / in / out by the way it points;
//   * an EYE (the line crosses itself and goes round a small hole) says
//     mul / div by the side of the crossing the eye is on;
//   * a RING (a curved stroke that crosses a straight one) jumps to that
//     straight stroke: crossed twice it is jz, four times (it is wound
//     twice) it is call;
//   * a round TOP, BOTTOM, LEFT or RIGHT of the line is ∩ ∪ ( ): push (one
//     for every top in a row of them -- a row of tops has sharp valleys, a
//     flat stretch of line parts one row from the next), pop, load, store.
//
// "Round" is a matter of shape, not of size: a little way below a round top
// the line is wide already, further down it is not twice as wide again, and
// it does not turn sharply on the way over the top.  The point of a sharp
// corner fails all three.
// ---------------------------------------------------------------------------

use std::f64::consts::PI;

use crate::ops::{self, Error, Kind, Op, Side, SIDES};
use crate::exact;

//  px, py   the points of the line, in the order the pen came to them (y up)
//  len      how far along the line each point is
//  straight whether each point is on a straight stroke
//  tips     [[a, tip, b], ...]: the pen went from a up to a point and back to b
//  meets    [[i, j], ...]: the line crosses itself there (i < j)
//  unit     U, an eighth of the way round the start circle
//  width    how wide the line is drawn
//  from     the first point after the start circle
//  grain    how far off a point may be (a pixel in a picture, nothing on a curve)
pub struct Trail {
    pub px: Vec<f64>,
    pub py: Vec<f64>,
    pub len: Vec<f64>,
    pub straight: Vec<bool>,
    pub tips: Vec<[usize; 3]>,
    pub meets: Vec<[usize; 2]>,
    pub unit: f64,
    pub width: f64,
    pub from: usize,
    pub grain: f64,
}

#[derive(Debug, Clone)]
pub struct Event {
    pub at: usize,
    pub op: Op,
    pub arg: Option<i64>,
    pub glyph: String,
    pub x: f64,
    pub y: f64,
    pub aim: Option<usize>,
    pub upto: usize,
}

pub const STRAIGHT: f64 = 1.7; // a stretch this long (U) without a bend is a straight stroke
pub const EYE: f64 = 8.0; // the line meeting itself again within this much (U) has drawn an eye
pub const SHALLOW: f64 = 0.15; // a round top is measured this far (U) below its top
pub const DEEP: f64 = 0.4; // ... and this far
pub const ROUND: (f64, f64) = (1.2, 2.0); // how much wider it is there, if it is round,
pub const WIDE: f64 = 1.15; // ... and at least this wide (U); a sharp valley is narrower
pub const KINK: f64 = 72.0; // ... and the line does not turn more than this (deg) over the top
pub const FLAT: f64 = 1.2; // a valley this wide (U) just above its floor has a flat floor: it parts two pushes

pub struct Reading {
    pub prog: Vec<(Op, Option<i64>)>,
    pub partners: Vec<Option<usize>>,
    pub unit: f64,
    pub width: f64,
    pub events: Vec<Event>,
    pub px: Vec<f64>,
    pub py: Vec<f64>,
    pub len: Vec<f64>,
    pub tips: Vec<[usize; 3]>,
    pub meets: Vec<[usize; 2]>,
    straight: Vec<bool>,
    grain: f64,
    zones: Vec<(usize, usize)>,
    barred: Vec<bool>,
}

/// which of f and g are the heights and which the places across, for a side
#[derive(Clone, Copy)]
struct Axis {
    side: Side,
    upright: bool, // f is py and g is px
    sign: f64,
}

impl Reading {
    pub fn new(trail: Trail) -> Result<Reading, Error> {
        let mut r = Reading {
            prog: vec![],
            partners: vec![],
            unit: trail.unit,
            width: trail.width,
            events: vec![],
            zones: vec![(0, trail.from)],
            px: trail.px,
            py: trail.py,
            len: trail.len,
            straight: trail.straight,
            tips: trail.tips,
            meets: trail.meets,
            grain: trail.grain,
            barred: vec![],
        };
        r.read_tips();
        r.read_crossings()?;
        r.read_rounds();
        r.assemble();
        Ok(r)
    }

    // (positions are given the way a picture counts them: y downwards)
    fn fail_at(&self, msg: &str, i: usize) -> Error {
        Error(format!("{} at ({}, {})", msg, exact::fmt_f(self.px[i], 0), exact::fmt_f(-self.py[i], 0)))
    }

    // the first index at or beyond length s
    fn index_at(&self, s: f64) -> usize {
        let i = self.len.partition_point(|&v| !(v >= s));
        if i < self.len.len() {
            i
        } else {
            self.len.len() - 1
        }
    }

    fn side(&self, dx: f64, dy: f64) -> Side {
        SIDES[((dy.atan2(dx) / (PI / 2.0)).round() as i64).rem_euclid(4) as usize]
    }

    // nothing round is looked for between a and b, nor a little way either side
    fn zone(&mut self, a: usize, b: usize, margin: f64) {
        let z = (self.index_at(self.len[a] - margin * self.unit), self.index_at(self.len[b] + margin * self.unit));
        self.zones.push(z);
    }

    // ---- tips -----------------------------------------------------------------
    fn read_tips(&mut self) {
        for t in 0..self.tips.len() {
            let [f1, tip, f2] = self.tips[t];
            let s = self.side(
                self.px[tip] - (self.px[f1] + self.px[f2]) / 2.0,
                self.py[tip] - (self.py[f1] + self.py[f2]) / 2.0,
            );
            let op = ops::op_for(s, Kind::Cusp).unwrap();
            self.events.push(Event {
                at: tip,
                op,
                arg: None,
                glyph: ops::glyph(s, Kind::Cusp),
                x: self.px[tip],
                y: self.py[tip],
                aim: None,
                upto: 0,
            });
            self.zone(f1, f2, 0.5);
        }
    }

    // is the line straight where it passes index i? (looking a little way
    // either side, but not right at the crossing)
    fn straight_at(&self, i: usize) -> bool {
        let mut pts = Vec::new();
        for dir in [-1isize, 1] {
            let mut j = i as isize;
            while j >= 0
                && j <= self.px.len() as isize - 1
                && (self.len[j as usize] - self.len[i]).abs() <= 1.5 * self.unit
            {
                if (self.len[j as usize] - self.len[i]).abs() >= 0.4 * self.unit {
                    pts.push([self.px[j as usize], self.py[j as usize]]);
                }
                j += dir;
            }
        }
        if pts.len() < 4 {
            return false;
        }
        let (_, off) = line_through(&pts);
        off <= exact::max2(0.08 * self.unit, self.grain)
    }

    // ---- eyes and rings ---------------------------------------------------------
    fn read_crossings(&mut self) -> Result<(), Error> {
        let mut passes: Vec<usize> = self.meets.iter().flat_map(|m| m.iter().copied()).collect();
        passes.sort();
        // (the rings, in the order they were first come to)
        let mut rings: Vec<((usize, usize), Vec<(usize, usize)>)> = Vec::new();
        for m in 0..self.meets.len() {
            let [i1, i2] = self.meets[m];
            let between = passes.iter().filter(|&&i| i > i1 && i < i2).count();
            if between == 0 && (self.len[i2] - self.len[i1]) / self.unit < EYE {
                let n = (i2 - i1 + 1) as f64;
                let cx = exact::sum(self.px[i1..=i2].iter().copied()) / n;
                let cy = exact::sum(self.py[i1..=i2].iter().copied()) / n;
                let s = self.side(cx - self.px[i1], cy - self.py[i1]);
                let op = match ops::op_for(s, Kind::Curl) {
                    Some(op) => op,
                    None => {
                        return Err(
                            self.fail_at(&format!("an eye on the {} of the line means nothing: the one", s.name()), i1)
                        )
                    }
                };
                self.events.push(Event {
                    at: i1,
                    op,
                    arg: None,
                    glyph: ops::glyph(s, Kind::Curl),
                    x: self.px[i1],
                    y: self.py[i1],
                    aim: None,
                    upto: 0,
                });
                self.zone(i1, i2, 0.5);
                continue;
            }
            let s1 = self.straight_at(i1);
            let s2 = self.straight_at(i2);
            if s1 && s2 {
                continue; // two straight strokes crossing: nothing
            }
            // the stretch of curve that the ring is, from straight stroke to straight stroke
            let (ic, is) = if s1 { (i2, i1) } else { (i1, i2) };
            let mut a = ic;
            while a > 0 && !self.straight[a - 1] {
                a -= 1;
            }
            let mut b = ic;
            while b < self.px.len() - 1 && !self.straight[b + 1] {
                b += 1;
            }
            // a ring wound twice is crossed by its own way out: that is no jump
            if is >= a && self.len[is] - self.len[b] <= 6.0 * self.unit {
                continue;
            }
            if !(s1 || s2) {
                return Err(self.fail_at("two signs cross", i1));
            }
            match rings.iter_mut().find(|(k, _)| *k == (a, b)) {
                Some((_, xs)) => xs.push((ic, is)),
                None => rings.push(((a, b), vec![(ic, is)])),
            }
        }
        for ((a, b), mut xs) in rings {
            exact::sort_by(&mut xs, |x| x.0);
            let (ic, is) = xs[0];
            let lo = exact::min(xs.iter().map(|x| self.len[x.1])).unwrap();
            let hi = exact::max(xs.iter().map(|x| self.len[x.1])).unwrap();
            if hi - lo > 12.0 * self.unit {
                return Err(self.fail_at("a ring crosses more than one stroke: the ring", ic));
            }
            let op = match xs.len() {
                2 => Op::Jz,
                4 => Op::Call,
                n => {
                    return Err(self.fail_at(
                        &format!("a ring crosses a stroke {} times (2 is jz, 4 is call): the ring", n),
                        ic,
                    ))
                }
            };
            self.events.push(Event {
                at: ic,
                op,
                arg: None,
                glyph: (if op == Op::Call { "◎" } else { "○" }).to_string(),
                x: self.px[ic],
                y: self.py[ic],
                aim: Some(is),
                upto: 0,
            });
            self.zones.push((a, b));
        }
        Ok(())
    }

    fn f(&self, ax: Axis, i: usize) -> f64 {
        if ax.upright {
            self.py[i]
        } else {
            self.px[i]
        }
    }

    fn g(&self, ax: Axis, i: usize) -> f64 {
        if ax.upright {
            self.px[i]
        } else {
            self.py[i]
        }
    }

    // ---- round tops, bottoms, lefts and rights --------------------------------
    fn read_rounds(&mut self) {
        let n = self.px.len();
        self.barred = vec![false; n];
        for &(a, b) in &self.zones {
            for i in a..=b {
                self.barred[i] = true;
            }
        }
        let axes = [
            Axis { side: Side::Up, upright: true, sign: 1.0 },
            Axis { side: Side::Down, upright: true, sign: -1.0 },
            Axis { side: Side::Right, upright: false, sign: 1.0 },
            Axis { side: Side::Left, upright: false, sign: -1.0 },
        ];
        for ax in axes {
            let mut i = 0;
            while i < n {
                if self.barred[i] || self.straight[i] {
                    i += 1;
                    continue;
                }
                let mut j = i;
                while j + 1 < n && !self.barred[j + 1] && !self.straight[j + 1] {
                    j += 1;
                }
                for t in self.tops(i, j, ax) {
                    let op = ops::op_for(ax.side, Kind::Round).unwrap();
                    self.events.push(Event {
                        at: t,
                        op,
                        arg: if op == Op::Push { Some(1) } else { None },
                        glyph: ops::glyph(ax.side, Kind::Round),
                        x: self.px[t],
                        y: self.py[t],
                        aim: None,
                        upto: 0,
                    });
                }
                i = j + 1;
            }
        }
    }

    // the round tops of sign * f between a and b
    fn tops(&self, a: usize, b: usize, ax: Axis) -> Vec<usize> {
        let sign = ax.sign;
        let mut out = Vec::new();
        let reach = 0.7 * self.unit;
        let level = exact::max2(0.35 * self.grain, 0.01 * self.unit);
        let mut i = a;
        while i <= b {
            let v = sign * self.f(ax, i);
            let mut lo = i;
            while lo > a && self.len[i] - self.len[lo - 1] <= reach {
                lo -= 1;
            }
            let mut hi = i;
            while hi < b && self.len[hi + 1] - self.len[i] <= reach {
                hi += 1;
            }
            if !(lo..=hi).all(|j| sign * self.f(ax, j) <= v) {
                i += 1;
                continue;
            }
            // the top is the middle of the stretch that is as good as level
            let mut e = i;
            while e < b && e < hi && (v - sign * self.f(ax, e + 1)).abs() < level {
                e += 1;
            }
            let m = (i + e) / 2;
            if self.round(m, ax) {
                out.push(m);
                // and the next one is not before the line has come well down from this one
                while e < b && v - sign * self.f(ax, e) < DEEP * self.unit {
                    e += 1;
                }
            }
            i = std::cmp::max(e, hi) + 1;
        }
        out
    }

    // how far across (along g) the line is, d below the top at i; nil when it
    // does not get that far down before it runs into something else
    fn across(&self, i: usize, ax: Axis, d: f64) -> Option<f64> {
        let sign = ax.sign;
        let top = sign * self.f(ax, i);
        let mut ends = [0.0; 2];
        for (n, dir) in [-1isize, 1].into_iter().enumerate() {
            let mut j = i;
            ends[n] = loop {
                let k = j as isize + dir;
                if k < 0 || k >= self.px.len() as isize || self.barred[k as usize] {
                    return None;
                }
                let k = k as usize;
                if (self.len[k] - self.len[i]).abs() > 3.5 * self.unit {
                    return None;
                }
                // (a straight stroke at the very top: the top is flat, or a corner)
                if self.straight[k] && top - sign * self.f(ax, k) < SHALLOW * self.unit {
                    return None;
                }
                if top - sign * self.f(ax, k) >= d {
                    let v0 = top - sign * self.f(ax, j);
                    let v1 = top - sign * self.f(ax, k);
                    let t = (d - v0) / (v1 - v0);
                    break self.g(ax, j) + (self.g(ax, k) - self.g(ax, j)) * t;
                }
                j = k;
            };
        }
        Some((ends[1] - ends[0]).abs())
    }

    // -> [how wide a little way down, how wide further down, how sharply the
    // line turns over the top], or nil where the line does not go down that far
    fn shape(&self, i: usize, ax: Axis) -> Option<[f64; 3]> {
        let w1 = self.across(i, ax, SHALLOW * self.unit);
        let w2 = self.across(i, ax, DEEP * self.unit);
        match (w1, w2) {
            (Some(w1), Some(w2)) if w1 > 1e-6 => Some([w1 / self.unit, w2 / self.unit, self.kink(i)]),
            _ => None,
        }
    }

    fn round(&self, i: usize, ax: Axis) -> bool {
        match self.shape(i, ax) {
            Some([w1, w2, k]) => {
                let r = w2 / w1;
                r >= ROUND.0 && r <= ROUND.1 && w2 >= WIDE && w2 <= 4.5 && k < KINK
            }
            None => false,
        }
    }

    // how much the line turns from just before i to just after it (degrees);
    // the corner may be a little to either side of i
    fn kink(&self, i: usize) -> f64 {
        let mut near = vec![i];
        for dir in [-1isize, 1] {
            let mut j = i as isize + dir;
            while j >= 0
                && j <= self.px.len() as isize - 1
                && (self.len[j as usize] - self.len[i]).abs() <= 0.15 * self.unit
            {
                near.push(j as usize);
                j += dir;
            }
        }
        exact::max(near.into_iter().map(|j| self.turn_at(j))).unwrap()
    }

    fn turn_at(&self, i: usize) -> f64 {
        let mut dirs = [0.0; 2];
        for (n, dir) in [-1isize, 1].into_iter().enumerate() {
            let mut pts = Vec::new();
            let mut j = i as isize;
            while j >= 0
                && j <= self.px.len() as isize - 1
                && (self.len[j as usize] - self.len[i]).abs() <= 0.45 * self.unit
            {
                if (self.len[j as usize] - self.len[i]).abs() >= 0.15 * self.unit {
                    pts.push([self.px[j as usize], self.py[j as usize]]);
                }
                j += dir;
            }
            if pts.len() < 2 {
                return 0.0;
            }
            let (mut th, _) = line_through(&pts);
            // along the way the pen went: the points run away from i, so for
            // the stretch before i that is backwards
            let last = pts[pts.len() - 1];
            let mut along = [last[0] - pts[0][0], last[1] - pts[0][1]];
            if dir < 0 {
                along = [-along[0], -along[1]];
            }
            if th.cos() * along[0] + th.sin() * along[1] < 0.0 {
                th += PI;
            }
            dirs[n] = th;
        }
        let mut d = dirs[1] - dirs[0];
        while d > PI {
            d -= 2.0 * PI;
        }
        while d < -PI {
            d += 2.0 * PI;
        }
        d.abs() * 180.0 / PI
    }

    // how wide (U) the valley between the tops at a and b is, a little above its floor
    fn valley(&self, a: usize, b: usize) -> f64 {
        let mut low = a;
        for i in a..=b {
            if self.py[i] < self.py[low] {
                low = i;
            }
        }
        let rim = self.py[low] + DEEP * self.unit;
        let mut l = low;
        while l > a && self.py[l] < rim {
            l -= 1;
        }
        let mut r = low;
        while r < b && self.py[r] < rim {
            r += 1;
        }
        (self.px[r] - self.px[l]).abs() / self.unit
    }

    // Do the tops at a and b stand side by side?  The line from one to the
    // other stays between them, and below them.
    fn beside(&self, a: usize, b: usize) -> bool {
        let m = DEEP * self.unit;
        let top = (if self.py[a] > self.py[b] { self.py[a] } else { self.py[b] }) + m;
        let (x0, x1) = if self.px[a] < self.px[b] { (self.px[a], self.px[b]) } else { (self.px[b], self.px[a]) };
        (a..=b).all(|i| self.py[i] <= top && self.px[i] >= x0 - m && self.px[i] <= x1 + m)
    }

    // ---- the program ------------------------------------------------------------
    fn assemble(&mut self) {
        let mut events = std::mem::take(&mut self.events);
        exact::sort_by(&mut events, |e| e.at);
        let mut ins: Vec<Event> = Vec::new();
        for e in events {
            // tops side by side, with a sharp valley between each and the next, are one push
            if e.op == Op::Push {
                if let Some(last) = ins.last() {
                    if last.op == Op::Push && self.beside(last.upto, e.at) && self.valley(last.upto, e.at) < FLAT {
                        let last = ins.last_mut().unwrap();
                        last.arg = Some(last.arg.unwrap() + 1);
                        last.glyph.push('∩');
                        last.upto = e.at;
                        continue;
                    }
                }
            }
            let mut e = e;
            e.upto = e.at;
            ins.push(e);
        }
        self.prog = ins.iter().map(|e| (e.op, e.arg)).collect();
        // a jump goes on with whatever is written after the stroke its ring crosses
        self.partners =
            ins.iter().map(|e| e.aim.map(|aim| ins.iter().position(|o| o.at > aim).unwrap_or(ins.len()))).collect();
        self.events = ins;
    }
}

// the straight line nearest to these points: [its direction, how far the
// furthest of them is off it]
pub fn line_through(pts: &[[f64; 2]]) -> (f64, f64) {
    let n = pts.len() as f64;
    let mx = exact::sum(pts.iter().map(|p| p[0])) / n;
    let my = exact::sum(pts.iter().map(|p| p[1])) / n;
    let sxx = exact::sum(pts.iter().map(|p| (p[0] - mx) * (p[0] - mx)));
    let syy = exact::sum(pts.iter().map(|p| (p[1] - my) * (p[1] - my)));
    let sxy = exact::sum(pts.iter().map(|p| (p[0] - mx) * (p[1] - my)));
    let th = 0.5 * (2.0 * sxy).atan2(sxx - syy);
    let c = th.cos();
    let s = th.sin();
    (th, exact::max(pts.iter().map(|p| (-(p[0] - mx) * s + (p[1] - my) * c).abs())).unwrap())
}
