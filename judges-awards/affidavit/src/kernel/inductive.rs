//! 帰納型の宣言。コンストラクタ登録・再帰子(eliminator)の自動生成・positivity 検査。
//! 簡約のためパラメータ/インデックスなしの帰納型に限定(Nat, Expr, Bool, List要素なし等)。
//! 等式 `Eq` だけは宇宙の都合で組み込み(`install_equality`)として別途提供する。

use super::env::{CtorInfo, Decl, Env, IndInfo};
use super::nterm::{arr, napp, napps, nconst, npi, nsort, nv, NTerm};
use super::reduce::whnf;
use super::term::Term;

/// 再帰子の動機が住む宇宙(十分大きく取り、累積部分型で小さい動機も受ける)。
pub const BIG: u32 = 1000;

/// コンストラクタ宣言(引数の名前と型の列。結果型は常に当該帰納型)。
pub struct NCtorDecl {
    pub name: String,
    pub args: Vec<(String, NTerm)>,
}

/// 帰納型宣言(アリティは Sort のみ)。
pub struct NIndDecl {
    pub name: String,
    pub sort: u32,
    pub ctors: Vec<NCtorDecl>,
}

/// 帰納型を環境へ宣言する。失敗時(positivity 違反・宇宙制約違反・型エラー)は Err。
/// 検査に失敗した帰納型は env に痕跡を残さない(部分挿入をロールバックする)。
pub fn declare(env: &mut Env, decl: &NIndDecl) -> Result<(), String> {
    match declare_inner(env, decl) {
        Ok(()) => Ok(()),
        Err(e) => {
            // 手順1で先に挿入した本体・途中まで登録した構成子/再帰子を撤去。
            env.decls.remove(&decl.name);
            for c in &decl.ctors {
                env.decls.remove(&c.name);
            }
            env.decls.remove(&format!("{}_rec", decl.name));
            Err(e)
        }
    }
}

fn declare_inner(env: &mut Env, decl: &NIndDecl) -> Result<(), String> {
    let ind = &decl.name;

    // 1) 帰納型本体を先に登録(コンストラクタ型が自身を参照できるように)。
    env.insert(
        ind,
        Decl::Ind(IndInfo {
            name: ind.clone(),
            sort: decl.sort,
            ctors: decl.ctors.iter().map(|c| c.name.clone()).collect(),
        }),
    );

    // 2) コンストラクタ: positivity 検査 + 宇宙制約 + rec_flags 計算 + 型登録。
    for (idx, c) in decl.ctors.iter().enumerate() {
        let mut rec_flags = Vec::with_capacity(c.args.len());
        // 宇宙制約検査用に、先行引数を外側→内側で積む文脈。
        let mut ctx: Vec<Term> = Vec::new();
        let mut scope: Vec<String> = Vec::new();
        for (aname, aty) in &c.args {
            check_positive(ind, aty)?;
            // 各引数型の宇宙を求め、帰納型の宇宙以下であることを要求する。
            // これを欠くと「大きな帰納型を小さい宇宙へ」置けてしまい、large
            // elimination と組んで Girard/Hurkens 矛盾の前提が成立する。
            let aty_t = {
                let mut s = scope.clone();
                aty.lower_in(&mut s)
            };
            let ty_of = super::check::infer(env, &mut ctx, &aty_t).map_err(|e| {
                format!("ctor `{}` arg `{}` ill-typed: {}", c.name, aname, e)
            })?;
            let u = match whnf(env, &ty_of) {
                Term::Sort(u) => u,
                other => {
                    return Err(format!(
                        "ctor `{}` arg `{}` is not a type: {}",
                        c.name,
                        aname,
                        super::term::show(&other)
                    ))
                }
            };
            if u > decl.sort {
                return Err(format!(
                    "ctor `{}` arg `{}` lives in Sort{}, exceeding inductive `{}` : Sort{} \
                     (large inductive in a small universe is unsound)",
                    c.name, aname, u, ind, decl.sort
                ));
            }
            ctx.push(aty_t);
            scope.push(aname.clone());
            rec_flags.push(is_recursive(ind, aty));
        }
        // 完全な型 Π args. Ind
        let full = build_ctor_type(ind, &c.args);
        let full_t = full.lower();
        // 型検査(Sort になるはず)
        super::check::infer_closed(env, &full_t)
            .map_err(|e| format!("ctor `{}` ill-typed: {}", c.name, e))?;
        env.insert(
            &c.name,
            Decl::Ctor(CtorInfo {
                name: c.name.clone(),
                ind: ind.clone(),
                idx,
                ty: full_t,
                rec_flags,
            }),
        );
    }

    // 3) 再帰子を生成・登録。
    let rec_n = recursor_nterm(decl);
    let rec_t = rec_n.lower();
    super::check::infer_closed(env, &rec_t)
        .map_err(|e| format!("recursor for `{}` ill-typed: {}", ind, e))?;
    env.insert(
        &format!("{}_rec", ind),
        Decl::Rec {
            ind: ind.clone(),
            ty: rec_t,
        },
    );

    Ok(())
}

