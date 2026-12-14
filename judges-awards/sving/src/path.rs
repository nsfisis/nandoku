// Sving: path parser.
//
// A Sving program is an SVG file with exactly ONE <path>, and that path is ONE
// pen stroke: a single "M" at the start, no pen lifts.  Everything else in the
// file (other elements, attributes, transforms) is ignored.  A bare path string
// (the contents of d="...") is accepted as well.
//
// Coordinates are read as SVG draws them (y DOWN) and flipped on the way in, so
// inside the decoder y points UP and "anticlockwise" means what the eye sees.
//
// Supported commands: M m L l H h V v C c S s Q q T t Z z
// Everything is converted to cubic Bezier segments.
//
// (Each kind of token is looked for by a small function of its own.)

use crate::ops::Error;
use crate::exact;

pub type Pt = [f64; 2];
pub type Seg = [Pt; 4];

fn is_space(b: u8) -> bool {
    matches!(b, b' ' | b'\t' | b'\n' | b'\x0b' | b'\x0c' | b'\r')
}

fn is_word(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_'
}

fn find(text: &[u8], pat: &[u8], from: usize) -> Option<usize> {
    if pat.is_empty() || text.len() < pat.len() {
        return None;
    }
    (from..=(text.len() - pat.len())).find(|&i| &text[i..i + pat.len()] == pat)
}

fn skip_space(text: &[u8], mut i: usize) -> usize {
    while i < text.len() && is_space(text[i]) {
        i += 1;
    }
    i
}

/// CMD = /[MmLlHhVvCcQqSsTtZz]/
fn is_cmd(b: u8) -> bool {
    b"MmLlHhVvCcQqSsTtZz".contains(&b)
}

/// NUM = /[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?/ at i -> where it ends
fn num_at(t: &[u8], i: usize) -> Option<usize> {
    let mut j = i;
    if j < t.len() && (t[j] == b'-' || t[j] == b'+') {
        j += 1;
    }
    let digits = |mut k: usize| {
        while k < t.len() && t[k].is_ascii_digit() {
            k += 1;
        }
        k
    };
    let d = digits(j);
    if d > j {
        j = d;
        if j < t.len() && t[j] == b'.' {
            j = digits(j + 1);
        }
    } else if j < t.len() && t[j] == b'.' && digits(j + 1) > j + 1 {
        j = digits(j + 1);
    } else {
        return None;
    }
    if j < t.len() && (t[j] == b'e' || t[j] == b'E') {
        let mut k = j + 1;
        if k < t.len() && (t[k] == b'-' || t[k] == b'+') {
            k += 1;
        }
        if digits(k) > k {
            j = digits(k);
        }
    }
    Some(j)
}

/// text.gsub(/<!--.*?-->/m, ' ')
fn without_comments(text: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(text.len());
    let mut i = 0;
    while i < text.len() {
        if text[i..].starts_with(b"<!--") {
            if let Some(e) = find(text, b"-->", i + 4) {
                out.push(b' ');
                i = e + 3;
                continue;
            }
        }
        out.push(text[i]);
        i += 1;
    }
    out
}

/// text.scan(/<path\b[^>]*>/mi)
fn path_elements(text: &[u8]) -> Vec<&[u8]> {
    let mut out = Vec::new();
    let mut i = 0;
    while i + 5 <= text.len() {
        if text[i] == b'<'
            && text[i + 1..i + 5].eq_ignore_ascii_case(b"path")
            && !(i + 5 < text.len() && is_word(text[i + 5]))
        {
            if let Some(e) = (i + 5..text.len()).find(|&k| text[k] == b'>') {
                out.push(&text[i..=e]);
                i = e + 1;
                continue;
            }
        }
        i += 1;
    }
    out
}

/// text =~ /<\s*(svg|path)\b/i
fn svg_file(text: &[u8]) -> bool {
    (0..text.len()).any(|i| {
        if text[i] != b'<' {
            return false;
        }
        let j = skip_space(text, i + 1);
        [&b"svg"[..], &b"path"[..]].iter().any(|w| {
            j + w.len() <= text.len()
                && text[j..j + w.len()].eq_ignore_ascii_case(w)
                && !(j + w.len() < text.len() && is_word(text[j + w.len()]))
        })
    })
}

