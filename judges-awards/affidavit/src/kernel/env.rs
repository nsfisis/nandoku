//! グローバル環境。定義・帰納型・コンストラクタ・再帰子を保持する。

use super::term::Term;
use std::collections::HashMap;

/// コンストラクタ情報。
#[derive(Clone, Debug)]
pub struct CtorInfo {
    pub name: String,
    pub ind: String,
    pub idx: usize,
    /// 完全な型(Π args. Ind)
    pub ty: Term,
    /// 各引数が再帰位置(型が当該帰納型)か
    pub rec_flags: Vec<bool>,
}

/// 帰納型情報(パラメータ・インデックスなしの簡約版)。
#[derive(Clone, Debug)]
pub struct IndInfo {
    pub name: String,
    /// 型(= Sort(sort))。本実装では帰納型はアリティ Sort のみ。
    pub sort: u32,
    pub ctors: Vec<String>,
}

#[derive(Clone, Debug)]
pub enum Decl {
    /// 定義: 型と本体(δ 簡約可能)
    Def { ty: Term, body: Term },
    /// 公理/仮定: 型のみ
    Axiom { ty: Term },
    /// 帰納型本体
    Ind(IndInfo),
    /// コンストラクタ
    Ctor(CtorInfo),
    /// 再帰子(名前は `<Ind>_rec`)
    Rec { ind: String, ty: Term },
}

#[derive(Clone, Default)]
pub struct Env {
    pub decls: HashMap<String, Decl>,
}

impl Env {
    pub fn new() -> Self {
        Env::default()
    }

    pub fn get(&self, name: &str) -> Option<&Decl> {
        self.decls.get(name)
    }

    /// 定数の型を返す。
    pub fn type_of_const(&self, name: &str) -> Option<Term> {
        match self.decls.get(name)? {
            Decl::Def { ty, .. } => Some(ty.clone()),
            Decl::Axiom { ty } => Some(ty.clone()),
            Decl::Ind(i) => Some(Term::Sort(i.sort)),
            Decl::Ctor(c) => Some(c.ty.clone()),
            Decl::Rec { ty, .. } => Some(ty.clone()),
        }
    }

    pub fn ind(&self, name: &str) -> Option<&IndInfo> {
        match self.decls.get(name)? {
            Decl::Ind(i) => Some(i),
            _ => None,
        }
    }

    pub fn ctor(&self, name: &str) -> Option<&CtorInfo> {
        match self.decls.get(name)? {
            Decl::Ctor(c) => Some(c),
            _ => None,
        }
    }

    pub fn insert(&mut self, name: &str, d: Decl) {
        self.decls.insert(name.to_string(), d);
    }
}
