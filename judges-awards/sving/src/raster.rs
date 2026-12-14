// ---------------------------------------------------------------------------
// The trail of the pen, from a picture (PNG).
//
//   * the ink (whatever is darker than halfway between the paper and the
//     ink) is thinned to a line one pixel wide, and that line is a graph:
//     free ends, forks and crossings joined by runs of line;
//   * the pen is followed from the end of the line that is a circle.  At a
//     crossing it goes straight on: of the four ways there, the one opposite
//     the way it came.  A short dead end off a fork is the point of a cusp:
//     the pen went up to the tip and came back;
//   * a stretch with no bend in it is a straight stroke.
//
// What the trail says is read in read.rs.  The only thing not done here is
// zlib's (the flate2 crate).
// ---------------------------------------------------------------------------

use std::collections::HashMap;
use std::f64::consts::PI;
use std::io::Read;

use crate::ops::{Error, RULER_UNITS};
use crate::exact;
use crate::read::{self, Reading, Trail};

pub const MAGIC: &[u8] = b"\x89PNG\r\n\x1a\n";

type Pt = [f64; 2];

pub fn is_png(data: &[u8]) -> bool {
    data.starts_with(MAGIC)
}

fn be32(b: &[u8]) -> usize {
    ((b[0] as usize) << 24) | ((b[1] as usize) << 16) | ((b[2] as usize) << 8) | b[3] as usize
}

fn chans_of(ctype: u8) -> Option<usize> {
    match ctype {
        0 => Some(1),
        2 => Some(3),
        3 => Some(1),
        4 => Some(2),
        6 => Some(4),
        _ => None,
    }
}

// ---- PNG -------------------------------------------------------------------
// -> [width, height, grey]: one byte of luminance per pixel (0 is black),
// transparent pixels shown over white paper.
pub fn read_png(data: &[u8]) -> Result<(usize, usize, Vec<u8>), Error> {
    if !data.starts_with(MAGIC) {
        return Err(Error("not a PNG file".to_string()));
    }
    let mut pos = 8;
    let mut idat: Vec<u8> = Vec::new();
    let mut head: Option<(usize, usize, u8, u8)> = None;
    let mut plte: Option<Vec<[u8; 3]>> = None;
    let mut trns: Option<Vec<u8>> = None;
    while pos + 8 <= data.len() {
        let len = be32(&data[pos..]);
        let kind = &data[pos + 4..pos + 8];
        let body = &data[pos + 8..std::cmp::min(pos + 8 + len, data.len())];
        pos += 12 + len;
        match kind {
            b"IHDR" => {
                if body.len() < 13 {
                    return Err(Error("broken PNG (short IHDR)".to_string()));
                }
                if body[12] != 0 {
                    return Err(Error("interlaced PNG is not supported".to_string()));
                }
                head = Some((be32(body), be32(&body[4..]), body[8], body[9]));
            }
            b"PLTE" => {
                plte = Some(body.chunks(3).map(|c| [c[0], *c.get(1).unwrap_or(&0), *c.get(2).unwrap_or(&0)]).collect())
            }
            b"tRNS" => trns = Some(body.to_vec()),
            b"IDAT" => idat.extend_from_slice(body),
            b"IEND" => break,
            _ => {}
        }
    }
    let (w, h, depth, ctype) = match head {
        Some(hd) if !idat.is_empty() => hd,
        _ => return Err(Error("broken PNG (no IHDR or IDAT)".to_string())),
    };
    let chans = chans_of(ctype).ok_or_else(|| Error(format!("PNG colour type {}?", ctype)))?;
    let bits = chans * depth as usize;
    let stride = (w * bits + 7) / 8;
    let mut raw = Vec::with_capacity(h * (stride + 1));
    if let Err(e) = flate2::read::ZlibDecoder::new(&idat[..]).read_to_end(&mut raw) {
        // (zlib's words for data that stops short; for the rest of what can
        // be wrong with it, the words are flate2's and not zlib's)
        if e.kind() == std::io::ErrorKind::UnexpectedEof {
            return Err(Error("broken PNG (buffer error)".to_string()));
        }
        return Err(Error(format!("broken PNG ({})", e)));
    }
    drop(idat);
    if raw.len() < h * (stride + 1) {
        return Err(Error("broken PNG (short image data)".to_string()));
    }
    let rows = unfilter(&raw, h, stride, std::cmp::max((bits + 7) / 8, 1))?;
    drop(raw);
    Ok((w, h, to_grey(rows, w, h, stride, depth, ctype, plte, trns)?))
}

pub fn unfilter(raw: &[u8], h: usize, stride: usize, bpp: usize) -> Result<Vec<u8>, Error> {
    let mut out = vec![0u8; h * stride];
    for y in 0..h {
        let f = raw[y * (stride + 1)];
        let src = &raw[y * (stride + 1) + 1..y * (stride + 1) + 1 + stride];
        let (before, rest) = out.split_at_mut(y * stride);
        let line = &mut rest[..stride];
        line.copy_from_slice(src);
        let zero;
        let prev: &[u8] = if y == 0 {
            zero = vec![0u8; stride];
            &zero
        } else {
            &before[(y - 1) * stride..]
        };
        match f {
            0 => {}
            1 => {
                for i in bpp..stride {
                    line[i] = line[i].wrapping_add(line[i - bpp]);
                }
            }
            2 => {
                for i in 0..stride {
                    line[i] = line[i].wrapping_add(prev[i]);
                }
            }
            3 => {
                for i in 0..stride {
                    let a = if i >= bpp { line[i - bpp] as u32 } else { 0 };
                    line[i] = line[i].wrapping_add(((a + prev[i] as u32) >> 1) as u8);
                }
            }
            4 => {
                for i in 0..stride {
                    let a = if i >= bpp { line[i - bpp] as i32 } else { 0 };
                    let b = prev[i] as i32;
                    let c = if i >= bpp { prev[i - bpp] as i32 } else { 0 };
                    let p = a + b - c;
                    let pa = (p - a).abs();
                    let pb = (p - b).abs();
                    let pc = (p - c).abs();
                    let pr = if pa <= pb && pa <= pc {
                        a
                    } else if pb <= pc {
                        b
                    } else {
                        c
                    };
                    line[i] = line[i].wrapping_add(pr as u8);
                }
            }
            _ => return Err(Error(format!("broken PNG (filter {})", f))),
        }
    }
    Ok(out)
}