// The d="" attribute of the one and only <path> of an SVG file.
pub fn svg_d(text: &[u8]) -> Result<Vec<u8>, Error> {
    let text = without_comments(text);
    let paths = path_elements(&text);
    if paths.is_empty() {
        return Err(Error("no <path> found in the SVG".to_string()));
    }
    if paths.len() > 1 {
        return Err(Error(format!("a Sving program has exactly one <path>, this SVG has {}", paths.len())));
    }
    // /\sd\s*=\s*(?:"([^"]*)"|'([^']*)')/m
    let el = paths[0];
    for i in 0..el.len() {
        if !(is_space(el[i]) && i + 1 < el.len() && el[i + 1] == b'd') {
            continue;
        }
        let j = skip_space(el, i + 2);
        if !(j < el.len() && el[j] == b'=') {
            continue;
        }
        let j = skip_space(el, j + 1);
        if !(j < el.len() && (el[j] == b'"' || el[j] == b'\'')) {
            continue;
        }
        if let Some(e) = (j + 1..el.len()).find(|&k| el[k] == el[j]) {
            return Ok(el[j + 1..e].to_vec());
        }
    }
    Err(Error("the <path> has no d=\"...\" attribute".to_string()))
}

// The line width of the one <path> (SVG's default is 1); nil for a bare path.
pub fn stroke_width(text: &[u8]) -> Option<f64> {
    if !svg_file(text) {
        return None;
    }
    let text = without_comments(text);
    let paths = path_elements(&text);
    let el = *paths.first()?;
    let name = b"stroke-width";
    // [-+.\d eE]+
    let number = |from: usize| -> Option<&[u8]> {
        let mut e = from;
        while e < el.len() && (b"-+. eE".contains(&el[e]) || el[e].is_ascii_digit()) {
            e += 1;
        }
        if e > from {
            Some(&el[from..e])
        } else {
            None
        }
    };
    // /\sstroke-width\s*=\s*["']\s*([-+.\d eE]+)/
    for i in 0..el.len() {
        if !(is_space(el[i]) && el[i + 1..].starts_with(name)) {
            continue;
        }
        let j = skip_space(el, i + 1 + name.len());
        if !(j < el.len() && el[j] == b'=') {
            continue;
        }
        let j = skip_space(el, j + 1);
        if !(j < el.len() && (el[j] == b'"' || el[j] == b'\'')) {
            continue;
        }
        // (the blanks may be left to the number, if there is nothing else)
        let k = skip_space(el, j + 1);
        if let Some(n) = number(k).or_else(|| number(j + 1)) {
            return Some(exact::to_f(n));
        }
    }
    // /stroke-width\s*:\s*([-+.\d eE]+)/
    for i in 0..el.len() {
        if !el[i..].starts_with(name) {
            continue;
        }
        let j = skip_space(el, i + name.len());
        if !(j < el.len() && el[j] == b':') {
            continue;
        }
        let k = skip_space(el, j + 1);
        if let Some(n) = number(k).or_else(|| number(j + 1)) {
            return Some(exact::to_f(n));
        }
    }
    Some(1.0)
}

// The program: one stroke, i.e. [seg, ...] with seg = [p0, p1, p2, p3],
// in y-up coordinates.
pub fn stroke(text: &[u8]) -> Result<Vec<Seg>, Error> {
    let subs = parse(text)?;
    if subs.len() > 1 {
        return Err(Error(format!(
            "a Sving program is ONE stroke, but the path lifts the pen {} time(s)",
            subs.len() - 1
        )));
    }
    Ok(subs[0].iter().map(|s| s.map(|p| [p[0], -p[1]])).collect())
}

#[derive(Clone, Copy)]
enum Tok {
    Cmd(u8),
    Num(f64, usize, usize), // (and where it stands in the text)
}

