// sasm2svg -- the Sving pen: assembles a .sasm listing and DRAWS it as one
// pen stroke, written out as an SVG file with a single <path>.
//
//   sasm2svg [options] prog.sasm > prog.svg
//
// Options
//   --unit N            U in SVG user units (default 12)
//   --row-width N       row width in units of U (default 60)
//   --max-band N        the most tops in one push (default 6)
//   --no-verify         do not read the drawing back
//   --list              print the assembled instruction list on stderr
//   --title "..."       first comment line of the output
//
#![allow(
    clippy::needless_range_loop,
    clippy::manual_range_contains,
    clippy::nonminimal_bool,
    clippy::manual_clamp,
    clippy::type_complexity
)]

use std::collections::HashMap;
use std::process::exit;

use num_bigint::BigInt;
use num_integer::Integer;
use num_traits::{Signed, ToPrimitive, Zero};

use sving::draw::{self, Ins, Role};
use sving::ops::{Error, Op};
use sving::{exact, render};

const DPLIM: usize = 512;
// memory cells the built-in macros use as scratch (programs keep off them)
const T1: i64 = 1;
const T2: i64 = 2;

type Expr = Vec<(Op, Option<i64>)>;

fn is_space(c: char) -> bool {
    matches!(c, ' ' | '\t' | '\n' | '\x0b' | '\x0c' | '\r')
}

fn is_word(c: char) -> bool {
    c.is_ascii_alphanumeric() || c == '_'
}

/// Without the blanks at either end
fn strip(s: &str) -> &str {
    s.trim_matches(|c| is_space(c) || c == '\0')
}

/// /\AKEYWORD\s+(.+)\z/: what follows the keyword and the blanks after it
fn after<'a>(line: &'a str, keyword: &str) -> Option<&'a str> {
    let rest = line.strip_prefix(keyword)?;
    let arg = rest.trim_start_matches(is_space);
    if arg.len() == rest.len() || arg.is_empty() {
        return None;
    }
    Some(arg)
}

/// /\AKEYWORD\s+(\S+)\z/: the one word that follows the keyword
fn word_after<'a>(line: &'a str, keyword: &str) -> Option<&'a str> {
    after(line, keyword).filter(|a| !a.contains(is_space))
}

struct Assembler {
    prog: Vec<Ins>,
    labels: HashMap<String, usize>,
    fixups: Vec<(usize, String, String)>,
    consts: HashMap<String, BigInt>,
    macros: HashMap<String, (Vec<String>, Vec<(String, String)>)>,
    header: Vec<String>,
    unit: Option<f64>,
    row_width: Option<f64>,
    uniq: usize,
    maxb: i64, // the most tops a single push may have
    table: HashMap<i64, Vec<Option<Expr>>>,
}

// Several statements may share a line; operands are taken by arity so that
// "dup out" and "lit 10 out" both read naturally.
const WITH_ARG: [&str; 9] = ["push", "lit", "jmp", "jz", "jnz", "call", "label", "emit", "say"];

impl Assembler {
    fn new(maxb: i64) -> Assembler {
        Assembler {
            prog: vec![],
            labels: HashMap::new(),
            fixups: vec![],
            consts: HashMap::new(),
            macros: HashMap::new(),
            header: vec![],
            unit: None,
            row_width: None,
            uniq: 0,
            maxb,
            table: HashMap::new(),
        }
    }

    fn assemble(&mut self, text: &str, file: &str) -> Result<(), Error> {
        let stmts = self.collect(text, file)?;
        for (line, place) in &stmts {
            self.exec_stmt(line, place)?;
        }
        if self.fixups.iter().any(|f| f.1 == "__end") {
            self.deflabel("__end", file)?;
        }
        for (idx, name, place) in &self.fixups {
            match self.labels.get(name) {
                Some(&t) => self.prog[*idx].target = Some(t),
                None => return Err(Error(format!("{}: undefined label {}", place, name))),
            }
        }
        Ok(())
    }