#[allow(clippy::too_many_arguments)]
pub fn to_grey(
    rows: Vec<u8>,
    w: usize,
    h: usize,
    stride: usize,
    depth: u8,
    ctype: u8,
    plte: Option<Vec<[u8; 3]>>,
    trns: Option<Vec<u8>>,
) -> Result<Vec<u8>, Error> {
    if ctype == 0 && depth == 8 {
        return Ok(rows); // the common case, as it is
    }

    let lum = |r: u8, g: u8, b: u8| -> u32 { (r as u32 * 77 + g as u32 * 150 + b as u32 * 29) >> 8 };
    let over = |l: u32, a: u32| -> u32 { (l * a + 255 * (255 - a)) / 255 };
    let palette = || -> Result<Vec<u8>, Error> {
        let alpha = trns.clone().unwrap_or_default();
        let plte = plte.as_ref().ok_or_else(|| Error("broken PNG (no palette)".to_string()))?;
        Ok(plte
            .iter()
            .enumerate()
            .map(|(i, c)| over(lum(c[0], c[1], c[2]), *alpha.get(i).unwrap_or(&255) as u32) as u8)
            .collect())
    };
    let mut out = Vec::with_capacity(w * h);
    if depth < 8 {
        // grey or palette, packed
        let depth = depth as usize;
        let table: Vec<u8> = if ctype == 3 {
            palette()?
        } else {
            (0..(1usize << depth)).map(|v| (v * 255 / ((1 << depth) - 1)) as u8).collect()
        };
        for y in 0..h {
            let row = &rows[y * stride..(y + 1) * stride];
            for x in 0..w {
                let mut v = 0usize;
                for k in (x * depth)..((x + 1) * depth) {
                    v = (v << 1) | ((row[k / 8] >> (7 - k % 8)) & 1) as usize;
                }
                match table.get(v) {
                    Some(&g) => out.push(g),
                    None => return Err(Error("broken PNG (a colour that is not in the palette)".to_string())),
                }
            }
        }
        return Ok(out);
    }
    let step = depth as usize / 8;
    let chans = chans_of(ctype).unwrap();
    let pal = if ctype == 3 { palette()? } else { vec![] };
    for y in 0..h {
        let row = &rows[y * stride..(y + 1) * stride];
        // 16 bits: the high byte will do
        for c in row.chunks(step * chans) {
            let v = |k: usize| c.get(k * step).copied().unwrap_or(0);
            let g = match ctype {
                0 => v(0) as u32,
                2 => lum(v(0), v(1), v(2)),
                3 => *pal.get(v(0) as usize).unwrap_or(&255) as u32,
                4 => over(v(0) as u32, v(1) as u32),
                _ => over(lum(v(0), v(1), v(2)), v(3) as u32),
            };
            out.push(g as u8);
        }
    }
    Ok(out)
}

// PNG data -> Reading
pub fn read(data: &[u8]) -> Result<Reading, Error> {
    let (w, h, grey) = read_png(data)?;
    Reading::new(Tracer::new(Skeleton::new(w, h, grey)?)?.trail)
}

// ===========================================================================
// The ink, thinned to a line one pixel wide, as a graph.
// ===========================================================================
#[derive(Debug, Clone)]
pub struct Node {
    pub id: usize,
    pub x: f64,
    pub y: f64,
    pub ends: Vec<(usize, usize)>, // ends: [[edge id, which end (0/1)], ...]
}

#[derive(Debug, Clone)]
pub struct Edge {
    pub id: usize,
    pub a: usize,
    pub b: usize,
    pub pts: Vec<Pt>, // pts run from node a to node b (pixel centres)
    pub len: f64,
}

pub struct Skeleton {
    pub w: usize,
    pub h: usize,
    nb: [isize; 8],
    m: Vec<u8>,
    pix: Vec<usize>,
    pub nodes: Vec<Node>,
    pub edges: Vec<Option<Edge>>,
    pub width: f64,
    pub ink: usize,
}

// Short spurs are the corners of the line (or dirt) and go; two forks a
// short way apart are one crossing.  A spur longer than that is the stem
// of a cusp and stays.
pub const SPUR: f64 = 1.5; // in line widths
pub const BRIDGE: f64 = 2.0;

const RUN: u8 = 1;
const NODE: u8 = 2;
const USED: u8 = 4;

/// bit k of c
fn bit(c: usize, k: usize) -> usize {
    (c >> k) & 1
}

// how many runs of ink there are round a pixel with these neighbours
fn runs(c: usize) -> usize {
    (0..8).filter(|&k| bit(c, k) == 0 && bit(c, (k + 1) % 8) == 1).count()
}

