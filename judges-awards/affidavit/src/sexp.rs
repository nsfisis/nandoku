//! S 式記法(全レイヤー共通)。DECISIONS R4。
//!
//! ユーザーは言語・意味論・コンパイラ・証明をすべて S 式で書く。
//! 本モジュールは次を提供する:
//! テキスト → [`Sexp`] のパーサ、[`Sexp`] → [`NTerm`] の項リーダ(special form 解釈)、
//! トップレベル宣言フォーム(`inductive`/`def`/`axiom`)のローダ。
//! `def` は登録前にカーネルで型検査されるため、ここを通ったものは
//! すべて健全(公理1+公理2 の信頼境界の内側)。
//!
//! ## 構文(要約)
//! ```text
//! 項:
//!   x                      変数 or 定数(lower が解決)
//!   42                     Nat リテラル(= S(S..O))
//!   (Sort n)  Type0 Type1  宇宙
//!   (lambda (x T) body)         単一束縛
//!   (lambda ((x A)(y B)) body)  多重束縛(糖衣)
//!   (forall (x T) body) / (Pi ...) / (-> A B C)   依存・非依存関数型
//!   (f a b c)              適用(左結合)
//!
//! トップレベル:
//!   (inductive Name Sort (Ctor (arg Ty)...) (Ctor ...) ...)
//!   (def name Ty Body)
//!   (axiom name Ty)
//! ```

use crate::kernel::check::check;
use crate::kernel::env::{Decl, Env};
use crate::kernel::inductive::{declare, NCtorDecl, NIndDecl};
use crate::kernel::nterm::*;
use crate::meta::prelude::nat;

// ---------------------------------------------------------------------------
// 1) パーサ
// ---------------------------------------------------------------------------

/// S 式の生表現。
#[derive(Clone, Debug, PartialEq)]
pub enum Sexp {
    Atom(String),
    List(Vec<Sexp>),
}

impl Sexp {
    pub fn as_atom(&self) -> Option<&str> {
        match self {
            Sexp::Atom(s) => Some(s),
            _ => None,
        }
    }
}

/// 文字列を S 式の列にパースする。`;` 以降は行コメント。
pub fn parse(src: &str) -> Result<Vec<Sexp>, String> {
    let toks = tokenize(src);
    let mut pos = 0;
    let mut forms = Vec::new();
    while pos < toks.len() {
        let (s, np) = parse_one(&toks, pos)?;
        forms.push(s);
        pos = np;
    }
    Ok(forms)
}

#[derive(Debug, PartialEq)]
enum Tok {
    Open,
    Close,
    Atom(String),
}

fn tokenize(src: &str) -> Vec<Tok> {
    let mut toks = Vec::new();
    let mut cur = String::new();
    let mut chars = src.chars().peekable();
    let flush = |cur: &mut String, toks: &mut Vec<Tok>| {
        if !cur.is_empty() {
            toks.push(Tok::Atom(std::mem::take(cur)));
        }
    };
    while let Some(c) = chars.next() {
        match c {
            ';' => {
                // 行コメント
                flush(&mut cur, &mut toks);
                for c in chars.by_ref() {
                    if c == '\n' {
                        break;
                    }
                }
            }
            '(' | '[' => {
                flush(&mut cur, &mut toks);
                toks.push(Tok::Open);
            }
            ')' | ']' => {
                flush(&mut cur, &mut toks);
                toks.push(Tok::Close);
            }
            c if c.is_whitespace() => flush(&mut cur, &mut toks),
            c => cur.push(c),
        }
    }
    flush(&mut cur, &mut toks);
    toks
}