    // --- pass 1: strip comments, gather macros, expand them -----------------
    fn collect(&mut self, text: &str, file: &str) -> Result<Vec<(String, String)>, Error> {
        let mut out = Vec::new();
        let lines: Vec<(&str, String)> =
            text.split_inclusive('\n').enumerate().map(|(i, l)| (l, format!("{}:{}", file, i + 1))).collect();
        let mut i = 0;
        while i < lines.len() {
            let (raw, place) = &lines[i];
            let line = clean(raw);
            i += 1;
            if line.is_empty() {
                continue;
            }
            // /\Amacro\s+(\S+)(.*)\z/
            if let Some(rest) = after(&line, "macro") {
                let at = rest.find(is_space).unwrap_or(rest.len());
                let name = rest[..at].to_string();
                let params: Vec<String> =
                    rest[at..].split(is_space).filter(|p| !p.is_empty()).map(String::from).collect();
                let mut body = Vec::new();
                let mut depth = 1;
                while i < lines.len() {
                    let (r2, w2) = &lines[i];
                    let l2 = clean(r2);
                    i += 1;
                    if l2.strip_prefix("macro").map(|r| r.starts_with(is_space)).unwrap_or(false) {
                        depth += 1;
                    } else if l2 == "end" {
                        depth -= 1;
                        if depth == 0 {
                            break;
                        }
                    }
                    if !l2.is_empty() {
                        body.push((l2, w2.clone()));
                    }
                }
                self.macros.insert(name, (params, body));
                continue;
            }
            for st in self.split_stmts(&line) {
                out.extend(self.expand((st, place.clone()), 0)?);
            }
        }
        Ok(out)
    }

    fn split_stmts(&self, line: &str) -> Vec<String> {
        let toks = tokens(line, true);
        let mut out = Vec::new();
        let mut i = 0;
        while i < toks.len() {
            let t = &toks[i];
            if t.starts_with('.') {
                out.push(toks[i..].join(" "));
                break;
            } else if let Some(m) = self.macros.get(t.as_str()) {
                let n = m.0.len();
                out.push(toks[i..std::cmp::min(i + n + 1, toks.len())].join(" "));
                i += n + 1;
            } else if WITH_ARG.contains(&t.as_str()) {
                out.push(toks[i..std::cmp::min(i + 2, toks.len())].join(" "));
                i += 2;
            } else {
                out.push(t.clone());
                i += 1;
            }
        }
        out
    }

    fn expand(&mut self, stmt: (String, String), depth: usize) -> Result<Vec<(String, String)>, Error> {
        if depth > 24 {
            return Err(Error("macro recursion too deep".to_string()));
        }
        let (line, place) = &stmt;
        // line.split(/\s+/, 2)
        let (head, rest) = match line.find(is_space) {
            Some(at) => (&line[..at], line[at..].trim_start_matches(is_space)),
            None => (&line[..], ""),
        };
        let (params, body) = match self.macros.get(head) {
            Some(m) => m.clone(),
            None => return Ok(vec![stmt]),
        };
        let args = tokens(rest, false);
        if args.len() != params.len() {
            return Err(Error(format!("{}: macro {} wants {} arg(s), got {}", place, head, params.len(), args.len())));
        }
        self.uniq += 1;
        let tag = format!("__{}", self.uniq);
        let mut out = Vec::new();
        for (bl, bw) in &body {
            let mut s = bl.clone();
            for (k, p) in params.iter().enumerate() {
                s = put_in(&s, p, &args[k]);
            }
            s = tag_locals(&s, &tag);
            for st in self.split_stmts(&s) {
                out.extend(self.expand((st, format!("{} (via {})", bw, place)), depth + 1)?);
            }
        }
        Ok(out)
    }