impl Skeleton {
    // the eight neighbours, clockwise from north
    pub fn new(w: usize, h: usize, grey: Vec<u8>) -> Result<Skeleton, Error> {
        let bw = (w + 2) as isize;
        let mut sk = Skeleton {
            w: w + 2,
            h: h + 2,
            nb: [-bw, -bw + 1, 1, bw + 1, bw, bw - 1, -1, -bw - 1],
            m: Vec::new(),
            pix: Vec::new(),
            nodes: Vec::new(),
            edges: Vec::new(),
            width: 0.0,
            ink: 0,
        };
        sk.find_ink(w, h, grey)?;
        sk.thin();
        sk.tidy();
        sk.build_graph();
        sk.measure()?;
        sk.prune();
        Ok(sk)
    }

    fn xy(&self, i: usize) -> Pt {
        [(i % self.w) as f64 - 1.0 + 0.5, (i / self.w) as f64 - 1.0 + 0.5]
    }

    // ---- ink: darker than halfway between the paper and the ink ----------
    fn find_ink(&mut self, w: usize, h: usize, grey: Vec<u8>) -> Result<(), Error> {
        let step = std::cmp::max(grey.len() / 2_000_000, 1);
        let mut hist = [0usize; 256];
        let mut i = 0;
        while i + 1 <= grey.len() {
            hist[grey[i] as usize] += 1;
            i += step * 97 % 1000 + step;
        }
        let total: usize = hist.iter().sum();
        let mut paper = 0;
        for v in 0..256 {
            if hist[v] > hist[paper] {
                paper = v;
            }
        }
        let dark = (0..256).find(|&v| hist[v] * 2000 >= total).unwrap_or(0);
        let dark = std::cmp::min(dark, paper);
        if paper - dark < 16 {
            return Err(Error("the picture is blank".to_string()));
        }
        let thr = (paper + dark + 1) / 2;
        self.m = vec![0u8; self.w * self.h];
        for y in 0..h {
            let row = &grey[y * w..(y + 1) * w];
            let to = &mut self.m[(y + 1) * self.w + 1..(y + 1) * self.w + 1 + w];
            for x in 0..w {
                to[x] = ((row[x] as usize) < thr) as u8;
            }
        }
        drop(grey);
        self.pix = (0..self.m.len()).filter(|&i| self.m[i] == 1).collect();
        if self.pix.is_empty() {
            return Err(Error("the picture is blank".to_string()));
        }
        self.ink = self.pix.len();
        Ok(())
    }

    #[inline]
    fn at(&self, i: usize, d: isize) -> usize {
        (i as isize + d) as usize
    }

    #[inline]
    fn code(&self, i: usize) -> usize {
        let m = &self.m;
        let nb = &self.nb;
        let g = |k: usize| m[(i as isize + nb[k]) as usize] as usize;
        g(0) | (g(1) << 1) | (g(2) << 2) | (g(3) << 3) | (g(4) << 4) | (g(5) << 5) | (g(6) << 6) | (g(7) << 7)
    }

    // ---- Zhang-Suen thinning, looking only where something has changed ----
    fn thin(&mut self) {
        let tab: Vec<Vec<bool>> = (0..2)
            .map(|s| {
                (0..256usize)
                    .map(|c| {
                        let b = c.count_ones();
                        if !((2..=6).contains(&b) && runs(c) == 1) {
                            return false;
                        }
                        let (n, e, so, we) = (bit(c, 0), bit(c, 2), bit(c, 4), bit(c, 6));
                        if s == 0 {
                            (n & e & so) == 0 && (e & so & we) == 0
                        } else {
                            (n & e & we) == 0 && (n & so & we) == 0
                        }
                    })
                    .collect()
            })
            .collect();
        let mut dirty = [self.pix.clone(), self.pix.clone()];
        let mut mark = [vec![1u8; self.m.len()], vec![1u8; self.m.len()]];
        loop {
            let mut gone = 0;
            for s in 0..2 {
                let cand = std::mem::take(&mut dirty[s]);
                for &i in &cand {
                    mark[s][i] = 0;
                }
                let del: Vec<usize> =
                    cand.iter().copied().filter(|&i| self.m[i] == 1 && tab[s][self.code(i)]).collect();
                for &i in &del {
                    self.m[i] = 0;
                }
                gone += del.len();
                for &i in &del {
                    for d in self.nb {
                        let j = self.at(i, d);
                        if self.m[j] != 1 {
                            continue;
                        }
                        for t in 0..2 {
                            if mark[t][j] != 0 {
                                continue;
                            }
                            mark[t][j] = 1;
                            dirty[t].push(j);
                        }
                    }
                }
            }
            if gone == 0 {
                break;
            }
        }
        let m = &self.m;
        self.pix.retain(|&i| m[i] == 1);
    }

