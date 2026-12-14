// ---------------------------------------------------------------------------
// The pen driver: turns an instruction sequence into ONE pen stroke
// that can be read back from the picture of it.
//
// The page is a ruled notebook:
//
//   ○
//   │
//   └──────────────────────────────────────○────┐   rule of block 1, a ring on it
//    ╲                                     │    │
//     ∩∩─⋏∩ℓ ...  row of block 1 ──────────┼────┘
//   ┌──────────────────────────────────────┼─┐
//   ...                                  lanes
//
//   * the program is cut into BLOCKS at every label and after every jump;
//   * every block starts with a RULE, a long straight stroke drawn right to
//     left, and drops into its rows;
//   * rows are written boustrophedon; signs are upright or mirrored, never
//     turned, joined at a clean corner or in a smooth S, and keep well clear
//     of every other stroke.  Straight strokes between signs are there to
//     part one push from the next, or where nothing else will do;
//   * a jump walks out to a LANE right of the text, along it to the rule of
//     its target, and draws its ring ON that rule.
//
// So that the picture can be read by eye (and by raster.rs):
//   * straight strokes run along the eight points of the compass, and are
//     never short;
//   * only straight strokes cross, squarely, and well away from any corner;
//     a ring crosses nothing but its rule;
//   * where two signs meet in a corner that is also the top, bottom, left or
//     right of the line there, the corner is a sharp one.
// ---------------------------------------------------------------------------

use std::collections::HashMap;
use std::f64::consts::PI;
use std::rc::Rc;

use crate::decode::{self, geom};
use crate::ops::{self, Error, Kind, Op, Side, RULER_UNITS};
use crate::path::{self, Pt, Seg};
use crate::exact;
use crate::read::Reading;

pub const DEG: f64 = PI / 180.0;
pub const MAX_JOINT: f64 = 135.0 * DEG; // no corner is sharper than this (a tip is 155 or more),
pub const MAX_DIRECT: f64 = 111.0 * DEG; // ... or than this, between two signs with no stroke between
pub const SHARP: f64 = 90.0 * DEG; // a corner at a top (bottom, left, right) of the line is at least this
pub const LEVEL: f64 = 12.0 * DEG; // ... "at a top" being: the line is within this of level there
pub const PLAIN: f64 = 40.0 * DEG; // a corner at the end of a straight stroke is at least this,
pub const SMOOTH: f64 = 8.0 * DEG; // ... or there is no corner to speak of
pub const TILT: [i32; 3] = [0, -6, 6];

pub const X_ROW: f64 = 3.0; // rows start this many units right of the page edge
pub const LINE: f64 = 3.0; // no straight stroke is shorter than this
pub const CLEAR: f64 = 0.8; // signs keep this far from all other ink (centre to centre)
pub const ROW_GAP: f64 = 4.5; // white between the rows of a block
pub const DROP: f64 = 5.5; // from a rule down to the level its block leaves at, at least
pub const APPROACH: f64 = 5.5; // a rule is come to from this far above it
pub const BELOW: f64 = 3.0; // ... which is this far below the block above

pub const RING: [f64; 3] = [1.2, 1.2, 315.0]; // a ring: radius at its start and end, degrees round
pub const SPIRAL: [f64; 3] = [2.2, 0.8, 675.0]; // a ring wound twice
pub const STUB: f64 = 3.0; // the way out of a ring runs this far beyond it
pub const PITCH: f64 = 11.5; // lanes whose stretches overlap are this far apart
pub const START: f64 = 325.0; // degrees round the start circle

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Role {
    Code,
    Link,
    Travel,
    Rule,
    Ruler,
    Jump,
}

#[derive(Debug, Clone)]
pub struct Item {
    pub op: Op,
    pub arg: Option<i64>,
    pub segs: Option<Vec<Seg>>,
    pub h0: f64,
    pub h1: f64,
    pub p0: Option<Pt>,
    pub p1: Option<Pt>,
    pub role: Role,
    pub target: Option<usize>,
}

/// an instruction of the program to be drawn; a jump's target is the index
/// of an instruction
#[derive(Debug, Clone, Copy)]
pub struct Ins {
    pub op: Op,
    pub arg: Option<i64>,
    pub target: Option<usize>,
}

/// the jump a block ends in; its target is a block
#[derive(Debug, Clone, Copy)]
pub struct Jump {
    pub op: Op,
    pub target: usize,
}

#[derive(Debug, Clone)]
pub struct Block {
    pub code: Vec<Ins>,
    pub jump: Option<Jump>,
}

enum Fail {
    Stuck,
    Error(Error),
}

impl From<Error> for Fail {
    fn from(e: Error) -> Fail {
        Fail::Error(e)
    }
}

/// a sign drawn from the origin: its strokes, the headings it starts and
/// ends with, and where it ends
struct Sign {
    segs: Vec<Seg>,
    h0: f64,
    h1: f64,
    q: Pt,
}

/// a way to write a sign: after a straight stroke (its direction and
/// length) or straight on, at c, tilted by t
#[derive(Clone)]
struct Way {
    conn: Option<(f64, f64)>,
    sign: Rc<Sign>,
    c: Pt,
    t: i32,
}

/// what writing a block at a scratch origin came to
struct Shape {
    top: f64,
    bottom: f64,
    right: f64,
    out: Pt,
    items: Vec<Item>,
}

struct Plan {
    c: Pt,
    pole: f64,
    turn: f64,
    r0: f64,
    r1: f64,
    on: Pt,
    back: Pt,
}

type Ink = HashMap<(i64, i64), Vec<(Pt, usize)>>;

pub struct Pen {
    blocks: Vec<Block>,
    u: f64,
    w: f64,
    pub items: Vec<Item>,
    ink: Ink,
    origin: Pt,
    cache: HashMap<(Op, Option<i64>, i32, i32), Rc<Sign>>,
    dir: i32,
    pos: Pt,
    pos0: Pt,
    base: f64,
    row_from: usize,
    shapes: Vec<Shape>,
    ruled: Vec<bool>,
    rule_y: Vec<f64>,
    drop: Vec<f64>,
    row0: Vec<Pt>,
    out: Vec<Pt>,
    lane: Vec<(usize, f64)>,
    arrive: HashMap<usize, f64>,
    rule_x: Vec<f64>,
}

fn all_points(segs: &[Seg]) -> impl Iterator<Item = Pt> + '_ {
    segs.iter().flat_map(|s| s.iter().copied())
}