    // --- pass 2: emit -------------------------------------------------------
    fn exec_stmt(&mut self, line: &str, place: &str) -> Result<(), Error> {
        if line.starts_with(".title") && line[6..].starts_with(is_space) {
            // /\A\.title\s+(.*)\z/
            self.header.push(line[6..].trim_start_matches(is_space).to_string());
        } else if let Some(a) = word_after(line, ".max-band") {
            self.maxb = exact::to_i(a.as_bytes());
        } else if let Some(a) = word_after(line, ".unit") {
            self.unit = Some(exact::to_f(a.as_bytes()));
        } else if let Some(a) = word_after(line, ".row-width") {
            self.row_width = Some(exact::to_f(a.as_bytes()));
        } else if let Some((name, expr)) = after(line, ".equ").and_then(|a| {
            // /\A\.equ\s+(\S+)\s+(.+)\z/
            let at = a.find(is_space)?;
            Some((&a[..at], a[at..].trim_start_matches(is_space)))
        }) {
            let v = self.value(expr, place)?;
            self.consts.insert(name.to_string(), v);
        } else if line.len() > 1 && line.ends_with(':') && !line.contains(is_space) {
            // /\A(\S+):\z/
            self.deflabel(&line[..line.len() - 1], place)?;
        } else if let Some(a) = word_after(line, "label") {
            self.deflabel(a, place)?;
        } else if let Some(a) = after(line, "emit").or_else(|| after(line, "say")).filter(|a| {
            // /\Aemit\s+(".*")\z/
            a.len() >= 2 && a.starts_with('"') && a.ends_with('"')
        }) {
            for b in unesc(a) {
                self.lit(&BigInt::from(b), place)?;
                self.emit(Op::Out, None);
            }
        } else if let Some(a) = word_after(line, "jz") {
            self.jump(Op::Jz, a, place);
        } else if let Some(a) = word_after(line, "call") {
            self.jump(Op::Call, a, place);
        // ---- built-in macros for what the signs do not say directly ----
        } else if let Some(a) = word_after(line, "jmp") {
            // jump always: 1 - 1 = 0
            self.emit(Op::Push, Some(1));
            self.emit(Op::Push, Some(1));
            self.emit(Op::Sub, None);
            self.jump(Op::Jz, a, place);
        } else if let Some(a) = word_after(line, "jnz") {
            // jump unless 0
            self.uniq += 1;
            let skip = format!("__skip{}", self.uniq);
            self.jump(Op::Jz, &skip, place);
            self.exec_stmt(&format!("jmp {}", a), place)?;
            self.deflabel(&skip, place)?;
        } else if line == "halt" || line == "ret" {
            self.exec_stmt("jmp __end", place)?; // the end of the line returns or stops
        } else if line == "drop" {
            self.emit(Op::Pop, None);
        } else if line == "mod" {
            // a - (a / b) * b
            for w in ["over", "over", "div", "mul", "sub"] {
                self.exec_stmt(w, place)?;
            }
        } else if line == "dup" {
            // via a scratch cell
            self.store_to(T1, place)?;
            self.load_from(T1, place)?;
            self.load_from(T1, place)?;
        } else if line == "swap" {
            self.store_to(T1, place)?;
            self.store_to(T2, place)?;
            self.load_from(T1, place)?;
            self.load_from(T2, place)?;
        } else if line == "over" {
            self.store_to(T1, place)?;
            self.store_to(T2, place)?;
            self.load_from(T2, place)?;
            self.load_from(T1, place)?;
            self.load_from(T2, place)?;
        } else if let Some(a) = after(line, "push") {
            let n = self.value(a, place)?;
            if !(n >= BigInt::from(1) && n <= BigInt::from(self.maxb)) {
                return Err(Error(format!("{}: push {}: must be 1..{}", place, n, self.maxb)));
            }
            self.emit(Op::Push, n.to_i64());
        } else if let Some(a) = after(line, "lit") {
            let n = self.value(a, place)?;
            self.lit(&n, place)?;
        } else if !line.is_empty() && !line.contains(is_space) {
            // /\A(\S+)\z/
            let op = match Op::from_name(line) {
                Some(op) => op,
                None => return Err(Error(format!("{}: unknown instruction {}", place, line))),
            };
            if op.is_jump() {
                return Err(Error(format!("{}: {} needs a label", place, line)));
            }
            self.emit(op, None);
        } else {
            return Err(Error(format!("{}: cannot parse {}", place, exact::inspect(line))));
        }
        Ok(())
    }

    // A label costs nothing: the block it starts gets its own rule, and that
    // rule is what the jumps cross.
    fn jump(&mut self, op: Op, label: &str, place: &str) {
        self.fixups.push((self.prog.len(), label.to_string(), place.to_string()));
        self.emit(op, None);
    }

    fn store_to(&mut self, addr: i64, place: &str) -> Result<(), Error> {
        self.lit(&BigInt::from(addr), place)?;
        self.emit(Op::Store, None);
        Ok(())
    }

