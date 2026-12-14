//! 簡約と変換判定: whnf(β/δ/ι)、normalize、conv(definitional equality)、sub(累積宇宙)。
//! ι 簡約は再帰子 `<Ind>_rec` をコンストラクタに当てて対応する枝へ。

use super::env::{Decl, Env};
use super::term::{apps, spine, Term};

/// 弱頭正規形。
pub fn whnf(env: &Env, t: &Term) -> Term {
    let mut t = t.clone();
    loop {
        let (head, args) = spine(&t);
        match &head {
            Term::Lam(_, _, body) if !args.is_empty() => {
                let reduced = body.open(&args[0]);
                t = apps(reduced, &args[1..]);
            }
            Term::Const(name) if name == "J" => match try_j(env, &args) {
                Some(next) => t = next,
                None => return apps(head, &args),
            },
            Term::Const(name) => match env.get(name) {
                Some(Decl::Def { body, .. }) => {
                    t = apps(body.clone(), &args);
                }
                Some(Decl::Rec { ind, .. }) => match try_iota(env, name, ind, &args) {
                    Some(next) => t = next,
                    None => return apps(head, &args),
                },
                _ => return apps(head, &args),
            },
            _ => return apps(head, &args),
        }
    }
}

/// ι 簡約を1段試みる。`name` = 再帰子名, `ind` = 対象帰納型。
/// 再帰子の引数レイアウト: [P, minor_0 .. minor_{k-1}, target]。
fn try_iota(env: &Env, recname: &str, ind: &str, args: &[Term]) -> Option<Term> {
    let info = env.ind(ind)?;
    let nmin = info.ctors.len();
    if args.len() < nmin + 2 {
        return None; // 引数不足: スタック
    }
    let motive = &args[0];
    let minors = &args[1..1 + nmin];
    let target = whnf(env, &args[nmin + 1]);
    let extra = &args[nmin + 2..]; // 余剰引数(通常なし)

    let (th, targs) = spine(&target);
    let cname = match &th {
        Term::Const(c) => c,
        _ => return None,
    };
    let cinfo = env.ctor(cname)?;
    if cinfo.ind != ind {
        return None;
    }
    let minor = minors[cinfo.idx].clone();

    // 枝へ渡す引数: データ引数 ++ 各再帰引数への再帰呼び出し
    let mut newargs: Vec<Term> = targs.clone();
    for (j, &is_rec) in cinfo.rec_flags.iter().enumerate() {
        if is_rec {
            let mut call_args = vec![motive.clone()];
            call_args.extend_from_slice(minors);
            call_args.push(targs[j].clone());
            newargs.push(apps(Term::Const(recname.to_string()), &call_args));
        }
    }
    let mut result = apps(minor, &newargs);
    if !extra.is_empty() {
        result = apps(result, extra);
    }
    Some(result)
}

/// J の ι 簡約: `J A a P h b (refl A a) → h`。
/// 引数レイアウト [A, a, P, h, b, e]。`e` が refl に簡約されれば `h`。
fn try_j(env: &Env, args: &[Term]) -> Option<Term> {
    if args.len() < 6 {
        return None;
    }
    let e = whnf(env, &args[5]);
    let (h, _) = spine(&e);
    if let Term::Const(c) = &h {
        if c == "refl" {
            let mut r = args[3].clone();
            if args.len() > 6 {
                r = apps(r, &args[6..]);
            }
            return Some(r);
        }
    }
    None
}

/// 完全正規化(η は行わない)。
pub fn normalize(env: &Env, t: &Term) -> Term {
    let h = whnf(env, t);
    match h {
        Term::App(..) => {
            let (head, args) = spine(&h);
            let head = normalize(env, &head);
            let args: Vec<Term> = args.iter().map(|a| normalize(env, a)).collect();
            apps(head, &args)
        }
        Term::Pi(n, a, b) => Term::Pi(
            n,
            std::rc::Rc::new(normalize(env, &a)),
            std::rc::Rc::new(normalize(env, &b)),
        ),
        Term::Lam(n, a, b) => Term::Lam(
            n,
            std::rc::Rc::new(normalize(env, &a)),
            std::rc::Rc::new(normalize(env, &b)),
        ),
        other => other,
    }
}

/// 変換判定(definitional equality): αβδι 等価か。
pub fn conv(env: &Env, a: &Term, b: &Term) -> bool {
    let a = whnf(env, a);
    let b = whnf(env, b);
    match (&a, &b) {
        (Term::Var(i), Term::Var(j)) => i == j,
        (Term::Sort(i), Term::Sort(j)) => i == j,
        (Term::Const(x), Term::Const(y)) => x == y,
        (Term::App(..), Term::App(..)) => {
            let (hf, af) = spine(&a);
            let (hg, ag) = spine(&b);
            af.len() == ag.len()
                && conv(env, &hf, &hg)
                && af.iter().zip(&ag).all(|(x, y)| conv(env, x, y))
        }
        (Term::Pi(_, a1, b1), Term::Pi(_, a2, b2)) => {
            conv(env, a1, a2) && conv(env, b1, b2)
        }
        (Term::Lam(_, a1, b1), Term::Lam(_, a2, b2)) => {
            conv(env, a1, a2) && conv(env, b1, b2)
        }
        _ => false,
    }
}

/// 部分型(累積宇宙): `a` を `b` の位置で使えるか。
/// Sort(i) ≤ Sort(j) (i≤j)、Pi は引数不変・戻り値共変。
pub fn sub(env: &Env, a: &Term, b: &Term) -> bool {
    let a = whnf(env, a);
    let b = whnf(env, b);
    match (&a, &b) {
        (Term::Sort(i), Term::Sort(j)) => i <= j,
        (Term::Pi(_, a1, b1), Term::Pi(_, a2, b2)) => conv(env, a1, a2) && sub(env, b1, b2),
        _ => conv(env, &a, &b),
    }
}

/// whnf してスパイン分解(便利関数)。
pub fn whnf_spine(env: &Env, t: &Term) -> (Term, Vec<Term>) {
    spine(&whnf(env, t))
}