impl Pen {
    pub fn new(blocks: Vec<Block>, u: f64, width: f64) -> Pen {
        Pen {
            blocks,
            u,
            w: width * u,
            items: vec![],
            ink: HashMap::new(),
            origin: [0.0, 0.0],
            cache: HashMap::new(),
            dir: 1,
            pos: [0.0, 0.0],
            pos0: [0.0, 0.0],
            base: 0.0,
            row_from: 0,
            shapes: vec![],
            ruled: vec![],
            rule_y: vec![],
            drop: vec![],
            row0: vec![],
            out: vec![],
            lane: vec![],
            arrive: HashMap::new(),
            rule_x: vec![],
        }
    }

    // ---- primitive shapes --------------------------------------------------
    // One circular arc (or a straight line when turn == 0) that starts at p with
    // heading h.  Returns [segs, end heading, end point].
    fn arc(&self, p: Pt, h: f64, turn: f64, len: f64) -> (Vec<Seg>, f64, Pt) {
        if turn.abs() < 1e-9 {
            let q = [p[0] + len * h.cos(), p[1] + len * h.sin()];
            return (vec![path::line_seg(p, q)], h, q);
        }
        let r = len / turn.abs();
        let n = (turn.abs() / (140.0 * DEG)).ceil() as i64; // at most 140deg per cubic: no joint to shake apart
        let phi = turn / n as f64;
        let k = 4.0 / 3.0 * (phi.abs() / 4.0).tan() * r;
        let mut segs = Vec::new();
        let mut cp = p;
        let mut ch = h;
        let sgn = if phi > 0.0 { 1.0 } else { -1.0 };
        for _ in 0..n {
            let cx = cp[0] + r * (ch + sgn * PI / 2.0).cos();
            let cy = cp[1] + r * (ch + sgn * PI / 2.0).sin();
            let vx = cp[0] - cx;
            let vy = cp[1] - cy;
            let q = [cx + vx * phi.cos() - vy * phi.sin(), cy + vx * phi.sin() + vy * phi.cos()];
            let nh = ch + phi;
            segs.push([
                cp,
                [cp[0] + k * ch.cos(), cp[1] + k * ch.sin()],
                [q[0] - k * nh.cos(), q[1] - k * nh.sin()],
                q,
            ]);
            cp = q;
            ch = nh;
        }
        (segs, ch, cp)
    }

    // a circular arc given by its chord (direction, length) and signed turning
    fn chord_arc(&self, p: Pt, alpha: f64, turn: f64, c: f64) -> (Vec<Seg>, f64, Pt) {
        let len = if turn.abs() < 1e-9 { c } else { c * (turn.abs() / 2.0) / (turn.abs() / 2.0).sin() };
        self.arc(p, alpha - turn / 2.0, turn, len)
    }

    // An anticlockwise spiral round c: from radius r0 at angle a0, winding
    // `turn` inwards to radius r1.  Returns [segs, end heading, end point].
    fn spiral(&self, c: Pt, a0: f64, r0: f64, r1: f64, turn: f64) -> (Vec<Seg>, f64, Pt) {
        let n = (turn / (30.0 * DEG)).ceil() as i64;
        let da = turn / n as f64;
        let at = |k: i64| -> (Pt, Pt) {
            let a = a0 + da * k as f64;
            let r = r0 + (r1 - r0) * k as f64 / n as f64;
            let dr = (r1 - r0) / turn;
            ([c[0] + r * a.cos(), c[1] + r * a.sin()], [dr * a.cos() - r * a.sin(), dr * a.sin() + r * a.cos()])
        };
        let segs: Vec<Seg> = (0..n)
            .map(|k| {
                let (p0, t0) = at(k);
                let (p1, t1) = at(k + 1);
                [
                    p0,
                    [p0[0] + t0[0] * da / 3.0, p0[1] + t0[1] * da / 3.0],
                    [p1[0] - t1[0] * da / 3.0, p1[1] - t1[1] * da / 3.0],
                    p1,
                ]
            })
            .collect();
        let last = segs[segs.len() - 1];
        (segs, geom::tangent_angle(&last, 1.0), last[3])
    }

    fn wrap(&self, a: f64) -> f64 {
        geom::wrap(a)
    }

    // ---- corners -------------------------------------------------------------
    // Two strokes may meet at any angle up to max -- no angle at all, too: the
    // line is read by its tops and tips and eyes, not by its joints.  But they
    // may not meet in a blunt corner that is the top (bottom, left, right) of
    // the line there: that would look like a round top with a dent in it.
    // There the corner must be a sharp one.  (Where one of the two is a
    // straight stroke that runs level or upright itself, there is no top to
    // mistake: the line is flat there.)
    fn joint_ok(&self, h1: Option<f64>, h2: f64, max: f64, lines: bool) -> bool {
        let h1 = match h1 {
            None => return true,
            Some(h) => h,
        };
        let d = self.wrap(h2 - h1);
        if d.abs() > max + 1e-6 {
            return false;
        }
        // (a straight stroke meets what comes after it in a plain corner, or
        // runs on into it: in between, no one could say where it ends)
        if lines && d.abs() >= SMOOTH && d.abs() <= PLAIN - 1e-6 {
            return false;
        }
        if d.abs() >= SHARP - 1e-6 {
            return true;
        }
        let lo = exact::min2(0.0, d) - LEVEL;
        let hi = exact::max2(0.0, d) + LEVEL;
        !(0..4).any(|k| {
            let axis = k as f64 * PI / 2.0;
            if lines && (self.wrap(axis - h1).abs() < 1e-6 || self.wrap(axis - h2).abs() < 1e-6) {
                return false;
            }
            let v = self.wrap(axis - h1);
            v >= lo && v <= hi
        })
    }

    // which way a segment bends near t (0 when straight there)
    pub fn bend(&self, seg: &Seg, t: f64) -> i32 {
        if path::straight(seg) {
            return 0;
        }

        let n = geom::ncurv(seg, if t == 0.0 { 0.05 } else { 0.95 });
        if n.abs() < 1e-9 {
            0
        } else if n > 0.0 {
            1
        } else {
            -1
        }
    }

    fn is_sign(item: Option<&Item>) -> bool {
        match item {
            Some(it) => it.segs.is_some() && it.op != Op::Nop,
            None => false,
        }
    }