    // ---- take out the pixels that are one too many -------------------------
    // (the corners of staircases, and every other pixel of a slanting line
    // left two pixels wide: a pixel that is not an end, and whose neighbours
    // stay in one piece without it)
    fn tidy(&mut self) {
        let simple: Vec<bool> = (0..256usize)
            .map(|c| {
                let b = c.count_ones();
                if b < 2 {
                    return false;
                }
                // 8-connected pieces of the neighbours, where the orthogonal ones
                // join their diagonal neighbours
                let mut seen = 0usize;
                let mut pieces = 0;
                for k in 0..8usize {
                    if bit(c, k) == 0 || bit(seen, k) == 1 {
                        continue;
                    }
                    pieces += 1;
                    let mut stack = vec![k];
                    while let Some(q) = stack.pop() {
                        if bit(seen, q) == 1 {
                            continue;
                        }
                        seen |= 1 << q;
                        let q = q as isize;
                        let adj: Vec<isize> =
                            if q % 2 == 0 { vec![q - 1, q + 1, q - 2, q + 2] } else { vec![q - 1, q + 1] };
                        for r in adj {
                            let r = r.rem_euclid(8) as usize;
                            if bit(c, r) == 1 && bit(seen, r) == 0 {
                                stack.push(r);
                            }
                        }
                    }
                }
                pieces == 1
            })
            .collect();
        for n in 0..self.pix.len() {
            let i = self.pix[n];
            let c = self.code(i);
            if simple[c] && c.count_ones() <= 4 {
                self.m[i] = 0;
            }
        }
        let m = &self.m;
        self.pix.retain(|&i| m[i] == 1);
    }

    // ---- the graph -----------------------------------------------------------
    // A pixel with exactly two neighbours that do not touch each other is on
    // a run of line; every other pixel is part of a node.
    fn build_graph(&mut self) {
        let mut kind = vec![0u8; self.m.len()];
        for &i in &self.pix {
            let c = self.code(i);
            kind[i] = if c.count_ones() == 2 && runs(c) == 2 { RUN } else { NODE };
        }
        // (which node a pixel is part of; and the pixels in the order they were taken)
        let mut node_of: HashMap<usize, usize> = HashMap::new();
        let mut taken: Vec<(usize, usize)> = Vec::new();
        self.nodes = Vec::new();
        for &i in &self.pix {
            if !(kind[i] == NODE && !node_of.contains_key(&i)) {
                continue;
            }
            let id = self.nodes.len();
            let mut stack = vec![i];
            let mut cluster = Vec::new();
            node_of.insert(i, id);
            taken.push((i, id));
            while let Some(p) = stack.pop() {
                cluster.push(p);
                for d in self.nb {
                    let q = self.at(p, d);
                    if !(kind[q] == NODE && !node_of.contains_key(&q)) {
                        continue;
                    }
                    node_of.insert(q, id);
                    taken.push((q, id));
                    stack.push(q);
                }
            }
            let cx = exact::sum(cluster.iter().map(|&p| self.xy(p)[0])) / cluster.len() as f64;
            let cy = exact::sum(cluster.iter().map(|&p| self.xy(p)[1])) / cluster.len() as f64;
            self.nodes.push(Node { id, x: cx, y: cy, ends: vec![] });
        }
        self.edges = Vec::new();
        for &(p, a) in &taken {
            for d in self.nb {
                let q = self.at(p, d);
                if !(kind[q] == RUN) {
                    continue; // (not on a run, or used already)
                }
                let mut chain = vec![q];
                kind[q] |= USED;
                let mut prev = p;
                let mut cur = q;
                let mut b = None;
                loop {
                    // a pixel on a run has two neighbours: where we came from, and this
                    let nxt = self.nb.iter().map(|&e| self.at(cur, e)).find(|&r| r != prev && kind[r] != 0);
                    let nxt = match nxt {
                        Some(n) => n,
                        None => break,
                    };
                    if kind[nxt] == NODE {
                        b = Some(node_of[&nxt]);
                        break;
                    }
                    if kind[nxt] & USED != 0 {
                        break;
                    }
                    kind[nxt] |= USED;
                    chain.push(nxt);
                    prev = cur;
                    cur = nxt;
                }
                if let Some(b) = b {
                    let id = self.edges.len();
                    let pts = chain.iter().map(|&p| self.xy(p)).collect();
                    self.edges.push(Some(Edge { id, a, b, pts, len: 0.0 }));
                    self.nodes[a].ends.push((id, 0));
                    self.nodes[b].ends.push((id, 1));
                }
            }
        }
        // (the picture itself is done with)
        self.m = Vec::new();
        self.pix = Vec::new();
    }

    pub fn length(pts: &[Pt]) -> f64 {
        exact::sum(pts.windows(2).map(|w| (w[1][0] - w[0][0]).hypot(w[1][1] - w[0][1])))
    }

    // the whole run of an edge, from the middle of one node to the other
    pub fn course(&self, e: &Edge) -> Vec<Pt> {
        let a = &self.nodes[e.a];
        let b = &self.nodes[e.b];
        let mut c = Vec::with_capacity(e.pts.len() + 2);
        c.push([a.x, a.y]);
        c.extend_from_slice(&e.pts);
        c.push([b.x, b.y]);
        c
    }

    fn measure_edge(&mut self, id: usize) {
        let len = Skeleton::length(&self.course(self.edges[id].as_ref().unwrap()));
        self.edges[id].as_mut().unwrap().len = len;
    }

    // the line width is the ink divided by the length of the line
    fn measure(&mut self) -> Result<(), Error> {
        for id in 0..self.edges.len() {
            self.measure_edge(id);
        }
        let total = exact::sum(self.edges.iter().map(|e| e.as_ref().unwrap().len));
        if total < 8.0 {
            return Err(Error("there is no line in the picture".to_string()));
        }
        self.width = self.ink as f64 / total;
        Ok(())
    }

    fn degree(&self, n: usize) -> usize {
        self.nodes[n].ends.len()
    }

