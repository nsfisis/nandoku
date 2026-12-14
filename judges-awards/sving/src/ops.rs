use std::fmt;

/// Whatever goes wrong with a program: the message is what the user is told.
#[derive(Debug, Clone)]
pub struct Error(pub String);

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for Error {}

pub const RULER_UNITS: i32 = 8; // the start circle is this many units round

// The four sides a sign can face, as seen on the page (y points UP inside):
// a round arc faces the side it bulges to, a cusp the side its point is on,
// a curl the side its eye is on.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Side {
    Right,
    Up,
    Left,
    Down,
}

pub const SIDES: [Side; 4] = [Side::Right, Side::Up, Side::Left, Side::Down];

impl Side {
    pub fn name(self) -> &'static str {
        match self {
            Side::Right => "right",
            Side::Up => "up",
            Side::Left => "left",
            Side::Down => "down",
        }
    }

    pub fn glyph(self) -> &'static str {
        match self {
            Side::Up => "∩",
            Side::Down => "∪",
            Side::Left => "(",
            Side::Right => ")",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Kind {
    Round,
    Cusp,
    Curl,
}

pub const KINDS: [Kind; 3] = [Kind::Round, Kind::Cusp, Kind::Curl];

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Op {
    Push,
    Add,
    Mul,
    Pop,
    Sub,
    Div,
    Load,
    In,
    Store,
    Out,
    Jz,
    Call,
    Nop,
    Ruler, // (the start circle, among the strokes of the pen: not an instruction)
}

impl Op {
    pub fn name(self) -> &'static str {
        match self {
            Op::Push => "push",
            Op::Add => "add",
            Op::Mul => "mul",
            Op::Pop => "pop",
            Op::Sub => "sub",
            Op::Div => "div",
            Op::Load => "load",
            Op::In => "in",
            Op::Store => "store",
            Op::Out => "out",
            Op::Jz => "jz",
            Op::Call => "call",
            Op::Nop => "nop",
            Op::Ruler => "ruler",
        }
    }

    pub fn from_name(s: &str) -> Option<Op> {
        OPS.iter().copied().find(|o| o.name() == s)
    }

    pub fn is_jump(self) -> bool {
        JUMPS.contains(&self)
    }
}

//          round           cusp        curl
pub const TABLE: [(Side, [Option<Op>; 3]); 4] = [
    (Side::Up, [Some(Op::Push), Some(Op::Add), Some(Op::Mul)]),
    (Side::Down, [Some(Op::Pop), Some(Op::Sub), Some(Op::Div)]),
    (Side::Left, [Some(Op::Load), Some(Op::In), None]),
    (Side::Right, [Some(Op::Store), Some(Op::Out), None]),
];

// A ring on a straight stroke: wound once or twice.  Which way it
// turns does not matter.
pub const LOOP: [(i32, Op); 2] = [(1, Op::Jz), (2, Op::Call)];

pub const JUMPS: [Op; 2] = [Op::Jz, Op::Call];
pub const OPS: [Op; 13] = [
    Op::Push,
    Op::Add,
    Op::Mul,
    Op::Pop,
    Op::Sub,
    Op::Div,
    Op::Load,
    Op::In,
    Op::Store,
    Op::Out,
    Op::Jz,
    Op::Call,
    Op::Nop,
];

pub fn side(ang: f64) -> Side {
    SIDES[(((ang * 180.0 / std::f64::consts::PI) / 90.0).round() as i64).rem_euclid(4) as usize]
}

pub fn op_for(side: Side, kind: Kind) -> Option<Op> {
    let row = TABLE.iter().find(|(s, _)| *s == side).unwrap();
    row.1[KINDS.iter().position(|k| *k == kind).unwrap()]
}

/// the side and the kind of the sign that says op
pub fn sign_of(op: Op) -> Option<(Side, Kind)> {
    let (side, ops) = TABLE.iter().find(|(_, ops)| ops.contains(&Some(op)))?;
    Some((*side, KINDS[ops.iter().position(|o| *o == Some(op)).unwrap()]))
}

// side, kind -> the sign as the eye sees it
pub fn glyph(side: Side, kind: Kind) -> String {
    let g = side.glyph();
    match kind {
        Kind::Round => g.to_string(),
        Kind::Cusp => match side {
            Side::Up => "⋏",
            Side::Down => "⋎",
            Side::Left => "<",
            Side::Right => ">",
        }
        .to_string(),
        Kind::Curl => match side {
            Side::Up => "ℓ",
            Side::Down => "γ",
            Side::Left => "(o",
            Side::Right => "o)",
        }
        .to_string(),
    }
}