    // ---- the signs -------------------------------------------------------------
    // Every sign is built in a local frame where it is written towards +x and
    // faces +y (a ∩ bulges to +y), then mapped onto the page: facing up or
    // down it is written left to right (m = 1) or right to left (m = -1);
    // facing left or right it is written upwards (m = 1) or downwards.
    // The map is a reflection at most, plus a small tilt: signs are never turned.
    fn local(&self, op: Op, arg: Option<i64>) -> Result<(Side, Vec<Seg>), Error> {
        let u = self.u;
        let (side, kind) = match ops::sign_of(op) {
            Some(sk) => sk,
            None => return Err(Error(format!("no sign for {}", op.name()))),
        };
        let mut segs = Vec::new();
        match kind {
            Kind::Round => {
                let mut p = [0.0, 0.0];
                if op == Op::Push {
                    // tall arches: a steep straight side, a round top, a steep side down.
                    // They are one piece each, and the valleys between them are sharp.
                    for _ in 0..arg.unwrap_or(0) {
                        let (s1, h, p1) = self.arc(p, 65.0 * DEG, 0.0, 1.0 * u);
                        let (s2, h, p2) = self.arc(p1, h, -130.0 * DEG, 0.9 * u * 130.0 * DEG);
                        let (s3, _, p3) = self.arc(p2, h, 0.0, 1.0 * u);
                        p = p3;
                        segs.extend(s1);
                        segs.extend(s2);
                        segs.extend(s3);
                    }
                } else {
                    let (s, _, _) = self.chord_arc(p, 0.0, -140.0 * DEG, 2.4 * u);
                    segs.extend(s);
                }
            }
            Kind::Cusp => {
                // two legs that start at 45 degrees and come together in a point
                let (s1, _, tip) = self.chord_arc([0.0, 0.0], 67.5 * DEG, 45.0 * DEG, 2.2 * u);
                let (s2, _, _) = self.chord_arc(tip, -67.5 * DEG, 45.0 * DEG, 2.2 * u);
                segs.extend(s1);
                segs.extend(s2);
            }
            Kind::Curl => {
                // like a cursive l: up a straight leg, round a loop, and down a
                // straight leg that crosses the first one squarely just under the loop
                let (s1, h, p) = self.arc([0.0, 0.0], 45.0 * DEG, 0.0, 2.1 * u);
                let (s2, h, p) = self.arc(p, h, 270.0 * DEG, 0.5 * u * 270.0 * DEG);
                let (s3, _, _) = self.arc(p, h, 0.0, 2.1 * u);
                segs.extend(s1);
                segs.extend(s2);
                segs.extend(s3);
            }
        }
        Ok((side, segs))
    }

    // -> [segs, h0, h1, end] for op drawn from the origin with mirror m, tilt t
    fn sign(&mut self, op: Op, arg: Option<i64>, m: i32, tilt: i32) -> Result<Rc<Sign>, Error> {
        if let Some(s) = self.cache.get(&(op, arg, m, tilt)) {
            return Ok(s.clone());
        }
        let (side, segs) = self.local(op, arg)?;
        let m_ = m as f64;
        let (pm, fm) = match side {
            Side::Up => ([m_, 0.0], [0.0, 1.0]),
            Side::Down => ([m_, 0.0], [0.0, -1.0]),
            Side::Left => ([0.0, m_], [-1.0, 0.0]),
            Side::Right => ([0.0, m_], [1.0, 0.0]),
        };
        let ct = (tilt as f64 * DEG).cos();
        let st = (tilt as f64 * DEG).sin();
        let map = |p: Pt| -> Pt {
            let (x, y) = (p[0], p[1]);
            let px = pm[0] * x + fm[0] * y;
            let py = pm[1] * x + fm[1] * y;
            [ct * px - st * py, st * px + ct * py]
        };
        let out: Vec<Seg> = segs.iter().map(|s| s.map(map)).collect();
        let s = Rc::new(Sign {
            h0: geom::tangent_angle(&out[0], 0.0),
            h1: geom::tangent_angle(&out[out.len() - 1], 1.0),
            q: out[out.len() - 1][3],
            segs: out,
        });
        self.cache.insert((op, arg, m, tilt), s.clone());
        Ok(s)
    }

    fn moved(&self, segs: &[Seg], p: Pt) -> Vec<Seg> {
        segs.iter().map(|s| s.map(|q| [q[0] + p[0], q[1] + p[1]])).collect()
    }

    // ---- the page's ink ----------------------------------------------------
    fn cur_heading(&self) -> Option<f64> {
        self.items.last().map(|it| it.h1)
    }

    #[allow(clippy::too_many_arguments)]
    fn put(&mut self, op: Op, arg: Option<i64>, segs: Vec<Seg>, h0: f64, h1: f64, role: Role, target: Option<usize>) {
        let p0 = segs[0][0];
        let p1 = segs[segs.len() - 1][3];
        let k = self.items.len();
        for q in self.samples(&segs) {
            self.ink.entry(self.cell(q)).or_default().push((q, k));
        }
        self.items.push(Item { op, arg, segs: Some(segs), h0, h1, p0: Some(p0), p1: Some(p1), role, target });
        self.pos = p1;
    }

    // take back everything written after the first n items
    fn take_back(&mut self, n: usize) {
        while self.items.len() > n {
            let it = self.items.pop().unwrap();
            let k = self.items.len();
            let mut cells: Vec<(i64, i64)> = Vec::new();
            for q in self.samples(it.segs.as_deref().unwrap_or(&[])) {
                let c = self.cell(q);
                if !cells.contains(&c) {
                    cells.push(c);
                }
            }
            for c in cells {
                if let Some(v) = self.ink.get_mut(&c) {
                    v.retain(|&(_, j)| j != k);
                }
            }
        }
        self.pos = self.items.last().and_then(|it| it.p1).unwrap_or(self.pos0);
    }

    fn samples(&self, segs: &[Seg]) -> Vec<Pt> {
        let mut out = Vec::new();
        for sg in segs {
            let l = (sg[3][0] - sg[0][0]).hypot(sg[3][1] - sg[0][1]) + (sg[1][0] - sg[0][0]).hypot(sg[1][1] - sg[0][1]);
            let n = std::cmp::max((l / (0.4 * self.u)).ceil() as i64, 1);
            for k in 0..=n {
                out.push(geom::bez(sg, k as f64 / n as f64));
            }
        }
        out
    }

    fn cell(&self, q: Pt) -> (i64, i64) {
        (((q[0] - self.origin[0]) / self.u).floor() as i64, ((q[1] - self.origin[1]) / self.u).floor() as i64)
    }