    // ---- tidy the graph ------------------------------------------------------
    fn prune(&mut self) {
        loop {
            let mut changed = false;
            for id in 0..self.edges.len() {
                let (a, b, len) = match &self.edges[id] {
                    None => continue,
                    Some(e) => (e.a, e.b, e.len),
                };
                if a == b {
                    continue;
                }
                let (da, db) = (self.degree(a), self.degree(b));
                if (da == 1 && db >= 3 || db == 1 && da >= 3) && len < SPUR * self.width {
                    self.remove(id);
                    changed = true;
                } else if da >= 3 && db >= 3 && len < BRIDGE * self.width && da + db - 2 <= 4 {
                    self.contract(id);
                    changed = true;
                }
            }
            changed |= self.splice();
            if !changed {
                break;
            }
        }
    }

    fn remove(&mut self, id: usize) {
        let (a, b) = {
            let e = self.edges[id].as_ref().unwrap();
            (e.a, e.b)
        };
        for n in [a, b] {
            self.nodes[n].ends.retain(|&(i, _)| i != id);
        }
        self.edges[id] = None;
    }

    // the two nodes of e become one, halfway
    fn contract(&mut self, id: usize) {
        let (a, b) = {
            let e = self.edges[id].as_ref().unwrap();
            (e.a, e.b)
        };
        self.remove(id);
        self.nodes[a].x = (self.nodes[a].x + self.nodes[b].x) / 2.0;
        self.nodes[a].y = (self.nodes[a].y + self.nodes[b].y) / 2.0;
        let ends = std::mem::take(&mut self.nodes[b].ends);
        for (i, k) in ends {
            let f = self.edges[i].as_mut().unwrap();
            if k == 0 {
                f.a = a;
            } else {
                f.b = a;
            }
            self.nodes[a].ends.push((i, k));
        }
        for n in 0..self.nodes[a].ends.len() {
            let i = self.nodes[a].ends[n].0;
            self.measure_edge(i);
        }
    }

    // a node with two ends left is no node: its two edges are one
    fn splice(&mut self) -> bool {
        let mut changed = false;
        for n in 0..self.nodes.len() {
            if self.degree(n) != 2 {
                continue;
            }
            let (i1, k1) = self.nodes[n].ends[0];
            let (i2, k2) = self.nodes[n].ends[1];
            if i1 == i2 {
                continue; // a ring on its own
            }
            let e1 = self.edges[i1].take().unwrap();
            let e2 = self.edges[i2].take().unwrap();
            let rev = |mut v: Vec<Pt>| {
                v.reverse();
                v
            };
            let from = if k1 == 0 { e1.b } else { e1.a };
            let to = if k2 == 0 { e2.b } else { e2.a };
            let mut pts = if k1 == 0 { rev(e1.pts) } else { e1.pts }; // running INTO n
            let p2 = if k2 == 0 { e2.pts } else { rev(e2.pts) }; // running OUT of n
            pts.push([self.nodes[n].x, self.nodes[n].y]);
            pts.extend(p2);
            self.edges[i1] = Some(Edge { id: i1, a: from, b: to, pts, len: 0.0 });
            self.measure_edge(i1);
            for e in self.nodes[from].ends.iter_mut() {
                if e.0 == i1 && e.1 == k1 ^ 1 {
                    *e = (i1, 0);
                }
            }
            for e in self.nodes[to].ends.iter_mut() {
                if e.0 == i2 && e.1 == k2 ^ 1 {
                    *e = (i1, 1);
                }
            }
            self.nodes[n].ends = vec![];
            changed = true;
        }
        changed
    }
}

// ===========================================================================
// The pen followed along the graph, from the start circle to the end.
// ===========================================================================
pub const STEM: f64 = 6.0; // a dead end shorter than this many line widths is the stem of a cusp

pub struct Tracer {
    sk: Skeleton,
    lw: f64,
    nodes: Vec<usize>,
    edges: Vec<usize>,
    start: usize,
    finish: usize,
    ring_len: f64,
    unit: f64,
    px: Vec<f64>,
    py: Vec<f64>,
    len: Vec<f64>,
    visits: Vec<(usize, Vec<usize>)>,
    stems: Vec<[Option<usize>; 3]>,
    pub trail: Trail,
}

fn fail_at(msg: &str, x: f64, y: f64) -> Error {
    Error(format!("{} at ({}, {}) in the picture", msg, exact::fmt_f(x, 0), exact::fmt_f(y, 0)))
}

impl Tracer {
    pub fn new(sk: Skeleton) -> Result<Tracer, Error> {
        let lw = sk.width;
        let mut t = Tracer {
            sk,
            lw,
            nodes: vec![],
            edges: vec![],
            start: 0,
            finish: 0,
            ring_len: 0.0,
            unit: 0.0,
            px: vec![],
            py: vec![],
            len: vec![],
            visits: vec![],
            stems: vec![],
            trail: Trail {
                px: vec![],
                py: vec![],
                len: vec![],
                straight: vec![],
                tips: vec![],
                meets: vec![],
                unit: 0.0,
                width: 0.0,
                from: 0,
                grain: 1.0,
            },
        };
        t.main_piece()?;
        t.find_ends()?;
        t.follow()?;
        t.smooth();
        let straight = t.straights();
        let mut tips = Vec::new();
        for s in &t.stems {
            match s {
                [Some(a), Some(tip), Some(b)] => tips.push([*a, *tip, *b]),
                _ => return Err(Error("the pen went up to a tip and did not come back".to_string())),
            }
        }
        let ring_len = t.ring_len;
        let from = t.len.partition_point(|&v| !(v >= ring_len));
        t.trail = Trail {
            px: std::mem::take(&mut t.px),
            py: std::mem::take(&mut t.py),
            straight,
            tips,
            meets: t.visits.iter().filter(|(_, v)| v.len() == 2).map(|(_, v)| [v[0], v[1]]).collect(),
            unit: t.unit,
            width: t.lw,
            from: if from < t.len.len() { from } else { 0 },
            len: std::mem::take(&mut t.len),
            grain: 1.0,
        };
        Ok(t)
    }

