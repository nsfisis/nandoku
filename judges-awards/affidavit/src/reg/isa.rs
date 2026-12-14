//! Layer0 命令セット。カーネル内モデル `lang/machine.lang` の `RI` と 1 対 1 に対応する。

/// マシンワード。値は常に非負(カーネルの Nat)。i64 を超える計算は `Halt::Overflow` で止める。
pub type Word = i64;

/// レジスタ番号。
pub type Reg = u32;

/// Layer0 命令。`Jz`/`Jmp` の分岐先は命令インデックス。
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Instr {
    /// `rd = imm`(RSet)
    Set(Reg, Word),
    /// `rd = rs`(RMov)
    Mov(Reg, Reg),
    /// `rd = ra + rb`(RAdd)
    Add(Reg, Reg, Reg),
    /// `rd = max(ra - rb, 0)`(RSub = monus)
    Sub(Reg, Reg, Reg),
    /// `rd = ra * rb`(RMul)
    Mul(Reg, Reg, Reg),
    /// `rd = ra / rb`、`rb = 0` なら 0(RDiv)
    Div(Reg, Reg, Reg),
    /// `rd = ra mod rb`、`rb = 0` なら `ra`(RMod)
    Mod(Reg, Reg, Reg),
    /// `rd = M[ra]`(RLd)
    Ld(Reg, Reg),
    /// `M[ra] = rb`(RSt)
    St(Reg, Reg),
    /// `if ra == 0 then pc = addr`(RJz)
    Jz(Reg, usize),
    /// `pc = addr`(RJmp)
    Jmp(usize),
    /// 入力テープから 1 語読み `rd` へ、尽きていたら 0(RIn)
    In(Reg),
    /// `ra` を出力テープへ(ROut)
    Out(Reg),
    /// 停止(RHlt)
    Hlt,
}