    /// is there ink (not of item `skip`) within d of q?
    fn ink_near(&self, q: Pt, d: f64, skip: Option<usize>) -> bool {
        let (cx, cy) = self.cell(q);
        (-1..=1).any(|dx| {
            (-1..=1).any(|dy| match self.ink.get(&(cx + dx, cy + dy)) {
                Some(v) => v.iter().any(|&(p, k)| Some(k) != skip && (p[0] - q[0]).hypot(p[1] - q[1]) < d),
                None => false,
            })
        })
    }

    // does any part of segs come within d of ink already on the page, apart
    // from where it attaches (the points in near)?  The stroke it joins on to
    // may come close near the corner: that is the corner, and it reads as one.
    fn clash(&self, segs: &[Seg], near: &[Pt], d: f64) -> bool {
        let skip = self.items.len().checked_sub(1);
        self.samples(segs).into_iter().any(|q| {
            if near.iter().any(|p| (q[0] - p[0]).hypot(q[1] - p[1]) < 0.9 * self.u) {
                return false;
            }
            self.ink_near(q, d, skip)
        })
    }

    // does a straight stroke from where the pen is run back alongside the
    // sign just written?
    fn beside_last(&self, line: &[Seg]) -> bool {
        let last = self.items.last();
        Pen::is_sign(last)
            && self.apart_less(line, self.pos, last.unwrap().segs.as_ref().unwrap(), self.pos, CLEAR * self.u)
    }

    // do segs a (joined at ja) and segs b (joined at jb) come within d of
    // each other away from their joins?
    fn apart_less(&self, a: &[Seg], ja: Pt, b: &[Seg], jb: Pt, d: f64) -> bool {
        let pb: Vec<Pt> =
            self.samples(b).into_iter().filter(|q| !((q[0] - jb[0]).hypot(q[1] - jb[1]) < 1.0 * self.u)).collect();
        self.samples(a).into_iter().any(|q| {
            if (q[0] - ja[0]).hypot(q[1] - ja[1]) < 1.0 * self.u {
                return false;
            }
            pb.iter().any(|p| (p[0] - q[0]).hypot(p[1] - q[1]) < d)
        })
    }

    // ---- writing a row -------------------------------------------------------
    // The ways the next sign can be written, best first.  It is tried upright
    // and mirrored, a little tilted, joined straight on or after a straight
    // stroke along the row.  A placement may not come near the ink already
    // written; among those that do not, staying near the baseline and moving
    // along the row is good, a straight stroke is dear (but it is what parts
    // one push from the next), and leaving the pen where the sign after this
    // one cannot follow is dearest.
    fn ways(&mut self, op: Op, arg: Option<i64>, nxt: Option<Ins>) -> Result<Vec<Way>, Error> {
        let h = self.cur_heading();
        let last_is_sign = Pen::is_sign(self.items.last());
        let sep = op == Op::Push && self.items.last().map(|it| it.op) == Some(Op::Push);
        let mut opts: Vec<Way> = Vec::new();
        for m in [1, -1] {
            for t in TILT {
                let sign = self.sign(op, arg, m, t)?;
                if !sep && self.joint_ok(h, sign.h0, MAX_DIRECT, !last_is_sign) {
                    opts.push(Way { conn: None, sign: sign.clone(), c: self.pos, t });
                }
                for c in 0..8 {
                    let a = self.wrap((c * 45) as f64 * DEG);
                    if !(a.cos() * self.dir as f64 > -0.01
                        && self.joint_ok(h, a, MAX_JOINT, true)
                        && self.joint_ok(Some(a), sign.h0, MAX_JOINT, true))
                    {
                        continue;
                    }
                    // (what parts one push from the next is a LEVEL stroke: a flat valley)
                    if sep && a.sin().abs() > 0.01 {
                        continue;
                    }
                    for l in [LINE, 4.0, 5.5] {
                        let p = [self.pos[0] + l * self.u * a.cos(), self.pos[1] + l * self.u * a.sin()];
                        opts.push(Way { conn: Some((a, l * self.u)), sign: sign.clone(), c: p, t });
                    }
                }
            }
        }
        let mut scored: Vec<(f64, Way)> = Vec::new();
        for o in opts {
            let e = [o.c[0] + o.sign.q[0], o.c[1] + o.sign.q[1]];
            let fx = (e[0] - self.pos[0]) * self.dir as f64; // progress along this row's direction
            if fx < -0.3 * self.u {
                continue;
            }
            let dev = (e[1] - self.base).abs();
            let over = dev - 2.0 * self.u;
            let mut sc =
                dev * 0.2 + (if over > 0.0 { over } else { 0.0 }) * 1.5 - fx * 0.1 + (o.t.abs() as f64) * 0.02 * self.u;
            if let Some(conn) = o.conn {
                sc += 2.5 * self.u + conn.1 * 0.5;
            }
            if let Some(nxt) = nxt {
                sc += [0.0, 3.0, 25.0][self.follow_on(o.sign.h1, nxt, op)?] * self.u;
            }
            scored.push((sc, o));
        }
        exact::sort_by(&mut scored, |s| s.0);
        let mut good: Vec<(f64, Way)> = Vec::new();
        for (sc, o) in scored {
            if good.len() >= 4 {
                break;
            }
            let mut sc = sc;
            let placed = self.moved(&o.sign.segs, o.c);
            let line = o.conn.map(|conn| self.arc(self.pos, conn.0, 0.0, conn.1).0);
            if let Some(line) = &line {
                if self.clash(line, &[self.pos, o.c], CLEAR * self.u) || self.beside_last(line) {
                    continue;
                }
            }
            if self.clash(&placed, &[o.c], CLEAR * self.u) {
                continue;
            }
            if let Some(line) = &line {
                if self.apart_less(&placed, o.c, line, o.c, CLEAR * self.u) {
                    continue;
                }
            }
            if last_is_sign {
                let last = self.items.last().unwrap().segs.as_ref().unwrap();
                let d = (if o.conn.is_some() { 1.2 } else { CLEAR }) * self.u;
                if self.apart_less(&placed, o.c, last, self.pos, d) {
                    continue;
                }
            }
            let top = exact::max(all_points(&placed).map(|p| p[1])).unwrap();
            if top > self.base + 3.0 * self.u {
                sc += (top - (self.base + 3.0 * self.u)) * 2.0;
            }
            good.push((sc, o));
        }
        exact::sort_by(&mut good, |s| s.0);
        Ok(good.into_iter().map(|g| g.1).collect())
    }