// -> [subpath, ...] where subpath = [seg, ...] and seg = [p0, p1, p2, p3]
// (raw SVG coordinates, y down)
pub fn parse(text: &[u8]) -> Result<Vec<Vec<Seg>>, Error> {
    let text: Vec<u8> = if svg_file(text) {
        svg_d(text)?
    } else {
        // text.gsub(/#[^\n]*/, ' ')
        let mut out = Vec::with_capacity(text.len());
        let mut i = 0;
        while i < text.len() {
            if text[i] == b'#' {
                while i < text.len() && text[i] != b'\n' {
                    i += 1;
                }
                out.push(b' ');
            } else {
                out.push(text[i]);
                i += 1;
            }
        }
        out
    };
    // what is left when the commands, the numbers and the blanks are taken out
    let blank: Vec<u8> = text.iter().map(|&b| if is_cmd(b) { b' ' } else { b }).collect();
    let mut leftover = Vec::new();
    let mut i = 0;
    while i < blank.len() {
        if let Some(e) = num_at(&blank, i) {
            i = e;
        } else {
            if !(is_space(blank[i]) || blank[i] == b',') {
                leftover.push(blank[i]);
            }
            i += 1;
        }
    }
    if !leftover.is_empty() {
        let s = String::from_utf8_lossy(&leftover).to_string();
        let head: String = s.chars().take(40).collect();
        return Err(Error(format!("unexpected characters in path: {}", exact::inspect(&head))));
    }
    let mut toks = Vec::new();
    let mut i = 0;
    while i < text.len() {
        if is_cmd(text[i]) {
            toks.push(Tok::Cmd(text[i]));
            i += 1;
        } else if let Some(e) = num_at(&text, i) {
            toks.push(Tok::Num(exact::to_f(&text[i..e]), i, e));
            i = e;
        } else {
            i += 1;
        }
    }

    let mut subs: Vec<Vec<Seg>> = Vec::new();
    let mut cur: Option<Vec<Seg>> = None; // current subpath (array of segs)
    let mut pt: Pt = [0.0, 0.0];
    let mut start: Pt = [0.0, 0.0];
    let mut last_cmd: Option<u8> = None;
    let mut last_ctrl: Option<Pt> = None; // 2nd control point of the previous C/S (for S), or Q ctrl (for T)

    let mut i = 0;
    while i < toks.len() {
        let cmd = match toks[i] {
            Tok::Cmd(c) => c,
            Tok::Num(_, a, b) => {
                return Err(Error(format!(
                    "number where a command was expected: {}",
                    String::from_utf8_lossy(&text[a..b])
                )));
            }
        };
        i += 1;
        let mut args = Vec::new();
        while i < toks.len() {
            match toks[i] {
                Tok::Num(v, _, _) => args.push(v),
                Tok::Cmd(_) => break,
            }
            i += 1;
        }
        let rel = cmd.is_ascii_lowercase();
        let up = cmd.to_ascii_uppercase();

        let need = match up {
            b'M' | b'L' | b'T' => 2,
            b'H' | b'V' => 1,
            b'C' => 6,
            b'S' | b'Q' => 4,
            _ => 0,
        };
        if up == b'Z' {
            if !args.is_empty() {
                return Err(Error("Z takes no arguments".to_string()));
            }
        } else if args.is_empty() || args.len() % need != 0 {
            return Err(Error(format!("{}: needs a multiple of {} numbers, got {}", cmd as char, need, args.len())));
        }

        if up == b'Z' {
            if let Some(c) = cur.as_mut() {
                if !c.is_empty() {
                    if dist(pt, start) > 1e-12 {
                        c.push(line_seg(pt, start));
                    }
                    pt = start;
                }
            }
            if let Some(c) = cur.take() {
                if !c.is_empty() {
                    subs.push(c);
                }
            }
            last_cmd = Some(b'Z');
            last_ctrl = None;
            continue;
        }

        for (ci, a) in args.chunks(need).enumerate() {
            match up {
                b'M' => {
                    let q = if rel { [pt[0] + a[0], pt[1] + a[1]] } else { [a[0], a[1]] };
                    if ci == 0 {
                        if let Some(c) = cur.take() {
                            if !c.is_empty() {
                                subs.push(c);
                            }
                        }
                        cur = Some(Vec::new());
                        pt = q;
                        start = q;
                    } else {
                        // implicit lineto
                        cur.as_mut().unwrap().push(line_seg(pt, q));
                        pt = q;
                    }
                    last_ctrl = None;
                }
                b'L' | b'H' | b'V' => {
                    let q = match up {
                        b'L' => {
                            if rel {
                                [pt[0] + a[0], pt[1] + a[1]]
                            } else {
                                [a[0], a[1]]
                            }
                        }
                        b'H' => {
                            if rel {
                                [pt[0] + a[0], pt[1]]
                            } else {
                                [a[0], pt[1]]
                            }
                        }
                        _ => {
                            if rel {
                                [pt[0], pt[1] + a[0]]
                            } else {
                                [pt[0], a[0]]
                            }
                        }
                    };
                    cur.get_or_insert_with(Vec::new).push(line_seg(pt, q));
                    pt = q;
                    last_ctrl = None;
                }
                b'C' => {
                    let c1 = if rel { [pt[0] + a[0], pt[1] + a[1]] } else { [a[0], a[1]] };
                    let c2 = if rel { [pt[0] + a[2], pt[1] + a[3]] } else { [a[2], a[3]] };
                    let q = if rel { [pt[0] + a[4], pt[1] + a[5]] } else { [a[4], a[5]] };
                    cur.get_or_insert_with(Vec::new).push([pt, c1, c2, q]);
                    pt = q;
                    last_ctrl = Some(c2);
                }
                b'S' => {
                    let c1 = match (last_cmd, last_ctrl) {
                        (Some(b'C' | b'S'), Some(lc)) => [2.0 * pt[0] - lc[0], 2.0 * pt[1] - lc[1]],
                        _ => pt,
                    };
                    let c2 = if rel { [pt[0] + a[0], pt[1] + a[1]] } else { [a[0], a[1]] };
                    let q = if rel { [pt[0] + a[2], pt[1] + a[3]] } else { [a[2], a[3]] };
                    cur.get_or_insert_with(Vec::new).push([pt, c1, c2, q]);
                    pt = q;
                    last_ctrl = Some(c2);
                    last_cmd = Some(b'C');
                }
                _ => {
                    // Q, T
                    let k;
                    let q;
                    if up == b'Q' {
                        k = if rel { [pt[0] + a[0], pt[1] + a[1]] } else { [a[0], a[1]] };
                        q = if rel { [pt[0] + a[2], pt[1] + a[3]] } else { [a[2], a[3]] };
                    } else {
                        k = match (last_cmd, last_ctrl) {
                            (Some(b'Q' | b'T'), Some(lc)) => [2.0 * pt[0] - lc[0], 2.0 * pt[1] - lc[1]],
                            _ => pt,
                        };
                        q = if rel { [pt[0] + a[0], pt[1] + a[1]] } else { [a[0], a[1]] };
                    }
                    let c1 = [pt[0] + 2.0 / 3.0 * (k[0] - pt[0]), pt[1] + 2.0 / 3.0 * (k[1] - pt[1])];
                    let c2 = [q[0] + 2.0 / 3.0 * (k[0] - q[0]), q[1] + 2.0 / 3.0 * (k[1] - q[1])];
                    cur.get_or_insert_with(Vec::new).push([pt, c1, c2, q]);
                    pt = q;
                    last_ctrl = Some(k);
                    last_cmd = Some(b'Q');
                }
            }
        }
        if up != b'S' && up != b'T' {
            last_cmd = Some(up);
        }
    }
    if let Some(c) = cur.take() {
        if !c.is_empty() {
            subs.push(c);
        }
    }
    if subs.is_empty() {
        return Err(Error("the source contains no curve".to_string()));
    }
    Ok(subs)
}

