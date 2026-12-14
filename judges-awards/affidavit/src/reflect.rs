//! カーネル内 RISC モデル(`lang/machine.lang`)の `RProg` 値を、実機 VM の命令列へ写す。
//!
//! ランナーは `(compiler main)` をカーネルで正規化して `RProg` 値を得て、ここで命令列に変換し、
//! 実機 VM(`reg::vm`)で走らせる。`RI` の各構成子は VM の命令と 1 対 1 に対応する。

use crate::kernel::env::Env;
use crate::kernel::reduce::normalize;
use crate::kernel::term::{show, spine, Term};
use crate::reg::isa::{Instr, Word};

/// 正規化した `RProg` 値(rnil/rcons の列)を Vec<Instr> へ。
pub fn reflect_rprog(env: &Env, t: &Term) -> Result<Vec<Instr>, String> {
    let mut t = normalize(env, t);
    let mut out = Vec::new();
    loop {
        let (h, args) = spine(&t);
        match &h {
            Term::Const(c) if c == "rnil" => return Ok(out),
            Term::Const(c) if c == "rcons" && args.len() == 2 => {
                out.push(reflect_ri(env, &args[0])?);
                t = normalize(env, &args[1]);
            }
            _ => return Err(format!("not an RProg value: {}", show(&t))),
        }
    }
}

/// 正規形の自然数(S … S O)を数える。
pub fn nat_to_u64(env: &Env, t: &Term) -> Option<u64> {
    let mut t = normalize(env, t);
    let mut count = 0u64;
    loop {
        let (h, args) = spine(&t);
        match h {
            Term::Const(c) if c == "O" => return Some(count),
            Term::Const(c) if c == "S" && args.len() == 1 => {
                count += 1;
                t = args[0].clone();
            }
            _ => return None,
        }
    }
}

fn nat(env: &Env, t: &Term) -> Result<u64, String> {
    nat_to_u64(env, t).ok_or_else(|| format!("not a numeral: {}", show(t)))
}

/// 自然数を VM の型へ。黙って切り詰めると VM がカーネルの意味からずれるので、
/// 収まらない値は実行自体を拒否する。
fn fit<T: TryFrom<u64>>(n: u64, what: &str) -> Result<T, String> {
    T::try_from(n).map_err(|_| format!("{} {} is too large for the machine; refusing to run", what, n))
}

fn reflect_ri(env: &Env, t: &Term) -> Result<Instr, String> {
    let nf = normalize(env, t);
    let (h, a) = spine(&nf);
    let r = |i: usize| -> Result<u32, String> { fit(nat(env, &a[i])?, "register") };
    let w = |i: usize| -> Result<Word, String> { fit(nat(env, &a[i])?, "immediate") };
    let u = |i: usize| -> Result<usize, String> { fit(nat(env, &a[i])?, "jump target") };
    let Term::Const(c) = &h else {
        return Err(format!("not an RI value: {}", show(&nf)));
    };
    match (c.as_str(), a.len()) {
        ("RSet", 2) => Ok(Instr::Set(r(0)?, w(1)?)),
        ("RMov", 2) => Ok(Instr::Mov(r(0)?, r(1)?)),
        ("RAdd", 3) => Ok(Instr::Add(r(0)?, r(1)?, r(2)?)),
        ("RSub", 3) => Ok(Instr::Sub(r(0)?, r(1)?, r(2)?)),
        ("RMul", 3) => Ok(Instr::Mul(r(0)?, r(1)?, r(2)?)),
        ("RDiv", 3) => Ok(Instr::Div(r(0)?, r(1)?, r(2)?)),
        ("RMod", 3) => Ok(Instr::Mod(r(0)?, r(1)?, r(2)?)),
        ("RLd", 2) => Ok(Instr::Ld(r(0)?, r(1)?)),
        ("RSt", 2) => Ok(Instr::St(r(0)?, r(1)?)),
        ("RJz", 2) => Ok(Instr::Jz(r(0)?, u(1)?)),
        ("RJmp", 1) => Ok(Instr::Jmp(u(0)?)),
        ("RIn", 1) => Ok(Instr::In(r(0)?)),
        ("ROut", 1) => Ok(Instr::Out(r(0)?)),
        ("RHlt", 0) => Ok(Instr::Hlt),
        _ => Err(format!("not an RI value: {}", show(&nf))),
    }
}
