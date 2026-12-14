//! Layer0 VM。カーネル内モデル `lang/machine.lang` の `exec1`/`step1` に 1 命令ずつ忠実な実行器。
//! 無限レジスタ/メモリ(読み 0 埋め)、fuel 付き実行ループ。TCB の一部。
//!
//! カーネルとの対応で注意する点:
//! - 範囲外の pc は `RHlt`(`fetch` の既定値)と同じく停止。
//! - 値はカーネルでは上限のない Nat。i64 を溢れる演算は黙って wrap せず `Overflow` で止める。

use super::isa::{Instr, Reg, Word};
use std::collections::{HashMap, VecDeque};

/// 実行の終了理由。
#[derive(Debug, PartialEq, Eq)]
pub enum Halt {
    /// 停止(`Hlt` 命令、または範囲外の pc)
    Hlt,
    /// fuel(最大ステップ数)を使い切った
    OutOfFuel,
    /// i64 を溢れた(検証済みモデルの外)
    Overflow,
}

/// レジスタマシンの状態。
pub struct Vm {
    pub regs: Vec<Word>,
    pub mem: HashMap<Word, Word>,
    pub pc: usize,
    pub input: VecDeque<Word>,
    pub output: Vec<Word>,
    pub steps: u64,
}

impl Vm {
    pub fn new(input: Vec<Word>) -> Self {
        Vm {
            regs: Vec::new(),
            mem: HashMap::new(),
            pc: 0,
            input: input.into_iter().collect(),
            output: Vec::new(),
            steps: 0,
        }
    }

    #[inline]
    fn rd(&self, r: Reg) -> Word {
        self.regs.get(r as usize).copied().unwrap_or(0)
    }

    #[inline]
    fn wr(&mut self, r: Reg, v: Word) {
        let i = r as usize;
        if i >= self.regs.len() {
            self.regs.resize(i + 1, 0);
        }
        self.regs[i] = v;
    }

    /// `prog` を最大 `fuel` ステップ実行する。
    pub fn run(&mut self, prog: &[Instr], fuel: u64) -> Halt {
        while self.steps < fuel {
            let instr = match prog.get(self.pc) {
                Some(i) => i.clone(),
                None => return Halt::Hlt,
            };
            self.steps += 1;
            self.pc += 1;
            match instr {
                Instr::Set(d, imm) => self.wr(d, imm),
                Instr::Mov(d, s) => {
                    let v = self.rd(s);
                    self.wr(d, v);
                }
                Instr::Add(d, a, b) => match self.rd(a).checked_add(self.rd(b)) {
                    Some(v) => self.wr(d, v),
                    None => return Halt::Overflow,
                },
                Instr::Sub(d, a, b) => {
                    let v = (self.rd(a) - self.rd(b)).max(0);
                    self.wr(d, v);
                }
                Instr::Mul(d, a, b) => match self.rd(a).checked_mul(self.rd(b)) {
                    Some(v) => self.wr(d, v),
                    None => return Halt::Overflow,
                },
                Instr::Div(d, a, b) => {
                    let (x, y) = (self.rd(a), self.rd(b));
                    self.wr(d, if y == 0 { 0 } else { x / y });
                }
                Instr::Mod(d, a, b) => {
                    let (x, y) = (self.rd(a), self.rd(b));
                    self.wr(d, if y == 0 { x } else { x % y });
                }
                Instr::Ld(d, a) => {
                    let v = self.mem.get(&self.rd(a)).copied().unwrap_or(0);
                    self.wr(d, v);
                }
                Instr::St(a, b) => {
                    let (addr, v) = (self.rd(a), self.rd(b));
                    self.mem.insert(addr, v);
                }
                Instr::Jz(r, addr) => {
                    if self.rd(r) == 0 {
                        self.pc = addr;
                    }
                }
                Instr::Jmp(addr) => self.pc = addr,
                Instr::In(d) => {
                    let v = self.input.pop_front().unwrap_or(0);
                    self.wr(d, v);
                }
                Instr::Out(a) => {
                    let v = self.rd(a);
                    self.output.push(v);
                }
                Instr::Hlt => return Halt::Hlt,
            }
        }
        Halt::OutOfFuel
    }
}