    fn load_from(&mut self, addr: i64, place: &str) -> Result<(), Error> {
        self.lit(&BigInt::from(addr), place)?;
        self.emit(Op::Load, None);
        Ok(())
    }

    fn deflabel(&mut self, name: &str, place: &str) -> Result<(), Error> {
        if self.labels.contains_key(name) {
            return Err(Error(format!("{}: duplicate label {}", place, name)));
        }
        self.labels.insert(name.to_string(), self.prog.len());
        Ok(())
    }

    fn emit(&mut self, op: Op, arg: Option<i64>) {
        self.prog.push(Ins { op, arg, target: None });
    }

    fn value(&self, s: &str, place: &str) -> Result<BigInt, Error> {
        let s = strip(s);
        let cs: Vec<char> = s.chars().collect();
        // /\A'(.)'\z/
        if cs.len() == 3 && cs[0] == '\'' && cs[2] == '\'' && cs[1] != '\n' {
            return Ok(BigInt::from(cs[1] as u32));
        }
        // /\A'\\.'\z/, /\A'\\x..'\z/
        let n = cs.len();
        if (n == 4 || (n == 6 && cs[2] == 'x'))
            && cs[0] == '\''
            && cs[1] == '\\'
            && cs[n - 1] == '\''
            && !cs[2..n - 1].contains(&'\n')
        {
            let inner: String = cs[1..n - 1].iter().collect();
            let bytes = unesc(&format!("\"{}\"", inner));
            // (the first character of what that comes to)
            let first = match std::str::from_utf8(&bytes) {
                Ok(t) => t.chars().next().map(|c| c as u32).unwrap_or(0),
                Err(_) => bytes[0] as u32,
            };
            return Ok(BigInt::from(first));
        }
        // the names of constants give way to their values
        let mut t = String::new();
        let mut i = 0;
        while i < cs.len() {
            if cs[i].is_ascii_alphabetic() || cs[i] == '_' {
                let mut j = i;
                while j < cs.len() && is_word(cs[j]) {
                    j += 1;
                }
                let k: String = cs[i..j].iter().collect();
                match self.consts.get(&k) {
                    Some(v) => t.push_str(&v.to_string()),
                    None => return Err(Error(format!("{}: unknown constant {}", place, k))),
                }
                i = j;
            } else {
                t.push(cs[i]);
                i += 1;
            }
        }
        let bad = || Error(format!("{}: bad number {}", place, exact::inspect(s)));
        if t.is_empty() || !t.chars().all(|c| "-+*/()".contains(c) || c.is_ascii_digit() || is_space(c)) {
            return Err(bad());
        }
        Arith::new(&t).result().ok_or_else(bad)
    }

    // --- literal synthesis --------------------------------------------------
    fn table(&mut self) -> &Vec<Option<Expr>> {
        let maxb = self.maxb;
        self.table.entry(maxb).or_insert_with(|| {
            let mut cost: Vec<Option<i64>> = vec![None; DPLIM + 1];
            let mut expr: Vec<Option<Expr>> = vec![None; DPLIM + 1];
            for k in 1..=maxb {
                if k as usize <= DPLIM {
                    cost[k as usize] = Some(1);
                    expr[k as usize] = Some(vec![(Op::Push, Some(k))]);
                }
            }
            loop {
                let mut improved = false;
                let keys: Vec<usize> = (0..=DPLIM).filter(|&k| cost[k].is_some()).collect();
                for &a in &keys {
                    let ca = cost[a].unwrap();
                    for &b in &keys {
                        let cb = cost[b].unwrap();
                        let c = ca + cb + 1;
                        let (a_, b_) = (a as i64, b as i64);
                        for (v, op) in [(a_ + b_, Op::Add), (a_ * b_, Op::Mul), (a_ - b_, Op::Sub)] {
                            if v < 0 || v > DPLIM as i64 || (v == 0 && op != Op::Sub) {
                                continue;
                            }
                            let v = v as usize;
                            if matches!(cost[v], Some(cv) if cv <= c) {
                                continue;
                            }
                            cost[v] = Some(c);
                            let mut e = expr[a].clone().unwrap();
                            e.extend(expr[b].clone().unwrap());
                            e.push((op, None));
                            expr[v] = Some(e);
                            improved = true;
                        }
                    }
                }
                if !improved {
                    break;
                }
            }
            expr
        })
    }

