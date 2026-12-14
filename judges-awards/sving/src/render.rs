use std::f64::consts::PI;

use crate::ops::Op;
use crate::path::{self, Seg};
use crate::exact;
use crate::read::Reading;

// ---- ASCII art -------------------------------------------------------
// The line is drawn with - / | \ according to the way it runs, and every
// crossing that is a jump is marked with X.
pub fn ascii(reading: &Reading, width: i64, marks: bool) -> String {
    let px = &reading.px;
    let py = &reading.py;
    if px.is_empty() {
        return "(empty)".to_string();
    }
    let x0 = exact::min(px.iter().copied()).unwrap();
    let x1 = exact::max(px.iter().copied()).unwrap();
    let y0 = exact::min(py.iter().copied()).unwrap();
    let y1 = exact::max(py.iter().copied()).unwrap();
    let w = exact::max2(x1 - x0, 1e-9);
    let h = exact::max2(y1 - y0, 1e-9);
    let cols = width;
    let sx = (cols - 1) as f64 / w;
    // character cells are about twice as tall as wide
    let rows = std::cmp::min(std::cmp::max((h * sx / 2.0).round() as i64 + 1, 1), 400);
    let sy = (rows - 1) as f64 / h;
    let mut grid: Vec<Vec<char>> = (0..rows).map(|_| vec![' '; std::cmp::max(cols, 0) as usize]).collect();
    let mut put = |p: [f64; 2], ch: char| {
        let cx = ((p[0] - x0) * sx).round() as i64;
        let cy = rows - 1 - ((p[1] - y0) * sy).round() as i64;
        if !(cx >= 0 && cx <= cols - 1 && cy >= 0 && cy <= rows - 1) {
            return;
        }
        grid[cy as usize][cx as usize] = ch;
    };
    for i in 0..px.len() - 1 {
        let dx = px[i + 1] - px[i];
        let dy = py[i + 1] - py[i];
        let ch = slope_char(dx * sx, dy * sy);
        let n = std::cmp::max(((dx * sx).hypot(dy * sy) * 3.0).ceil() as i64, 1);
        for k in 0..=n {
            let t = k as f64 / n as f64;
            put([px[i] + dx * t, py[i] + dy * t], ch);
        }
    }
    if marks {
        for e in &reading.events {
            if e.aim.is_some() {
                put([e.x, e.y], 'X');
            }
        }
    }
    // (rstrip takes off blanks and NULs; there are only blanks here)
    grid.iter().map(|r| r.iter().collect::<String>().trim_end_matches(' ').to_string()).collect::<Vec<_>>().join("\n")
}

pub fn slope_char(dx: f64, dy: f64) -> char {
    let mut a = dy.atan2(dx) * 180.0 / PI;
    while a < 0.0 {
        a += 180.0;
    }
    while a >= 180.0 {
        a -= 180.0;
    }
    if a < 22.5 || a >= 157.5 {
        return '-';
    }
    if a < 67.5 {
        return '/';
    }
    if a < 112.5 {
        return '|';
    }
    '\\'
}

// ---- SVG -------------------------------------------------------------
// The one <path> is the program.  The background <rect> is decoration and
// is ignored when the file is read back.
pub fn svg(segs: &[Seg], unit: f64, comments: &[String], stroke: Option<f64>) -> String {
    let stroke = stroke.unwrap_or(unit / 4.0);
    let pts: Vec<[f64; 2]> = segs.iter().flat_map(|s| s.iter().copied()).collect();
    let x0 = exact::min(pts.iter().map(|p| p[0])).unwrap();
    let x1 = exact::max(pts.iter().map(|p| p[0])).unwrap();
    let y0 = -exact::max(pts.iter().map(|p| p[1])).unwrap();
    let y1 = -exact::min(pts.iter().map(|p| p[1])).unwrap();
    let pad = 3.0 * unit;
    let vb = [x0 - pad, y0 - pad, (x1 - x0) + 2.0 * pad, (y1 - y0) + 2.0 * pad];
    let mut out = Vec::new();
    out.push(format!(
        "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"{}\" height=\"{}\" viewBox=\"{}\">",
        exact::fmt_f(vb[2], 0),
        exact::fmt_f(vb[3], 0),
        vb.iter().map(|&v| path::f(v, 2)).collect::<Vec<_>>().join(" ")
    ));
    for c in comments {
        out.push(format!("<!-- {} -->", c.replace("--", "- -")));
    }
    out.push(format!(
        "<rect x=\"{}\" y=\"{}\" width=\"100%\" height=\"100%\" fill=\"#fbf8f2\"/>",
        path::f(vb[0], 2),
        path::f(vb[1], 2)
    ));
    out.push(format!(
        "<path fill=\"none\" stroke=\"#1b1b1b\" stroke-width=\"{}\" stroke-linecap=\"round\" stroke-linejoin=\"round\" d=\"",
        path::f(stroke, 2)
    ));
    out.extend(path::emit(segs, 2));
    out.push("\"/>".to_string());
    out.push("</svg>".to_string());
    out.join("\n")
}

// ---- the instructions, and nothing else ----------------------------------
pub fn list(reading: &Reading) -> String {
    reading
        .events
        .iter()
        .enumerate()
        .map(|(i, e)| {
            let mut parts = vec![format!("{:4}", i), e.op.name().to_string()];
            if let Some(a) = e.arg {
                parts.push(a.to_string());
            }
            if let Some(t) = reading.partners[i] {
                parts.push(if t >= reading.events.len() { "-> end".to_string() } else { format!("-> {}", t) });
            }
            parts.join(" ")
        })
        .collect::<Vec<_>>()
        .join("\n")
}

// ---- what was read, and where -----------------------------------------
// (places are given the way the picture counts them: y downwards)
pub fn dump(reading: &Reading) -> String {
    let u = reading.unit;
    let mut out = Vec::new();
    out.push(format!(
        "unit  U = {}   line width {} ({}U)   {} instructions",
        exact::fmt_f(u, 4),
        exact::fmt_f(reading.width, 2),
        exact::fmt_f(reading.width / u, 2),
        reading.events.len()
    ));
    out.push(String::new());
    for (i, e) in reading.events.iter().enumerate() {
        let name = if e.op == Op::Push { format!("push {}", e.arg.unwrap_or(0)) } else { e.op.name().to_string() };
        let mut to = String::new();
        if e.aim.is_some() {
            let t = reading.partners[i].unwrap();
            to = if t >= reading.events.len() { "  -> the end".to_string() } else { format!("  -> {}", t) };
        }
        // (format pads to a width counted in characters)
        out.push(format!(
            "{:5}  {:<8} {:<10} at ({}, {}){}",
            i,
            name,
            e.glyph,
            exact::fmt_f(e.x, 1),
            exact::fmt_f(-e.y, 1),
            to
        ));
    }
    out.join("\n")
}