fn parse_one(toks: &[Tok], pos: usize) -> Result<(Sexp, usize), String> {
    match toks.get(pos) {
        None => Err("unexpected end of input".into()),
        Some(Tok::Close) => Err("unexpected `)`".into()),
        Some(Tok::Atom(a)) => Ok((Sexp::Atom(a.clone()), pos + 1)),
        Some(Tok::Open) => {
            let mut items = Vec::new();
            let mut p = pos + 1;
            loop {
                match toks.get(p) {
                    None => return Err("unclosed `(`".into()),
                    Some(Tok::Close) => return Ok((Sexp::List(items), p + 1)),
                    Some(_) => {
                        let (s, np) = parse_one(toks, p)?;
                        items.push(s);
                        p = np;
                    }
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// 2) 項リーダ
// ---------------------------------------------------------------------------

/// S 式を [`NTerm`] へ変換する。
pub fn read_term(s: &Sexp) -> Result<NTerm, String> {
    match s {
        Sexp::Atom(a) => Ok(read_atom(a)),
        Sexp::List(items) => {
            if items.is_empty() {
                return Err("empty list `()` is not a term".into());
            }
            let head = items[0].as_atom();
            match head {
                Some("Sort") => {
                    let n = read_level(items.get(1))?;
                    Ok(nsort(n))
                }
                Some("lambda") | Some("λ") | Some("fun") => read_binder(items, true),
                Some("forall") | Some("Pi") | Some("pi") | Some("∀") => read_binder(items, false),
                Some("->") | Some("→") | Some("arrow") => read_arrow(&items[1..]),
                _ => {
                    // 適用 (f a b ...)
                    let f = read_term(&items[0])?;
                    let mut args = Vec::new();
                    for a in &items[1..] {
                        args.push(read_term(a)?);
                    }
                    Ok(napps(f, args))
                }
            }
        }
    }
}

/// アトム: 全桁数字なら Nat リテラル、`Type0/Type1` は宇宙、それ以外は名前。
fn read_atom(a: &str) -> NTerm {
    if !a.is_empty() && a.bytes().all(|b| b.is_ascii_digit()) {
        if let Ok(n) = a.parse::<u64>() {
            return nat(n);
        }
    }
    match a {
        "Type0" => nsort(0),
        "Type1" => nsort(1),
        _ => nv(a), // lower で束縛 or 定数に解決
    }
}

fn read_level(s: Option<&Sexp>) -> Result<u32, String> {
    s.and_then(Sexp::as_atom)
        .and_then(|a| a.parse::<u32>().ok())
        .ok_or_else(|| "expected universe level after `Sort`".into())
}

/// `(-> A B C)` = A → B → C(右結合)。
fn read_arrow(parts: &[Sexp]) -> Result<NTerm, String> {
    if parts.len() < 2 {
        return Err("`->` needs at least 2 types".into());
    }
    let mut tys = Vec::new();
    for p in parts {
        tys.push(read_term(p)?);
    }
    let mut it = tys.into_iter().rev();
    let mut acc = it.next().unwrap();
    for a in it {
        acc = arr(a, acc);
    }
    Ok(acc)
}

/// `(lambda <binders> body)` / `(forall <binders> body)`。
/// `<binders>` は単一 `(x T)` か、複数 `((x A) (y B))`。
fn read_binder(items: &[Sexp], is_lam: bool) -> Result<NTerm, String> {
    if items.len() != 3 {
        return Err(format!(
            "`{}` expects (binders) and body",
            items[0].as_atom().unwrap_or("?")
        ));
    }
    let binders = parse_binders(&items[1])?;
    let mut body = read_term(&items[2])?;
    for (name, ty) in binders.into_iter().rev() {
        body = if is_lam {
            nlam(&name, ty, body)
        } else {
            npi(&name, ty, body)
        };
    }
    Ok(body)
}

/// 束縛部を `(name, type)` の列へ。単一/複数の両形に対応。
fn parse_binders(s: &Sexp) -> Result<Vec<(String, NTerm)>, String> {
    let Sexp::List(items) = s else {
        return Err("binder must be a list".into());
    };
    if items.is_empty() {
        return Err("empty binder".into());
    }
    // 単一束縛 (x T): 先頭が Atom
    if items[0].as_atom().is_some() {
        return Ok(vec![parse_one_binder(items)?]);
    }
    // 複数束縛 ((x A) (y B) ...): 各要素が (name type)
    let mut out = Vec::new();
    for it in items {
        let Sexp::List(b) = it else {
            return Err("each binder must be (name type)".into());
        };
        out.push(parse_one_binder(b)?);
    }
    Ok(out)
}

fn parse_one_binder(items: &[Sexp]) -> Result<(String, NTerm), String> {
    if items.len() != 2 {
        return Err("binder must be (name type)".into());
    }
    let name = items[0]
        .as_atom()
        .ok_or("binder name must be a symbol")?
        .to_string();
    let ty = read_term(&items[1])?;
    Ok((name, ty))
}

// ---------------------------------------------------------------------------
// 3) ローダ(トップレベル宣言)
// ---------------------------------------------------------------------------

/// 1 つのトップレベルフォームを環境へ適用する。`def` は登録前に型検査される。
pub fn load_form(env: &mut Env, form: &Sexp) -> Result<(), String> {
    let Sexp::List(items) = form else {
        return Err("top-level form must be a list, got atom".into());
    };
    match items.first().and_then(Sexp::as_atom) {
        Some("inductive") => load_inductive(env, items),
        Some("def") => load_def(env, items),
        Some("axiom") => load_axiom(env, items),
        other => Err(format!(
            "unknown top-level form `{}`",
            other.unwrap_or("()")
        )),
    }
}

/// S 式ソース全体を環境へロードする。
pub fn load_str(env: &mut Env, src: &str) -> Result<(), String> {
    for form in parse(src)? {
        load_form(env, &form)?;
    }
    Ok(())
}

/// ユーザーの言語/プログラムファイル用ローダ。`load_str` に加えて次を拒否する:
///  - `axiom`: 公理を置けば satisfaction/complete を証明なしで満たせてしまう。
///  - 既存名の再定義: 上書きを許すと共有層の Sat/Complete/run などを差し替えて契約をすり抜けられる。
///    帰納型は型名・構成子名・再帰子名のすべてを確かめる。
pub fn load_user_str(env: &mut Env, src: &str) -> Result<(), String> {
    for form in parse(src)? {
        load_user_form(env, &form)?;
    }
    Ok(())
}

/// フォームが定義する名前(帰納型は型名・再帰子名・構成子名)。
pub fn defined_names(form: &Sexp) -> Vec<String> {
    let mut names: Vec<String> = Vec::new();
    if let Sexp::List(items) = form {
        let kind = items.first().and_then(Sexp::as_atom);
        if let Some(n) = items.get(1).and_then(Sexp::as_atom) {
            names.push(n.to_string());
            if kind == Some("inductive") {
                names.push(format!("{}_rec", n));
                for c in items.iter().skip(3) {
                    if let Sexp::List(parts) = c {
                        if let Some(cn) = parts.first().and_then(Sexp::as_atom) {
                            names.push(cn.to_string());
                        }
                    }
                }
            }
        }
    }
    names
}

/// `load_user_str` の 1 フォーム版。
pub fn load_user_form(env: &mut Env, form: &Sexp) -> Result<(), String> {
    if let Sexp::List(items) = form {
        if items.first().and_then(Sexp::as_atom) == Some("axiom") {
            let name = items.get(1).and_then(Sexp::as_atom).unwrap_or("?");
            return Err(format!("axiom `{}`: unproven assumptions are not accepted", name));
        }
    }
    if let Some(dup) = defined_names(form).iter().find(|n| env.get(n).is_some()) {
        return Err(format!("`{}` is already defined (redefinition is not allowed)", dup));
    }
    load_form(env, form)
}

/// 名前 x ∈ names を prefix + x に書き換える(束縛変数も同じく書き換わるので意味は変わらない)。
pub fn rename(form: &Sexp, names: &std::collections::HashSet<String>, prefix: &str) -> Sexp {
    match form {
        Sexp::Atom(a) if names.contains(a) => Sexp::Atom(format!("{}{}", prefix, a)),
        Sexp::Atom(a) => Sexp::Atom(a.clone()),
        Sexp::List(xs) => Sexp::List(xs.iter().map(|x| rename(x, names, prefix)).collect()),
    }
}

fn load_inductive(env: &mut Env, items: &[Sexp]) -> Result<(), String> {
    // (inductive Name Sort (Ctor (arg Ty)...) ...)
    if items.len() < 3 {
        return Err("(inductive Name Sort ctors...)".into());
    }
    let name = items[1]
        .as_atom()
        .ok_or("inductive name must be a symbol")?
        .to_string();
    let sort = read_level(items.get(2))?;
    let mut ctors = Vec::new();
    for c in &items[3..] {
        let Sexp::List(parts) = c else {
            return Err("constructor must be a list".into());
        };
        let cname = parts
            .first()
            .and_then(Sexp::as_atom)
            .ok_or("constructor name must be a symbol")?
            .to_string();
        let mut args = Vec::new();
        for a in &parts[1..] {
            let Sexp::List(b) = a else {
                return Err("constructor arg must be (name type)".into());
            };
            args.push(parse_one_binder(b)?);
        }
        ctors.push(NCtorDecl { name: cname, args });
    }
    declare(env, &NIndDecl { name, sort, ctors })
}

fn load_def(env: &mut Env, items: &[Sexp]) -> Result<(), String> {
    // (def name Ty Body)
    if items.len() != 4 {
        return Err("(def name type body)".into());
    }
    let name = items[1].as_atom().ok_or("def name must be a symbol")?;
    let ty = read_term(&items[2])?.lower();
    let body = read_term(&items[3])?.lower();
    check(env, &mut Vec::new(), &body, &ty).map_err(|e| format!("def `{}`: {}", name, e))?;
    env.insert(name, Decl::Def { ty, body });
    Ok(())
}

fn load_axiom(env: &mut Env, items: &[Sexp]) -> Result<(), String> {
    // (axiom name Ty)
    if items.len() != 3 {
        return Err("(axiom name type)".into());
    }
    let name = items[1].as_atom().ok_or("axiom name must be a symbol")?;
    let ty = read_term(&items[2])?.lower();
    crate::kernel::check::infer_closed(env, &ty)
        .map_err(|e| format!("axiom `{}` ill-typed: {}", name, e))?;
    env.insert(name, Decl::Axiom { ty });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_nested() {
        let s = parse("(a (b c) d)").unwrap();
        assert_eq!(s.len(), 1);
        assert_eq!(
            s[0],
            Sexp::List(vec![
                Sexp::Atom("a".into()),
                Sexp::List(vec![Sexp::Atom("b".into()), Sexp::Atom("c".into())]),
                Sexp::Atom("d".into()),
            ])
        );
    }

    #[test]
    fn comments_stripped() {
        let s = parse("; hi\n(a b) ; trailing\n(c)").unwrap();
        assert_eq!(s.len(), 2);
    }

    use crate::kernel::term::show;

    #[test]
    fn arrow_right_assoc() {
        // (-> A B C) == (forall (_ A) (forall (_ B) C)) 構造
        let t = read_term(&parse("(-> A B C)").unwrap()[0]).unwrap();
        let expected = arr(nconst("A"), arr(nconst("B"), nconst("C")));
        assert_eq!(show(&t.lower()), show(&expected.lower()));
    }

    #[test]
    fn multi_binder_sugar() {
        let a = read_term(&parse("(lambda ((x A) (y B)) x)").unwrap()[0]).unwrap();
        let b = nlam("x", nconst("A"), nlam("y", nconst("B"), nv("x")));
        assert_eq!(show(&a.lower()), show(&b.lower()));
    }
}