/// 引数の型が帰納型そのものか(直接再帰)。
/// 帰納型名は入力層の都合で `Const`(Rust ビルダー)・`Var`(S 式リーダ。lower で
/// 定数化される)のどちらでも来うる。構成子引数の文脈では `ind` を束縛する束縛子が
/// 無いため、両形を同一視して安全に再帰位置と判定する。
fn is_recursive(ind: &str, ty: &NTerm) -> bool {
    matches!(ty, NTerm::Const(c) | NTerm::Var(c) if c == ind)
}

/// strict positivity(簡略): `ind` は「引数型まるごと = Const(ind)」としてのみ出現可。
/// それ以外(App の内側・Pi の左右など)に出たら拒否。
fn check_positive(ind: &str, ty: &NTerm) -> Result<(), String> {
    if is_recursive(ind, ty) {
        return Ok(());
    }
    if mentions(ind, ty) {
        return Err(format!(
            "positivity violation: `{}` occurs non-strictly-positively in a constructor argument",
            ind
        ));
    }
    Ok(())
}

fn mentions(ind: &str, ty: &NTerm) -> bool {
    match ty {
        NTerm::Const(c) | NTerm::Var(c) => c == ind,
        NTerm::Sort(_) => false,
        NTerm::App(f, a) => mentions(ind, f) || mentions(ind, a),
        NTerm::Pi(_, a, b) | NTerm::Lam(_, a, b) => mentions(ind, a) || mentions(ind, b),
    }
}

/// Π(a_1:A_1)...(a_n:A_n). Ind
fn build_ctor_type(ind: &str, args: &[(String, NTerm)]) -> NTerm {
    let mut body = nconst(ind);
    for (n, ty) in args.iter().rev() {
        body = npi(n, ty.clone(), body);
    }
    body
}

/// 再帰子型:
/// Π(P:Ind→Sort(BIG)). Π(f_i:Minor_i)... Π(x:Ind). P x
fn recursor_nterm(decl: &NIndDecl) -> NTerm {
    let ind = &decl.name;
    // 結果 Π(x:Ind). P x
    let mut body = npi("x", nconst(ind), napp(nv("P"), nv("x")));
    // 各 minor を外側へ(逆順に巻く → 先頭 ctor が最外)
    for c in decl.ctors.iter().rev() {
        let m = minor_type(ind, c);
        body = npi(&minor_name(&c.name), m, body);
    }
    // P を最外へ
    npi("P", arr(nconst(ind), nsort(BIG)), body)
}

fn minor_name(ctor: &str) -> String {
    format!("f_{}", ctor)
}

/// ctor c のための minor premise の型:
/// Π(data args). Π(ih: P a_r for each recursive a_r). P (c data...)
fn minor_type(ind: &str, c: &NCtorDecl) -> NTerm {
    // P (c a1..an)
    let ctor_app = napps(
        nconst(&c.name),
        c.args.iter().map(|(n, _)| nv(n)).collect(),
    );
    let mut body = napp(nv("P"), ctor_app);
    // IH を内側に(再帰引数のみ、逆順)
    for (n, ty) in c.args.iter().rev() {
        if is_recursive(ind, ty) {
            body = npi(&format!("ih_{}", n), napp(nv("P"), nv(n)), body);
        }
    }
    // データ引数を外側に(逆順)
    for (n, ty) in c.args.iter().rev() {
        body = npi(n, ty.clone(), body);
    }
    body
}

/// 組み込み等式 Eq/refl/J を環境へ導入する。J の ι 簡約は reduce.rs が扱う。
pub fn install_equality(env: &mut Env) {
    // Eq : Π(A:Sort0)(a:A)(b:A). Sort0
    let eq_ty = npi(
        "A",
        nsort(0),
        npi("a", nv("A"), npi("b", nv("A"), nsort(0))),
    );
    env.insert("Eq", Decl::Axiom { ty: eq_ty.lower() });

    // refl : Π(A:Sort0)(a:A). Eq A a a
    let refl_ty = npi(
        "A",
        nsort(0),
        npi(
            "a",
            nv("A"),
            napps(nconst("Eq"), vec![nv("A"), nv("a"), nv("a")]),
        ),
    );
    env.insert("refl", Decl::Axiom { ty: refl_ty.lower() });

    // J : Π(A:Sort0)(a:A)
    //       (P : Π(b:A). Eq A a b → Sort(BIG))
    //       (h : P a (refl A a))
    //       Π(b:A)(e:Eq A a b). P b e
    let p_ty = npi(
        "b",
        nv("A"),
        arr(
            napps(nconst("Eq"), vec![nv("A"), nv("a"), nv("b")]),
            nsort(BIG),
        ),
    );
    let h_ty = napps(
        nv("P"),
        vec![nv("a"), napps(nconst("refl"), vec![nv("A"), nv("a")])],
    );
    let tail = npi(
        "b",
        nv("A"),
        npi(
            "e",
            napps(nconst("Eq"), vec![nv("A"), nv("a"), nv("b")]),
            napps(nv("P"), vec![nv("b"), nv("e")]),
        ),
    );
    let j_ty = npi(
        "A",
        nsort(0),
        npi("a", nv("A"), npi("P", p_ty, npi("h", h_ty, tail))),
    );
    env.insert("J", Decl::Axiom { ty: j_ty.lower() });
}