    fn lit(&mut self, n: &BigInt, place: &str) -> Result<(), Error> {
        if n.is_negative() {
            return Err(Error(format!("{}: lit {}: negatives are not supported", place, n)));
        }
        let known = n.to_usize().filter(|&k| k <= DPLIM).and_then(|k| self.table()[k].clone());
        if let Some(expr) = known {
            for (op, arg) in expr {
                self.emit(op, arg);
            }
        } else {
            if n.is_zero() {
                return Err(Error(format!("{}: lit {}: there is nothing to make it of", place, n)));
            }
            let (hi, lo) = n.div_mod_floor(&BigInt::from(256));
            self.lit(&hi, place)?;
            self.lit(&BigInt::from(256), place)?;
            self.emit(Op::Mul, None);
            if lo.is_positive() {
                self.lit(&lo, place)?;
                self.emit(Op::Add, None);
            }
        }
        Ok(())
    }
}

/// line.scan(/"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\S+/), or without the
/// escapes: /"[^"]*"|'[^']*'|\S+/
fn tokens(line: &str, escapes: bool) -> Vec<String> {
    let cs: Vec<char> = line.chars().collect();
    let mut out = Vec::new();
    let mut i = 0;
    while i < cs.len() {
        if is_space(cs[i]) {
            i += 1;
            continue;
        }
        let mut end = None;
        if cs[i] == '"' || cs[i] == '\'' {
            let mut j = i + 1;
            while j < cs.len() {
                if cs[j] == cs[i] {
                    end = Some(j + 1);
                    break;
                }
                if escapes && cs[j] == '\\' {
                    if j + 1 < cs.len() && cs[j + 1] != '\n' {
                        j += 2;
                        continue;
                    }
                    break;
                }
                j += 1;
            }
        }
        let end = end.unwrap_or_else(|| {
            let mut j = i;
            while j < cs.len() && !is_space(cs[j]) {
                j += 1;
            }
            j
        });
        out.push(cs[i..end].iter().collect());
        i = end;
    }
    out
}

// Strip ; and # comments, but not inside a quoted literal.
fn clean(l: &str) -> String {
    let mut out = String::new();
    let mut q: Option<char> = None;
    let mut esc = false;
    for ch in l.chars() {
        if let Some(qc) = q {
            out.push(ch);
            if esc {
                esc = false;
            } else if ch == '\\' {
                esc = true;
            } else if ch == qc {
                q = None;
            }
        } else if ch == '"' || ch == '\'' {
            q = Some(ch);
            out.push(ch);
        } else if ch == ';' || ch == '#' {
            break;
        } else {
            out.push(ch);
        }
    }
    strip(&out).to_string()
}

/// s.gsub(/\$PARAM\b/, arg)
fn put_in(s: &str, param: &str, arg: &str) -> String {
    let pat = format!("${}", param);
    let mut out = String::new();
    let mut i = 0;
    while i < s.len() {
        if s[i..].starts_with(&pat) {
            let before = s[..i + pat.len()].chars().last().map(is_word).unwrap_or(false);
            let behind = s[i + pat.len()..].chars().next().map(is_word).unwrap_or(false);
            if before != behind {
                // (what a backslash means in the text that is put in)
                let ac: Vec<char> = arg.chars().collect();
                let mut k = 0;
                while k < ac.len() {
                    if ac[k] == '\\' && k + 1 < ac.len() {
                        match ac[k + 1] {
                            '0' | '&' => out.push_str(&pat),
                            '1'..='9' => {}
                            '`' => out.push_str(&s[..i]),
                            '\'' => out.push_str(&s[i + pat.len()..]),
                            '\\' => out.push('\\'),
                            c => {
                                out.push('\\');
                                out.push(c);
                            }
                        }
                        k += 2;
                    } else {
                        out.push(ac[k]);
                        k += 1;
                    }
                }
                i += pat.len();
                continue;
            }
        }
        let c = s[i..].chars().next().unwrap();
        out.push(c);
        i += c.len_utf8();
    }
    out
}