    fn edge(&self, id: usize) -> &Edge {
        self.sk.edges[id].as_ref().unwrap()
    }

    // ---- only the biggest piece of line is the program ---------------------
    fn main_piece(&mut self) -> Result<(), Error> {
        let mut comp: HashMap<usize, usize> = HashMap::new();
        for n in &self.sk.nodes {
            if comp.contains_key(&n.id) || n.ends.is_empty() {
                continue;
            }
            let mut stack = vec![n.id];
            comp.insert(n.id, n.id);
            while let Some(m) = stack.pop() {
                for &(id, k) in &self.sk.nodes[m].ends {
                    let o = other(self.edge(id), k);
                    if comp.contains_key(&o) {
                        continue;
                    }
                    comp.insert(o, n.id);
                    stack.push(o);
                }
            }
        }
        // (the pieces, in the order they were first come to)
        let mut size: Vec<(usize, f64)> = Vec::new();
        for e in self.sk.edges.iter().flatten() {
            let c = comp[&e.a];
            match size.iter_mut().find(|(k, _)| *k == c) {
                Some((_, v)) => *v += e.len,
                None => size.push((c, 0.0 + e.len)),
            }
        }
        if size.is_empty() {
            return Err(Error("there is no line in the picture".to_string()));
        }
        let mut best = size[0];
        for &s in &size {
            if s.1 > best.1 {
                best = s;
            }
        }
        let best = best.0;
        self.nodes = self.sk.nodes.iter().filter(|n| comp.get(&n.id) == Some(&best)).map(|n| n.id).collect();
        self.edges = self.sk.edges.iter().flatten().filter(|e| comp.get(&e.a) == Some(&best)).map(|e| e.id).collect();
        Ok(())
    }

    fn is_stem(&self, node: &Node) -> bool {
        if node.ends.len() != 1 {
            return false;
        }
        let (id, k) = node.ends[0];
        let e = self.edge(id);
        e.len < STEM * self.lw && self.sk.nodes[other(e, k)].ends.len() == 3
    }

    // the points of edge e, walked from its end k
    fn walk(&self, e: &Edge, k: usize) -> Vec<Pt> {
        let mut c = self.sk.course(e);
        if k != 0 {
            c.reverse();
        }
        c
    }

    // ---- the two ends of the line; the one that is a circle is the start ---
    fn find_ends(&mut self) -> Result<(), Error> {
        let ends: Vec<usize> = self
            .nodes
            .iter()
            .copied()
            .filter(|&n| self.sk.nodes[n].ends.len() == 1 && !self.is_stem(&self.sk.nodes[n]))
            .collect();
        if ends.len() != 2 {
            return Err(Error(format!(
                "the line should have two ends, but it has {} in the picture: {}",
                ends.len(),
                ends.iter()
                    .take(6)
                    .map(|&n| format!("({}, {})", exact::fmt_f(self.sk.nodes[n].x, 0), exact::fmt_f(self.sk.nodes[n].y, 0)))
                    .collect::<Vec<_>>()
                    .join(" ")
            )));
        }
        let rings: Vec<Option<f64>> = ends
            .iter()
            .map(|&n| {
                let (id, k) = self.sk.nodes[n].ends[0];
                self.ring_length(&self.walk(self.edge(id), k))
            })
            .collect();
        if rings.iter().all(|r| r.is_none()) {
            return Err(Error("neither end of the line is a start circle".to_string()));
        }
        if rings.iter().all(|r| r.is_some()) {
            return Err(Error("both ends of the line are circles: which is the start?".to_string()));
        }
        let s = if rings[0].is_some() { 0 } else { 1 };
        self.start = ends[s];
        self.finish = ends[1 - s];
        self.ring_len = rings[s].unwrap();
        self.unit = rings[s].unwrap() / RULER_UNITS as f64;
        Ok(())
    }

    // If the line begins by going round in a circle, how long that circle is.
    fn ring_length(&self, pts: &[Pt]) -> Option<f64> {
        let step = 2.0 * self.lw;
        let q = resample(pts, step);
        if q.len() < 8 {
            return None;
        }
        // which way the line is going at each point (from the point before
        // it to the point after it), and how much that changes at each step
        let way: Vec<f64> = (1..std::cmp::min(q.len() - 1, 200))
            .map(|i| (q[i + 1][1] - q[i - 1][1]).atan2(q[i + 1][0] - q[i - 1][0]))
            .collect();
        let mut bends: Vec<f64> = Vec::new();
        for w in way.windows(2) {
            let mut d = w[1] - w[0];
            while d > PI {
                d -= 2.0 * PI;
            }
            while d < -PI {
                d += 2.0 * PI;
            }
            // a circle bends the same way by the same amount at every step
            if bends.len() >= 5 {
                let mut sorted = bends.clone();
                sorted.sort_by(|p, q| p.partial_cmp(q).unwrap());
                let mid = sorted[bends.len() / 2];
                if d * mid <= 0.0 || d.abs() < 0.25 * mid.abs() {
                    break;
                }
            }
            bends.push(d);
        }
        if exact::sum(bends.iter().copied()).abs() < 230.0 * PI / 180.0 {
            return None;
        }
        // a circle through the first three quarters of it, then as far as the
        // line keeps to it (roughly: the circle is drawn by hand).  The line
        // leaves the circle squarely, so where it is seen to have left it, it
        // has gone as far beyond the end of the circle as it is off it
        let upto = ((bends.len() + 2) as f64 * 0.75).round() as usize;
        let (cx, cy, r) = circle(&q[..std::cmp::min(upto + 1, q.len())])?;
        let tol = exact::max([0.12 * r, 0.35 * self.lw, 1.0]).unwrap();
        let mut len = 0.0;
        let mut left = false;
        for w in pts.windows(2) {
            let (a, b) = (w[0], w[1]);
            left = ((b[0] - cx).hypot(b[1] - cy) - r).abs() > tol;
            if left {
                break;
            }
            len += (b[0] - a[0]).hypot(b[1] - a[1]);
        }
        if left {
            len -= tol;
        }
        if len < 3.6 * r {
            None
        } else {
            Some(len)
        }
    }