    fn write(&mut self, op: Op, arg: Option<i64>, way: &Way) {
        if let Some(conn) = way.conn {
            let (s, _, _) = self.arc(self.pos, conn.0, 0.0, conn.1);
            self.put(Op::Nop, None, s, conn.0, conn.0, Role::Link, None);
        }
        let placed = self.moved(&way.sign.segs, way.c);
        self.put(op, arg, placed, way.sign.h0, way.sign.h1, Role::Code, None);
    }

    // How the sign nxt can follow a sign that ends heading h: 0 if it can be
    // joined straight on, 1 if it takes a straight stroke (one that does not
    // go back along the row), 2 if there is no way at all.
    fn follow_on(&mut self, h: f64, nxt: Ins, op: Op) -> Result<usize, Error> {
        if nxt.op == Op::Push && op == Op::Push {
            return Ok(1); // a straight stroke goes there anyway
        }
        let mut best = 2;
        for m in [1, -1] {
            for t in TILT {
                let h0 = self.sign(nxt.op, nxt.arg, m, t)?.h0;
                if self.joint_ok(Some(h), h0, MAX_DIRECT, false) {
                    return Ok(0);
                }
                if best == 1 {
                    continue;
                }
                let any = (0..8).any(|c| {
                    let a = self.wrap((c * 45) as f64 * DEG);
                    a.cos() * self.dir as f64 > -0.01
                        && self.joint_ok(Some(h), a, MAX_JOINT, true)
                        && self.joint_ok(Some(a), h0, MAX_JOINT, true)
                });
                if any {
                    best = 1;
                }
            }
        }
        Ok(best)
    }

    // ---- straight strokes -------------------------------------------------------
    // A straight line to q (along a point of the compass, if the caller is
    // careful).  Two in a row in the same direction are one.
    fn line_to(&mut self, q: Pt, role: Role) {
        let d = (q[0] - self.pos[0]).hypot(q[1] - self.pos[1]);
        if d < 1e-6 {
            return;
        }
        let a = (q[1] - self.pos[1]).atan2(q[0] - self.pos[0]);
        if let Some(last) = self.items.last() {
            let one = last.segs.as_ref().map(|s| s.len() == 1).unwrap_or(false);
            if last.op == Op::Nop && last.role == role && one && self.wrap(a - last.h1).abs() < 1e-6 {
                // go on with the stroke before
                let last = self.items.pop().unwrap();
                let p0 = last.p0.unwrap();
                self.pos = p0;
                self.put(Op::Nop, None, vec![path::line_seg(p0, q)], a, a, role, None);
                return;
            }
        }
        let (s, _, _) = self.arc(self.pos, a, 0.0, d);
        self.put(Op::Nop, None, s, a, a, role, None);
    }

    // ---- the page ------------------------------------------------------------
    pub fn build(&mut self) -> Result<&Vec<Item>, Error> {
        let n = self.blocks.len();
        let blocks = self.blocks.clone();
        let mut shapes = Vec::new();
        for (b, blk) in blocks.iter().enumerate() {
            shapes.push(self.measure(blk, b == n - 1)?);
        }
        self.shapes = shapes;
        self.lay_out();
        self.start();
        for (b, blk) in blocks.iter().enumerate() {
            if self.ruled[b] {
                self.draw_rule(b);
            }
            self.draw_block(b);
            self.travel(b, blk);
        }
        Ok(&self.items)
    }

    // Pass 1: write every block at a scratch origin.  What comes out is its
    // writing, how much room it takes, and the point it is left at (heading
    // right, on the way to the lanes).
    fn measure(&mut self, blk: &Block, last: bool) -> Result<Shape, Error> {
        let saved_items = std::mem::take(&mut self.items);
        let saved_ink = std::mem::take(&mut self.ink);
        let saved = (self.pos, self.base, self.origin, self.dir);
        self.origin = [0.0, 0.0];
        self.items = vec![Item {
            op: Op::Nop,
            arg: None,
            segs: None,
            h0: -45.0 * DEG,
            h1: -45.0 * DEG,
            p0: None,
            p1: None,
            role: Role::Travel,
            target: None,
        }];
        self.pos = [0.0, 0.0];
        self.pos0 = [0.0, 0.0];
        self.base = 0.0;
        self.dir = 1;
        if !blk.code.is_empty() {
            self.write_lines(&blk.code, last && blk.jump.is_none())?;
        }
        let its: Vec<Item> = self.items.drain(1..).collect();
        let mut pts: Vec<Pt> = its.iter().flat_map(|s| all_points(s.segs.as_ref().unwrap())).collect();
        pts.push([0.0, 0.0]);
        let ext = Shape {
            top: exact::max(pts.iter().map(|p| p[1])).unwrap(),
            bottom: exact::min(pts.iter().map(|p| p[1])).unwrap(),
            right: exact::max(pts.iter().map(|p| p[0])).unwrap(),
            out: self.pos,
            items: its,
        };
        self.items = saved_items;
        self.ink = saved_ink;
        (self.pos, self.base, self.origin, self.dir) = saved;
        Ok(ext)
    }

    fn row_full(&self) -> bool {
        if self.dir > 0 {
            self.pos[0] > self.w
        } else {
            self.pos[0] < 0.0
        }
    }