pub fn line_seg(a: Pt, b: Pt) -> Seg {
    [
        a,
        [a[0] + (b[0] - a[0]) / 3.0, a[1] + (b[1] - a[1]) / 3.0],
        [a[0] + 2.0 * (b[0] - a[0]) / 3.0, a[1] + 2.0 * (b[1] - a[1]) / 3.0],
        b,
    ]
}

pub fn dist(a: Pt, b: Pt) -> f64 {
    (b[0] - a[0]).hypot(b[1] - a[1])
}

// Format a stroke (y-up) back out as SVG path data (y-down), one command
// per element.  Straight segments are written as L.
pub fn emit(segs: &[Seg], prec: usize) -> Vec<String> {
    let pt = |p: Pt| format!("{} {}", f(p[0], prec), f(-p[1], prec));
    let mut out = vec![format!("M {}", pt(segs[0][0]))];
    for s in segs {
        out.push(if straight(s) {
            format!("L {}", pt(s[3]))
        } else {
            format!("C {} {} {}", pt(s[1]), pt(s[2]), pt(s[3]))
        });
    }
    out
}

pub fn straight(s: &Seg) -> bool {
    let d = [s[3][0] - s[0][0], s[3][1] - s[0][1]];
    let l = d[0].hypot(d[1]);
    if l < 1e-9 {
        return false;
    }
    [s[1], s[2]].iter().all(|c| ((c[0] - s[0][0]) * d[1] - (c[1] - s[0][1]) * d[0]).abs() / l < 1e-6)
}

pub fn f(v: f64, prec: usize) -> String {
    let mut s = exact::fmt_f(v, prec);
    if s.contains('.') {
        // s.sub(/\.?0+\z/, '')
        let t = s.trim_end_matches('0');
        if t.len() < s.len() {
            s = t.strip_suffix('.').unwrap_or(t).to_string();
        }
    }
    if s == "-0" {
        s = "0".to_string();
    }
    s
}