    // the way edge e leaves its end k: a unit vector from the node
    fn heading(&self, e: &Edge, k: usize) -> Pt {
        let c = self.walk(e, k);
        let mut far = c[0];
        let mut acc = 0.0;
        for w in c.windows(2) {
            let (a, b) = (w[0], w[1]);
            acc += (b[0] - a[0]).hypot(b[1] - a[1]);
            far = b;
            if acc >= 2.5 * self.lw {
                break;
            }
        }
        let dx = far[0] - c[0][0];
        let dy = far[1] - c[0][1];
        let l = dx.hypot(dy);
        if l < 1e-9 {
            [0.0, 0.0]
        } else {
            [dx / l, dy / l]
        }
    }

    // ---- follow the pen ------------------------------------------------------
    // At a crossing: straight on.  At a fork with a stem: up the stem to the
    // tip and back, then out by the other arm.
    fn follow(&mut self) -> Result<(), Error> {
        let mut px: Vec<f64> = Vec::new();
        let mut py: Vec<f64> = Vec::new();
        let mut visits: Vec<(usize, Vec<usize>)> = Vec::new();
        let mut stems: Vec<[Option<usize>; 3]> = Vec::new();
        let mut used: HashMap<usize, usize> = HashMap::new();
        let first = &self.sk.nodes[self.start];
        let (mut id, mut k) = first.ends[0];
        // from here on, y points up
        px.push(first.x);
        py.push(-first.y);
        let mut steps = 0;
        loop {
            let e = self.edge(id);
            *used.entry(id).or_insert(0) += 1;
            steps += 1;
            if steps > 4 * self.edges.len() + 8 {
                return Err(Error("the line goes round and round".to_string()));
            }
            for p in &self.walk(e, k)[1..] {
                px.push(p[0]);
                py.push(-p[1]);
            }
            let node = &self.sk.nodes[other(e, k)];
            let back = k ^ 1;
            let here = px.len() - 1;
            if node.id == self.finish {
                break;
            }
            match node.ends.len() {
                1 => {
                    if !self.is_stem(node) {
                        return Err(fail_at("the line breaks off", node.x, node.y));
                    }
                    match stems.last_mut() {
                        Some(s) => s[1] = Some(here),
                        None => return Err(fail_at("the line breaks off", node.x, node.y)),
                    }
                    k = back; // and back down the stem
                }
                3 => {
                    let st: Vec<(usize, usize)> = node
                        .ends
                        .iter()
                        .copied()
                        .filter(|&(i, kk)| self.is_stem(&self.sk.nodes[other(self.edge(i), kk)]))
                        .collect();
                    if st.len() != 1 {
                        return Err(fail_at("the line forks", node.x, node.y));
                    }
                    let (sid, sk_) = st[0];
                    if id == sid {
                        match stems.last_mut() {
                            Some(s) => s[2] = Some(here),
                            None => return Err(fail_at("the line forks", node.x, node.y)),
                        }
                        let nxt = node
                            .ends
                            .iter()
                            .copied()
                            .find(|&(i, _)| i != sid && used.get(&i).copied().unwrap_or(0) == 0);
                        match nxt {
                            Some(n) => (id, k) = n,
                            None => return Err(fail_at("the line forks", node.x, node.y)),
                        }
                    } else {
                        stems.push([Some(here), None, None]);
                        id = sid;
                        k = sk_;
                    }
                }
                4 => {
                    match visits.iter_mut().find(|(n, _)| *n == node.id) {
                        Some((_, v)) => v.push(here),
                        None => visits.push((node.id, vec![here])),
                    }
                    // two strokes cross: going round the crossing their ends come in
                    // turn, so the way out is the end opposite the way in
                    let keys: Vec<f64> = node
                        .ends
                        .iter()
                        .map(|&(i, kk)| {
                            let d = self.heading(self.edge(i), kk);
                            d[1].atan2(d[0])
                        })
                        .collect();
                    let ring: Vec<(usize, usize)> =
                        exact::sort_by_order(&keys).into_iter().map(|n| node.ends[n]).collect();
                    let at = match ring.iter().position(|&(i, kk)| i == id && kk == back) {
                        Some(at) => at,
                        None => return Err(fail_at("the line forks", node.x, node.y)),
                    };
                    (id, k) = ring[(at + 2) % 4];
                }
                n => return Err(fail_at(&format!("{} strokes meet", n), node.x, node.y)),
            }
        }
        let left: Vec<usize> = self.edges.iter().copied().filter(|i| used.get(i).copied().unwrap_or(0) == 0).collect();
        if !left.is_empty() {
            let mut e = self.edge(left[0]);
            for &i in &left {
                if self.edge(i).len > e.len {
                    e = self.edge(i);
                }
            }
            let p = self.sk.course(e)[e.pts.len() / 2];
            return Err(fail_at(
                &format!("the pen never came to {} stretch(es) of the line, such as the one", left.len()),
                p[0],
                p[1],
            ));
        }
        let mut len = vec![0.0];
        for i in 1..px.len() {
            len.push(len[i - 1] + (px[i] - px[i - 1]).hypot(py[i] - py[i - 1]));
        }
        self.px = px;
        self.py = py;
        self.len = len;
        self.visits = visits;
        self.stems = stems;
        Ok(())
    }