    // Rows run boustrophedon: at the end of a row the pen goes down, and
    // writes the next row the other way (the signs mirrored).
    //
    // The pen writes each sign the best way it can; when it has written itself
    // into a corner it takes back the last few signs and tries their next best.
    fn write_lines(&mut self, code: &[Ins], last: bool) -> Result<(), Error> {
        self.dir = 1;
        self.row_from = self.items.len();
        // (sign, the ways it could be written, the one taken, the state before it)
        let mut trail: Vec<(usize, Vec<Way>, usize, (usize, f64, i32, usize))> = Vec::new();
        let mut tries = 0;
        let mut i = 0;
        loop {
            let state = (self.items.len(), self.base, self.dir, self.row_from);
            let step = (|| -> Result<bool, Fail> {
                if i == code.len() {
                    self.way_out(last)?;
                    return Ok(true);
                }
                if self.row_full() {
                    self.turn_row()?;
                }
                let all = self.ways(code[i].op, code[i].arg, code.get(i + 1).copied())?;
                if all.is_empty() {
                    return Err(Fail::Stuck);
                }
                self.write(code[i].op, code[i].arg, &all[0]);
                trail.push((i, all, 0, state));
                i += 1;
                Ok(false)
            })();
            match step {
                Ok(true) => break,
                Ok(false) => {}
                Err(Fail::Error(e)) => return Err(e),
                Err(Fail::Stuck) => {
                    // no way on: back to the last sign that had another way to be written
                    loop {
                        tries += 1;
                        if trail.is_empty() || tries > 4000 {
                            return Err(Error(format!(
                                "the pen has written itself into a corner at {} (sign {} of its block)",
                                if i < code.len() { code[i].op.name() } else { "the end" },
                                i
                            )));
                        }
                        let (j, was, k, st) = trail.pop().unwrap();
                        self.take_back(st.0);
                        (self.base, self.dir, self.row_from) = (st.1, st.2, st.3);
                        if !(k + 1 < was.len()) {
                            continue;
                        }

                        if self.row_full() {
                            match self.turn_row() {
                                Ok(()) => {}
                                Err(Fail::Stuck) => continue,
                                Err(Fail::Error(e)) => return Err(e),
                            }
                        }
                        self.write(code[j].op, code[j].arg, &was[k + 1]);
                        trail.push((j, was, k + 1, st));
                        i = j + 1;
                        break;
                    }
                }
            }
        }
        Ok(())
    }

    fn row_low(&self, from: usize) -> f64 {
        exact::min(self.items[from..].iter().flat_map(|s| all_points(s.segs.as_deref().unwrap_or(&[]))).map(|p| p[1]))
            .unwrap_or(self.base)
    }

    fn turn_row(&mut self) -> Result<(), Fail> {
        let base = exact::min2(self.row_low(self.row_from), self.base - 3.0 * self.u) - ROW_GAP * self.u;
        let out = self.dir as f64;
        let u = self.u;
        let degrees: [i32; 5] = if out > 0.0 { [-90, -45, 0, 45, 90] } else { [-90, -135, 180, 135, 90] };
        self.take(&degrees, |a, p| {
            let mut pts = vec![p];
            // (a stroke that did not set off downwards goes on outwards first, so
            // that the way down does not run back over it)
            if a.sin() > -0.1 {
                pts.push([p[0] + out * LINE * u, p[1]]);
            }
            pts.push([pts[pts.len() - 1][0], base]);
            pts.push([pts[pts.len() - 1][0] - out * LINE * u, base]);
            pts
        })?;
        self.base = base;
        self.dir = -self.dir;
        self.row_from = self.items.len();
        Ok(())
    }

    // When the writing of a block is done the pen leaves it the way the row
    // was going; a row that went left is then passed underneath, back to the
    // right.  The last block of all just stops.
    fn way_out(&mut self, last: bool) -> Result<(), Fail> {
        let ink: Vec<Pt> = self.items.iter().flat_map(|s| all_points(s.segs.as_deref().unwrap_or(&[]))).collect();
        let (dir, u, base) = (self.dir, self.u, self.base);
        let degrees: [i32; 5] = if dir > 0 { [0, -45, 45, -90, 90] } else { [180, -135, 135, -90, 90] };
        self.take(&degrees, |_a, p| {
            if last {
                vec![p]
            } else if dir > 0 {
                // a first step to the right, so that the block ends heading that way
                vec![p, [exact::max2(p[0], exact::max(ink.iter().map(|q| q[0])).unwrap()) + LINE * u, p[1]]]
            } else {
                // under everything written, and back to the right
                let x = exact::min2(exact::min(ink.iter().map(|q| q[0])).unwrap() - 2.0 * u, p[0]);
                let y = exact::min2(exact::min(ink.iter().map(|q| q[1])).unwrap(), base - 2.0 * u) - 2.0 * u;
                if p[1] <= y {
                    vec![p, [p[0] + LINE * u, p[1]]]
                } else {
                    let y = exact::min2(y, p[1] - LINE * u);
                    vec![p, [x, p[1]], [x, y], [x + LINE * u, y]]
                }
            }
        })
    }

    // Leave the sign just written by a straight stroke LINE long along one of
    // these compass points, and go on by straight strokes through the points
    // the block gives for it.  The first way that makes a clean corner and
    // keeps clear of everything is taken.
    fn take<F: Fn(f64, Pt) -> Vec<Pt>>(&mut self, degrees: &[i32], points: F) -> Result<(), Fail> {
        let h = self.cur_heading();
        for &dg in degrees {
            let a = self.wrap(dg as f64 * DEG);
            if !self.joint_ok(h, a, MAX_JOINT, true) {
                continue;
            }
            let p = [self.pos[0] + LINE * self.u * a.cos(), self.pos[1] + LINE * self.u * a.sin()];
            let s = [path::line_seg(self.pos, p)];
            if self.clash(&s, &[self.pos], CLEAR * self.u) || self.beside_last(&s) {
                continue;
            }
            let pts = points(a, p);
            if !pts.windows(2).all(|w| self.clear(w[0], w[1])) {
                continue;
            }

            for q in pts {
                self.line_to(q, Role::Travel);
            }
            return Ok(());
        }
        Err(Fail::Stuck)
    }

    // does a straight stroke from a to b keep clear of all the ink?
    fn clear(&self, a: Pt, b: Pt) -> bool {
        let l = (b[0] - a[0]).hypot(b[1] - a[1]);
        if l < 1e-6 {
            return true;
        }
        let n = (l / (0.4 * self.u)).ceil() as i64;
        !(0..=n).any(|k| {
            let q = [a[0] + (b[0] - a[0]) * k as f64 / n as f64, a[1] + (b[1] - a[1]) * k as f64 / n as f64];
            self.ink_near(q, CLEAR * self.u, None)
        })
    }

    // ---- where everything goes ---------------------------------------------------
    fn lane_of(&self, b: usize) -> f64 {
        self.lane.iter().find(|(k, _)| *k == b).map(|l| l.1).unwrap()
    }

