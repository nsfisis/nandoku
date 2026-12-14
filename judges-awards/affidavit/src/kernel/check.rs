//! 双方向型検査(infer/check)。Curry–Howard: 証明項が命題型に check 通過 = 証明成立。

use super::env::Env;
use super::reduce::{sub, whnf};
use super::term::{show, Term};
use std::rc::Rc;

pub type Tc<T> = Result<T, String>;

/// `ctx` は外側→内側の束縛型スタック。Var(k) の型は ctx[len-1-k] を (k+1) シフト。
pub fn infer(env: &Env, ctx: &mut Vec<Term>, t: &Term) -> Tc<Term> {
    match t {
        Term::Var(k) => {
            let n = ctx.len();
            if *k >= n {
                return Err(format!("unbound variable #{}", k));
            }
            Ok(ctx[n - 1 - k].shift((*k + 1) as isize, 0))
        }
        // 溢れて 0 に戻ると Sort(u32::MAX) : Sort0 となり Type:Type(Girard の矛盾)に落ちる。
        Term::Sort(u) => u
            .checked_add(1)
            .map(Term::Sort)
            .ok_or_else(|| format!("universe level {} has no successor", u)),
        Term::Const(name) => env
            .type_of_const(name)
            .ok_or_else(|| format!("unknown constant `{}`", name)),
        Term::App(f, x, _) => {
            let tf = infer(env, ctx, f)?;
            match whnf(env, &tf) {
                Term::Pi(_, a, b) => {
                    check(env, ctx, x, &a)?;
                    Ok(b.open(x))
                }
                other => Err(format!(
                    "applying non-function: {} : {}",
                    show(f),
                    show(&other)
                )),
            }
        }
        Term::Lam(n, a, body) => {
            infer_sort(env, ctx, a)?;
            ctx.push((**a).clone());
            let tb = infer(env, ctx, body);
            ctx.pop();
            let tb = tb?;
            Ok(Term::Pi(n.clone(), a.clone(), Rc::new(tb)))
        }
        Term::Pi(_, a, b) => {
            let i = infer_sort(env, ctx, a)?;
            ctx.push((**a).clone());
            let j = infer_sort(env, ctx, b);
            ctx.pop();
            let j = j?;
            Ok(Term::Sort(i.max(j)))
        }
    }
}

/// `t` の型が Sort であることを要求し、その宇宙を返す。
fn infer_sort(env: &Env, ctx: &mut Vec<Term>, t: &Term) -> Tc<u32> {
    let ty = infer(env, ctx, t)?;
    match whnf(env, &ty) {
        Term::Sort(u) => Ok(u),
        other => Err(format!("expected a type, got {} : {}", show(t), show(&other))),
    }
}

/// `t : want` を検査(累積部分型を許容)。
pub fn check(env: &Env, ctx: &mut Vec<Term>, t: &Term, want: &Term) -> Tc<()> {
    let got = infer(env, ctx, t)?;
    if sub(env, &got, want) {
        Ok(())
    } else {
        Err(format!(
            "type mismatch for {}\n   got:  {}\n   want: {}",
            show(t),
            show(&whnf(env, &got)),
            show(&whnf(env, want))
        ))
    }
}

/// 閉じた項を空コンテキストで型検査。
pub fn infer_closed(env: &Env, t: &Term) -> Tc<Term> {
    infer(env, &mut Vec::new(), t)
}