/// s.gsub(/\.([A-Za-z0-9_]+)/) { ".#{$1}#{tag}" }
fn tag_locals(s: &str, tag: &str) -> String {
    let cs: Vec<char> = s.chars().collect();
    let mut out = String::new();
    let mut i = 0;
    while i < cs.len() {
        if cs[i] == '.' && i + 1 < cs.len() && is_word(cs[i + 1]) {
            let mut j = i + 1;
            while j < cs.len() && is_word(cs[j]) {
                j += 1;
            }
            out.extend(cs[i..j].iter());
            out.push_str(tag);
            i = j;
        } else {
            out.push(cs[i]);
            i += 1;
        }
    }
    out
}

/// the bytes a quoted text stands for
fn unesc(s: &str) -> Vec<u8> {
    let cs: Vec<char> = s.chars().collect();
    let cs = if cs.len() >= 2 { &cs[1..cs.len() - 1] } else { &cs[0..0] };
    let mut out: Vec<u8> = Vec::new();
    let mut buf = [0u8; 4];
    let mut i = 0;
    while i < cs.len() {
        if cs[i] == '\\' && i + 1 < cs.len() {
            let one = match cs[i + 1] {
                'n' => Some(b'\n'),
                't' => Some(b'\t'),
                'r' => Some(b'\r'),
                '0' => Some(0),
                '\\' => Some(b'\\'),
                '"' => Some(b'"'),
                _ => None,
            };
            if let Some(b) = one {
                out.push(b);
                i += 2;
                continue;
            }
            if cs[i + 1] == 'x' && i + 3 < cs.len() && cs[i + 2].is_ascii_hexdigit() && cs[i + 3].is_ascii_hexdigit() {
                out.push((cs[i + 2].to_digit(16).unwrap() * 16 + cs[i + 3].to_digit(16).unwrap()) as u8);
                i += 4;
                continue;
            }
        }
        out.extend_from_slice(cs[i].encode_utf8(&mut buf).as_bytes());
        i += 1;
    }
    out
}

// Arithmetic: + - * / ** and brackets, on integers of any size.  Division
// rounds down.
struct Arith {
    cs: Vec<char>,
    at: usize,
}

impl Arith {
    fn new(t: &str) -> Arith {
        Arith { cs: t.chars().collect(), at: 0 }
    }

    fn result(&mut self) -> Option<BigInt> {
        let v = self.sum()?;
        self.blanks();
        if self.at == self.cs.len() {
            Some(v)
        } else {
            None
        }
    }

    fn blanks(&mut self) {
        while self.at < self.cs.len() && is_space(self.cs[self.at]) {
            self.at += 1;
        }
    }

    fn peek(&mut self) -> Option<char> {
        self.blanks();
        self.cs.get(self.at).copied()
    }

    fn sum(&mut self) -> Option<BigInt> {
        let mut v = self.product()?;
        while let Some(c) = self.peek() {
            if c != '+' && c != '-' {
                break;
            }
            self.at += 1;
            let w = self.product()?;
            v = if c == '+' { v + w } else { v - w };
        }
        Some(v)
    }

    fn product(&mut self) -> Option<BigInt> {
        let mut v = self.signed()?;
        while let Some(c) = self.peek() {
            let power = c == '*' && self.cs.get(self.at + 1) == Some(&'*');
            if !(c == '*' || c == '/') || power {
                break;
            }
            self.at += 1;
            let w = self.signed()?;
            if c == '*' {
                v *= w;
            } else {
                if w.is_zero() {
                    return None;
                }
                v = v.div_floor(&w);
            }
        }
        Some(v)
    }

    // (a minus sign binds less than **: -2 ** 2 is -4)
    fn signed(&mut self) -> Option<BigInt> {
        match self.peek()? {
            '-' => {
                self.at += 1;
                Some(-self.signed()?)
            }
            '+' => {
                self.at += 1;
                self.signed()
            }
            _ => self.power(),
        }
    }

    fn power(&mut self) -> Option<BigInt> {
        let v = self.atom()?;
        if self.peek() == Some('*') && self.cs.get(self.at + 1) == Some(&'*') {
            self.at += 2;
            let w = self.signed()?;
            // (to a power below nought it is no whole number)
            let e = w.to_u32()?;
            return Some(num_traits::pow(v, e as usize));
        }
        Some(v)
    }