    fn lay_out(&mut self) {
        let n = self.blocks.len();
        let u = self.u;
        let targets: Vec<usize> = self.blocks.iter().filter_map(|blk| blk.jump.map(|j| j.target)).collect();
        self.ruled = (0..n).map(|b| b > 0 || targets.contains(&b)).collect();
        // rules, top to bottom
        self.rule_y = vec![];
        self.drop = vec![];
        let mut y = 0.0;
        for b in 0..n {
            let m = &self.shapes[b];
            self.rule_y.push(y);
            self.drop.push(exact::max2(m.top + 1.6 * u, DROP * u + exact::max2(m.out[1], 0.0)));
            let base = y - self.drop[b];
            y = base + exact::min2(m.bottom, m.out[1]) - (APPROACH + BELOW) * u;
        }
        self.row0 = (0..n).map(|b| [X_ROW * u, self.rule_y[b] - self.drop[b]]).collect();
        self.out = (0..n)
            .map(|b| [self.row0[b][0] + self.shapes[b].out[0], self.row0[b][1] + self.shapes[b].out[1]])
            .collect();
        let right: Vec<f64> = (0..n).map(|b| self.row0[b][0] + self.shapes[b].right).collect();
        // lanes: one for every way from a block to the next (by way of its jump)
        self.lane = vec![];
        let mut spans: HashMap<usize, (f64, f64)> = HashMap::new();
        for b in 0..n {
            let jmp = self.blocks[b].jump;
            if b == n - 1 && jmp.is_none() {
                continue;
            }
            let mut ys = vec![self.out[b][1]];
            if b < n - 1 {
                ys.push(self.rule_y[b + 1]);
            }
            if let Some(j) = jmp {
                ys.push(self.rule_y[j.target] - APPROACH * u);
                ys.push(self.rule_y[j.target] + APPROACH * u);
            }
            let lo = exact::min(ys.iter().copied()).unwrap();
            let hi = exact::max(ys.iter().copied()).unwrap();
            let beside = (0..n).filter(|&k| self.rule_y[k] >= lo - u && (k == n - 1 || self.rule_y[k + 1] <= hi + u));
            let mut x = exact::max2(exact::max(beside.map(|k| right[k])).unwrap_or(0.0) + 4.0 * u, self.out[b][0] + 5.0 * u);
            loop {
                let hit = self.lane.iter().find(|&&(k, lx)| {
                    (lx - x).abs() < PITCH * u - 1e-6 && spans[&k].0 <= hi + 3.0 * u && lo - 3.0 * u <= spans[&k].1
                });
                match hit {
                    None => break,
                    Some(h) => x = h.1 + PITCH * u,
                }
            }
            self.lane.push((b, x));
            spans.insert(b, (lo, hi));
        }
        // where each rule starts: right of the rings on it, and where the pen arrives
        self.arrive = HashMap::new();
        for b in 0..n.saturating_sub(1) {
            let at = match self.blocks[b].jump {
                Some(j) => self.ring_plan(b, j).back[0],
                None => self.lane_of(b),
            };
            self.arrive.insert(b + 1, at);
        }
        self.rule_x = (0..n)
            .map(|t| {
                let rings = (0..n).filter(|&b| self.blocks[b].jump.map(|j| j.target) == Some(t));
                // (clear of the rings on it, and of their ways out)
                let need = exact::max(rings.map(|b| {
                    self.lane_of(b)
                        + ((Pen::shape_of(self.blocks[b].jump.unwrap())[0] + STUB) * (0.5f64).sqrt() + 2.0) * u
                }));
                match self.arrive.get(&t) {
                    Some(&arrive) => match need {
                        Some(need) if !(need <= arrive + 1e-6) => exact::max2(need, arrive + LINE * u),
                        _ => arrive,
                    },
                    None => exact::max2(need.unwrap_or(0.0), right[t] + 4.0 * u),
                }
            })
            .collect();
    }

    fn shape_of(jmp: Jump) -> [f64; 3] {
        if jmp.op == Op::Call {
            SPIRAL
        } else {
            RING
        }
    }

    // The ring of block b's jump: where it sits, where the pen comes on to it
    // and where it is left.
    fn ring_plan(&self, b: usize, jmp: Jump) -> Plan {
        let [r0, r1, turn] = Pen::shape_of(jmp);
        let c = [self.lane_of(b), self.rule_y[jmp.target]];
        let above = c[1] > self.out[b][1]; // the rule is above us: come from below
        let pole = (if above { -90.0 } else { 90.0 }) * DEG;
        let out = pole + turn * DEG;
        let far = (r0 + STUB) * self.u;
        Plan {
            c,
            pole,
            turn: turn * DEG,
            r0: r0 * self.u,
            r1: r1 * self.u,
            on: [c[0] + r0 * self.u * pole.cos(), c[1] + r0 * self.u * pole.sin()],
            back: [c[0] + far * out.cos(), c[1] + far * out.sin()],
        }
    }

    // ---- drawing it ----------------------------------------------------------------
    // The start circle: 8 units round, and the line leaves it squarely.
    fn start(&mut self) {
        let r = Pen::start_radius() * self.u;
        let to;
        let away;
        if self.ruled[0] {
            to = [self.rule_x[0], self.rule_y[0]];
            away = 90.0 * DEG; // the circle is straight above the rule's end
        } else {
            to = self.row0[0];
            away = 135.0 * DEG; // ... or up and left of where the writing starts
        }
        let c = [to[0] + (r + LINE * self.u) * away.cos(), to[1] + (r + LINE * self.u) * away.sin()];
        let last = away + PI; // the point of the circle nearest to `to`
        let first = last - START * DEG;
        let p = [c[0] + r * first.cos(), c[1] + r * first.sin()];
        let (segs, h1, _) = self.arc(p, first + PI / 2.0, START * DEG, RULER_UNITS as f64 * self.u);
        self.put(Op::Ruler, None, segs, first + PI / 2.0, h1, Role::Ruler, None);
        self.line_to(to, Role::Travel);
    }

    pub fn start_radius() -> f64 {
        RULER_UNITS as f64 / (START * DEG)
    }

    fn draw_rule(&mut self, b: usize) {
        self.line_to([X_ROW * self.u - self.drop[b], self.rule_y[b]], Role::Rule);
        self.items.last_mut().unwrap().target = Some(b);
    }

    // The rows are copied from pass 1, moved into place.
    fn draw_block(&mut self, b: usize) {
        if self.shapes[b].items.is_empty() && b == self.blocks.len() - 1 && self.blocks[b].jump.is_none() {
            return;
        }

        self.line_to(self.row0[b], Role::Travel);
        let o = self.pos;
        let items = std::mem::take(&mut self.shapes[b].items);
        for it in &items {
            let segs = self.moved(it.segs.as_ref().unwrap(), o);
            self.put(it.op, it.arg, segs, it.h0, it.h1, it.role, None);
        }
        self.shapes[b].items = items;
    }

