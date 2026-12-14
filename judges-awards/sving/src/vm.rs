use std::collections::HashMap;
use std::io::{Read, Write};

use num_bigint::BigInt;
use num_integer::Integer;
use num_traits::{Signed, ToPrimitive, Zero};

use crate::ops::{Error, Op};

// The Sving machine: a stack of bignums, a memory of bignums indexed by any
// integer, and a call stack.  Running off the end of the line returns from
// the current call, or stops the program when there is none.
pub struct VM<'a> {
    prog: &'a [(Op, Option<i64>)],
    partners: &'a [Option<usize>],
    s: Vec<BigInt>,               // data stack
    mem: HashMap<BigInt, BigInt>, // memory: address -> integer
    r: Vec<usize>,                // call stack
    pc: usize,
    input: &'a mut dyn Read,
    output: &'a mut dyn Write,
    max: Option<i64>,
    trace: Option<&'a mut dyn Write>,
    pub steps: i64,
    /// looked at before every instruction: the run stops when it says so
    pub stop: Option<&'a dyn Fn() -> bool>,
}

/// how a run ended
pub enum End {
    Done,
    Stopped,                   // (by `stop`)
    Unwritten(std::io::Error), // what the program printed could not be written
}

impl<'a> VM<'a> {
    pub fn new(
        prog: &'a [(Op, Option<i64>)],
        partners: &'a [Option<usize>],
        input: &'a mut dyn Read,
        output: &'a mut dyn Write,
        max_steps: Option<i64>,
        trace: Option<&'a mut dyn Write>,
    ) -> VM<'a> {
        VM {
            prog,
            partners,
            s: Vec::new(),
            mem: HashMap::new(),
            r: Vec::new(),
            pc: 0,
            input,
            output,
            max: max_steps,
            trace,
            steps: 0,
            stop: None,
        }
    }

    fn pop(&mut self) -> BigInt {
        self.s.pop().unwrap_or_else(BigInt::zero)
    }

    pub fn run(&mut self) -> Result<End, Error> {
        loop {
            if self.pc >= self.prog.len() {
                match self.r.pop() {
                    None => return Ok(End::Done),
                    Some(pc) => {
                        self.pc = pc;
                        continue;
                    }
                }
            }
            if let Some(stop) = self.stop {
                if stop() {
                    return Ok(End::Stopped);
                }
            }
            let (op, arg) = self.prog[self.pc];
            if let Some(t) = self.trace.as_mut() {
                let from = self.s.len().saturating_sub(6);
                let stack: Vec<String> = self.s[from..].iter().map(|v| v.to_string()).collect();
                let _ = writeln!(
                    t,
                    "{:6} {:<7} {:<4} stack=[{}]",
                    self.pc,
                    op.name(),
                    arg.map(|a| a.to_string()).unwrap_or_default(),
                    stack.join(", ")
                );
            }
            self.steps += 1;
            if let Some(max) = self.max {
                if self.steps > max {
                    return Err(Error(format!("step limit ({}) exceeded", max)));
                }
            }
            let mut nxt = Some(self.pc + 1);
            match op {
                Op::Push => self.s.push(BigInt::from(arg.unwrap_or(0))),
                Op::Pop => {
                    self.pop();
                }
                Op::Add => {
                    let b = self.pop();
                    let a = self.pop();
                    self.s.push(a + b);
                }
                Op::Sub => {
                    let b = self.pop();
                    let a = self.pop();
                    self.s.push(a - b);
                }
                Op::Mul => {
                    let b = self.pop();
                    let a = self.pop();
                    self.s.push(a * b);
                }
                Op::Div => {
                    let b = self.pop();
                    let a = self.pop();
                    self.s.push(if b.is_zero() { BigInt::zero() } else { a.div_floor(&b) });
                }
                Op::Load => {
                    let addr = self.pop();
                    let v = self.mem.get(&addr).cloned().unwrap_or_else(BigInt::zero);
                    self.s.push(v);
                }
                Op::Store => {
                    let addr = self.pop();
                    let v = self.pop();
                    self.mem.insert(addr, v);
                }
                Op::Out => {
                    let v = self.pop();
                    let byte = if v.is_negative() {
                        v.mod_floor(&BigInt::from(256)).to_u8().unwrap()
                    } else {
                        v.iter_u32_digits().next().unwrap_or(0) as u8
                    };
                    // (nobody may be listening any more: a program that never
                    // ends must not go on writing to nobody for ever)
                    if let Err(e) = self.output.write_all(&[byte]) {
                        return Ok(End::Unwritten(e));
                    }
                }
                Op::In => {
                    let mut c = [0u8; 1];
                    let v = loop {
                        match self.input.read(&mut c) {
                            Ok(0) => break -1,
                            Ok(_) => break c[0] as i64,
                            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => {
                                if let Some(stop) = self.stop {
                                    if stop() {
                                        return Ok(End::Stopped);
                                    }
                                }
                            }
                            Err(_) => break -1,
                        }
                    };
                    self.s.push(BigInt::from(v));
                }
                Op::Nop => {}
                Op::Jz => {
                    if self.pop().is_zero() {
                        nxt = self.partners[self.pc];
                    }
                }
                Op::Call => {
                    let t = match self.partners[self.pc] {
                        None => return Ok(End::Done),
                        Some(t) => t,
                    };
                    self.r.push(self.pc + 1);
                    nxt = Some(t);
                }
                Op::Ruler => return Err(Error(format!("unknown opcode :{}", op.name()))),
            }
            match nxt {
                None => return Ok(End::Done),
                Some(n) => self.pc = n,
            }
        }
    }
}
