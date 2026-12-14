//! 公理2: CIC 断片の証明カーネル(P1)。
//!
//! - `term`      : コア項(de Bruijn)
//! - `nterm`     : 名前付き入力層 → コアへ lower
//! - `env`       : グローバル環境(定義/帰納型/コンストラクタ/再帰子)
//! - `reduce`    : whnf/normalize/conv/sub(β δ ι、J 簡約)
//! - `inductive` : 帰納型宣言 + 再帰子生成 + positivity、組み込み等式
//! - `check`     : 双方向型検査
//!
//! 信頼境界(TCB): このモジュール群が「型が付けば命題は真」を担保する。

pub mod check;
pub mod env;
pub mod inductive;
pub mod nterm;
pub mod reduce;
pub mod term;

pub use env::{Decl, Env};
pub use term::Term;