    fn atom(&mut self) -> Option<BigInt> {
        match self.peek()? {
            '(' => {
                self.at += 1;
                let v = self.sum()?;
                if self.peek()? != ')' {
                    return None;
                }
                self.at += 1;
                Some(v)
            }
            c if c.is_ascii_digit() => {
                let from = self.at;
                while self.at < self.cs.len() && self.cs[self.at].is_ascii_digit() {
                    self.at += 1;
                }
                let digits: String = self.cs[from..self.at].iter().collect();
                // (a number that starts with 0 is written in eights)
                if digits.len() > 1 && digits.starts_with('0') {
                    BigInt::parse_bytes(digits.as_bytes(), 8)
                } else {
                    BigInt::parse_bytes(digits.as_bytes(), 10)
                }
            }
            _ => None,
        }
    }
}

fn abort(msg: &str) -> ! {
    eprintln!("{}", msg);
    exit(1)
}

fn basename(path: &str) -> String {
    let p = path.trim_end_matches('/');
    match p.rfind('/') {
        Some(at) => p[at + 1..].to_string(),
        None => (if p.is_empty() && !path.is_empty() { "/" } else { p }).to_string(),
    }
}

fn main() {
    let mut unit: Option<f64> = None;
    let mut row_width: Option<f64> = None;
    let mut verify = true;
    let mut list = false;
    let mut title: Option<String> = None;
    let mut maxb = 6;
    let mut files: Vec<String> = Vec::new();
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        match a.as_str() {
            "--max-band" => maxb = exact::to_i(args.next().unwrap_or_default().as_bytes()),
            "--unit" => unit = Some(exact::to_f(args.next().unwrap_or_default().as_bytes())),
            "--row-width" => row_width = Some(exact::to_f(args.next().unwrap_or_default().as_bytes())),
            "--no-verify" => verify = false,
            "--list" => list = true,
            "--title" => title = args.next(),
            _ if a.starts_with('-') => abort(&format!("sasm2svg: unknown option {}", a)),
            _ => files.push(a),
        }
    }
    if files.is_empty() {
        abort("sasm2svg: no input");
    }

    let text = match std::fs::read(&files[0]) {
        Ok(d) => match String::from_utf8(d) {
            Ok(t) => t,
            Err(_) => abort(&format!("sasm2svg: {}: invalid byte sequence in UTF-8", files[0])),
        },
        Err(e) => abort(&format!("sasm2svg: {}: {}", files[0], e)),
    };
    let mut asm = Assembler::new(maxb);
    if let Err(e) = asm.assemble(&text, &basename(&files[0])) {
        abort(&format!("sasm2svg: {}", e));
    }
    let prog = &asm.prog;

    let unit = unit.or(asm.unit).unwrap_or(12.0);
    let rw = row_width.or(asm.row_width).unwrap_or(60.0);

    if list {
        for (i, ins) in prog.iter().enumerate() {
            let what = if ins.op == Op::Push {
                ins.arg.map(|a| a.to_string()).unwrap_or_default()
            } else {
                ins.target.map(|t| format!("-> {}", t)).unwrap_or_default()
            };
            eprintln!("{:5}  {:<8} {}", i, ins.op.name(), what);
        }
        eprintln!("{} instructions", prog.len());
    }

    let (items, segs) = match draw::compile(prog, unit, rw, verify) {
        Ok(r) => r,
        Err(e) => abort(&format!("sasm2svg: {}", e)),
    };

    let mut head: Vec<String> = Vec::new();
    if let Some(t) = title {
        head.push(t);
    }
    head.extend(asm.header.iter().cloned());
    let njump = prog.iter().filter(|i| i.op.is_jump()).count();
    let links: Vec<&[draw::Item]> = items.windows(3).filter(|w| w[1].role == Role::Link).collect();
    let between = links.iter().filter(|w| w[0].op == Op::Push && w[2].op == Op::Push).count();
    head.push(format!("{} instructions ({} jumps), U = {}", prog.len(), njump, exact::fmt_g(unit)));
    head.push(format!(
        "{} straight strokes stand between signs: {} part one push from the next, {} are there for room",
        links.len(),
        between,
        links.len() - between
    ));
    head.push(format!("drawn by sasm2svg from {}", basename(&files[0])));
    println!("{}", render::svg(&segs, unit, &head, None));
}
