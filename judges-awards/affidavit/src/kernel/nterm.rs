//! 名前付き項。de Bruijn の手作業を避けるための入力層。
//! 再帰子の自動生成・テスト・S式ローダ(P2)からの構築に使い、`lower` でコア項へ落とす。

use super::term::{self, Term};

#[derive(Clone, Debug)]
pub enum NTerm {
    /// 束縛変数(スコープ内の名前)。グローバルは `Const` を使う。
    Var(String),
    Sort(u32),
    Pi(String, Box<NTerm>, Box<NTerm>),
    Lam(String, Box<NTerm>, Box<NTerm>),
    App(Box<NTerm>, Box<NTerm>),
    Const(String),
}

use NTerm::*;

pub fn nv(s: &str) -> NTerm {
    Var(s.to_string())
}
pub fn nsort(u: u32) -> NTerm {
    Sort(u)
}
pub fn nconst(s: &str) -> NTerm {
    Const(s.to_string())
}
pub fn npi(n: &str, a: NTerm, b: NTerm) -> NTerm {
    Pi(n.to_string(), Box::new(a), Box::new(b))
}
pub fn nlam(n: &str, a: NTerm, b: NTerm) -> NTerm {
    Lam(n.to_string(), Box::new(a), Box::new(b))
}
pub fn napp(f: NTerm, a: NTerm) -> NTerm {
    App(Box::new(f), Box::new(a))
}
pub fn napps(f: NTerm, args: Vec<NTerm>) -> NTerm {
    args.into_iter().fold(f, napp)
}
/// 非依存関数型 A → B
pub fn arr(a: NTerm, b: NTerm) -> NTerm {
    npi("_", a, b)
}

impl NTerm {
    /// 名前 → de Bruijn。`scope` は外側から内側への束縛名スタック。
    /// スコープに無い `Var` はグローバル定数として扱う(寛容化)。
    pub fn lower(&self) -> Term {
        self.lower_in(&mut Vec::new())
    }

    pub fn lower_in(&self, scope: &mut Vec<String>) -> Term {
        match self {
            Var(name) => {
                // 内側(末尾)から探す
                for (depth, n) in scope.iter().rev().enumerate() {
                    if n == name {
                        return term::var(depth);
                    }
                }
                term::cst(name) // 束縛にないので定数扱い
            }
            Sort(u) => term::sort(*u),
            Const(s) => term::cst(s),
            App(f, a) => term::app(f.lower_in(scope), a.lower_in(scope)),
            Pi(n, a, b) => {
                let la = a.lower_in(scope);
                scope.push(n.clone());
                let lb = b.lower_in(scope);
                scope.pop();
                term::pi(n, la, lb)
            }
            Lam(n, a, b) => {
                let la = a.lower_in(scope);
                scope.push(n.clone());
                let lb = b.lower_in(scope);
                scope.pop();
                term::lam(n, la, lb)
            }
        }
    }
}