    // ---- a little smoothing takes the pixel steps out ---------------------
    fn smooth(&mut self) {
        let k = std::cmp::max((self.lw / 3.0).round() as usize, 1);
        let n = self.px.len();
        let mut sx = vec![0.0; n];
        let mut sy = vec![0.0; n];
        for i in 0..n {
            let mut a = i.saturating_sub(k);
            let mut b = std::cmp::min(i + k, n - 1);
            if i < k || i + k > n - 1 {
                a = i;
                b = i;
            }
            sx[i] = exact::sum(self.px[a..=b].iter().copied()) / (b - a + 1) as f64;
            sy[i] = exact::sum(self.py[a..=b].iter().copied()) / (b - a + 1) as f64;
        }
        self.px = sx;
        self.py = sy;
    }

    // ---- straight strokes: the stretches with no bend in them ---------------
    // The line is cut wherever it is furthest off the straight (Douglas and
    // Peucker's way); then the cuts that are not at a bend are mended.
    fn straights(&self) -> Vec<bool> {
        // (a line that is not quite level or upright comes in pixel steps)
        let tol = exact::max2(1.0, 0.2 * self.lw);
        let mut cuts = vec![0, self.px.len() - 1];
        let mut stack = vec![(0, self.px.len() - 1)];
        while let Some((a, b)) = stack.pop() {
            match self.furthest(a, b) {
                Some((at, worst)) if worst > tol => {
                    cuts.push(at);
                    stack.push((a, at));
                    stack.push((at, b));
                }
                _ => {}
            }
        }
        cuts.sort();
        let mut kept = vec![cuts[0]];
        for &c in &cuts[1..] {
            while kept.len() >= 2 && self.furthest(kept[kept.len() - 2], c).map(|f| f.1).unwrap_or(0.0) <= tol {
                kept.pop();
            }
            kept.push(c);
        }
        let mut straight = vec![false; self.px.len()];
        for w in kept.windows(2) {
            let (a, b) = (w[0], w[1]);
            if self.len[b] - self.len[a] < read::STRAIGHT * self.unit {
                continue;
            }
            for i in a..=b {
                straight[i] = true;
            }
        }
        straight
    }

    // the point between a and b that is furthest off the straight line from
    // a to b, and how far: [index, distance]
    fn furthest(&self, a: usize, b: usize) -> Option<(usize, f64)> {
        if b < a + 2 {
            return None;
        }
        let ax = self.px[a];
        let ay = self.py[a];
        let dx = self.px[b] - ax;
        let dy = self.py[b] - ay;
        let l = dx.hypot(dy);
        let mut worst = -1.0;
        let mut at = a + 1;
        for i in (a + 1)..b {
            let d = if l < 1e-9 {
                (self.px[i] - ax).hypot(self.py[i] - ay)
            } else {
                ((self.px[i] - ax) * dy - (self.py[i] - ay) * dx).abs() / l
            };
            if d > worst {
                worst = d;
                at = i;
            }
        }
        Some((at, worst))
    }
}

fn other(e: &Edge, k: usize) -> usize {
    if k == 0 {
        e.b
    } else {
        e.a
    }
}

fn resample(pts: &[Pt], step: f64) -> Vec<Pt> {
    let mut out = vec![pts[0]];
    let mut acc = 0.0;
    for w in pts.windows(2) {
        let (a, b) = (w[0], w[1]);
        acc += (b[0] - a[0]).hypot(b[1] - a[1]);
        if acc >= step {
            out.push(b);
            acc = 0.0;
        }
    }
    out
}

// least squares circle (Kasa): [cx, cy, r]
fn circle(pts: &[Pt]) -> Option<(f64, f64, f64)> {
    let n = pts.len() as f64;
    let mx = exact::sum(pts.iter().map(|p| p[0])) / n;
    let my = exact::sum(pts.iter().map(|p| p[1])) / n;
    let (mut suu, mut suv, mut svv, mut suuu, mut svvv, mut suvv, mut svuu) = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0);
    for p in pts {
        let u = p[0] - mx;
        let v = p[1] - my;
        suu += u * u;
        suv += u * v;
        svv += v * v;
        suuu += u * u * u;
        svvv += v * v * v;
        suvv += u * v * v;
        svuu += v * u * u;
    }
    let det = suu * svv - suv * suv;
    if det.abs() < 1e-9 {
        return None;
    }
    let b1 = (suuu + suvv) / 2.0;
    let b2 = (svvv + svuu) / 2.0;
    let uc = (b1 * svv - b2 * suv) / det;
    let vc = (b2 * suu - b1 * suv) / det;
    Some((mx + uc, my + vc, (uc * uc + vc * vc + (suu + svv) / n).sqrt()))
}