    // From the end of block b: out to the lane, along it to the ring (if the
    // block ends in a jump), and on to where the next rule starts.
    fn travel(&mut self, b: usize, blk: &Block) {
        let jmp = blk.jump;
        if b == self.blocks.len() - 1 && jmp.is_none() {
            return;
        }

        self.line_to([self.lane_of(b), self.pos[1]], Role::Travel);
        if let Some(jmp) = jmp {
            let pl = self.ring_plan(b, jmp);
            self.line_to(pl.on, Role::Travel);
            let h0 = pl.pole + 90.0 * DEG;
            let (segs, h1, _) = if jmp.op == Op::Call {
                self.spiral(pl.c, pl.pole, pl.r0, pl.r1, pl.turn)
            } else {
                self.arc(pl.on, h0, pl.turn, pl.r0 * pl.turn)
            };
            let t0 = geom::tangent_angle(&segs[0], 0.0);
            self.put(jmp.op, None, segs, t0, h1, Role::Jump, Some(jmp.target));
            self.line_to(pl.back, Role::Travel);
        }
        if b == self.blocks.len() - 1 {
            return;
        }

        let x = self.rule_x[b + 1];
        let y = self.rule_y[b + 1];
        if (x - self.pos[0]).abs() > 1e-6 {
            self.line_to([self.pos[0], y + APPROACH * self.u], Role::Travel);
            self.line_to([x, y + APPROACH * self.u], Role::Travel);
        }
        self.line_to([x, y], Role::Travel);
    }
}

// prog: [{op:, arg:, target:}, ...] with targets as instruction indices.
// Returns [items, segs].
pub fn compile(prog: &[Ins], u: f64, width: f64, verify: bool) -> Result<(Vec<Item>, Vec<Seg>), Error> {
    let blocks = split(prog)?;
    let mut pen = Pen::new(blocks, u, width);
    pen.build()?;
    let items = pen.items;
    let segs: Vec<Seg> = items.iter().flat_map(|it| it.segs.clone().unwrap_or_default()).collect();
    if verify {
        check(&items, &decode::decode(&segs, Some(u / 4.0))?)?;
    }
    Ok((items, segs))
}

// Cut the program into blocks: a new block at every jump target and after
// every jump.  A block is {code: [...], jump: {op, target block}}.
pub fn split(prog: &[Ins]) -> Result<Vec<Block>, Error> {
    let mut targets: Vec<usize> = Vec::new();
    for i in prog {
        if let Some(t) = i.target {
            if !targets.contains(&t) {
                targets.push(t);
            }
        }
    }
    let mut starts: Vec<usize> = vec![0];
    starts.extend(targets.iter().copied());
    starts.extend((0..prog.len()).filter(|&i| prog[i].op.is_jump()).map(|i| i + 1));
    starts.retain(|&i| i < prog.len());
    starts.sort();
    starts.dedup();
    let last = match starts.last() {
        Some(&s) => s,
        None => return Err(Error("there is nothing to draw: the program is empty".to_string())),
    };
    let mut ranges: Vec<(usize, usize)> = starts.windows(2).map(|w| (w[0], w[1])).collect();
    ranges.push((last, prog.len()));
    if targets.contains(&prog.len()) {
        ranges.push((prog.len(), prog.len()));
    }
    let mut block_at: HashMap<usize, usize> = HashMap::new();
    for (k, rg) in ranges.iter().enumerate() {
        block_at.entry(rg.0).or_insert(k);
    }
    ranges
        .iter()
        .map(|&(a, b)| {
            let mut code = prog[a..b].to_vec();
            let mut jmp = None;
            if let Some(j) = code.last().copied() {
                if j.op.is_jump() {
                    let tb = j.target.and_then(|t| block_at.get(&t).copied());
                    let tb = tb.ok_or_else(|| {
                        Error(format!(
                            "jump target {} is not a block start",
                            j.target.map(|t| t.to_string()).unwrap_or_default()
                        ))
                    })?;
                    jmp = Some(Jump { op: j.op, target: tb });
                    code.pop();
                }
            }
            Ok(Block { code, jump: jmp })
        })
        .collect()
}

// What is read back must be exactly the signs the pen drew, and every jump
// must go on with the block it was meant for.
pub fn check(items: &[Item], read: &Reading) -> Result<bool, Error> {
    let want: Vec<&Item> = items[1..].iter().filter(|i| i.op != Op::Nop).collect();
    let got = &read.events;
    // where each block starts, counted in signs
    let mut starts: HashMap<usize, usize> = HashMap::new();
    let mut n = 0;
    for i in &items[1..] {
        if i.role == Role::Rule {
            if let Some(t) = i.target {
                starts.insert(t, n);
            }
        }
        if i.op != Op::Nop {
            n += 1;
        }
    }
    for (k, w) in want.iter().enumerate() {
        let g = got.get(k);
        let same = match g {
            Some(g) => g.op == w.op && !(w.op == Op::Push && g.arg != w.arg),
            None => false,
        };
        if !same {
            let say = |o: Option<Op>, a: Option<i64>| match o {
                None => "nothing".to_string(),
                Some(Op::Push) => format!("push {}", a.map(|a| a.to_string()).unwrap_or_default()),
                Some(o) => o.name().to_string(),
            };
            return Err(Error(format!(
                "verify: sign {} should be {} but reads as {}{}",
                k,
                say(Some(w.op), w.arg),
                say(g.map(|g| g.op), g.and_then(|g| g.arg)),
                match g {
                    Some(g) => format!(" (at {}, {})", exact::fmt_f(g.x, 0), exact::fmt_f(-g.y, 0)),
                    None => String::new(),
                }
            )));
        }
    }
    if got.len() != want.len() {
        return Err(Error(format!("verify: drew {} signs but {} are read", want.len(), got.len())));
    }
    for (k, w) in want.iter().enumerate() {
        if !w.op.is_jump() {
            continue;
        }
        let should = w.target.and_then(|t| starts.get(&t).copied());
        if read.partners[k] != should {
            return Err(Error(format!(
                "verify: jump {} should go on at sign {} but goes on at {}",
                k,
                should.map(|s| s.to_string()).unwrap_or_default(),
                read.partners[k].map(|p| p.to_string()).unwrap_or("nil".to_string())
            )));
        }
    }
    Ok(true)
}
