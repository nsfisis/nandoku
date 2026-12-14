//! affidavit — レジスタマシンの上に言語・意味論・コンパイラを築き、
//! その正しさを形式的に証明して初めてプログラムを動かせる難解言語。
//!
//! - `reg`     : 公理1 レジスタマシン(実機 VM)
//! - `kernel`  : 公理2 CIC 断片の証明カーネル
//! - `sexp`    : S 式ローダ(ユーザーファイル用の制限つきローダを含む)
//! - `meta`    : prelude と枠組み(std / machine / minsky)のロード
//! - `reflect` : カーネルの RProg 値を VM 命令列へ
//! - `contract`: 予約語の契約(run の要件)の検査

pub mod reg;
pub mod kernel;
pub mod sexp;
pub mod meta;
pub mod reflect;
pub mod contract;
