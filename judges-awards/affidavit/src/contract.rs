//! 予約語の契約(run の要件)の検査。
//!
//! 仕様ファイル・実装ファイル・プログラムファイルをロードした環境が、次の 6 語をこの型で持つときだけ実行できる。
//!
//! | 語           | 要件                                                                   |
//! |--------------|------------------------------------------------------------------------|
//! | main         | 型 = Src(compiler の定義域)                                           |
//! | spec         | 型 = Nat → Src → List → Obs、仕様ファイルで定義されていること          |
//! | compiler     | 型 = Src → RProg、Src は仕様ファイルで定義された構文であること          |
//! | embed        | 型 = CP → Src                                                         |
//! | satisfaction | 型 = Sat Src compiler spec _(conv で厳密一致)                         |
//! | complete     | 型 = Complete Src embed spec _(conv で厳密一致)                       |
//!
//! 仕様ファイルは機械より前に読み込まれる(meta::loader)ので、spec が機械やコンパイラを
//! 参照していないことは読み込みの順番そのものが保証する。

use crate::kernel::env::Env;
use crate::kernel::reduce::conv;
use crate::kernel::term::{spine, Term};
use std::collections::HashSet;
use std::rc::Rc;

/// 1 語の検査結果。
pub struct Item {
    pub name: &'static str,
    pub ok: bool,
    /// 不合格の理由(合格なら空)
    pub why: String,
}

fn c(name: &str) -> Term {
    Term::Const(name.into())
}
fn arrow(a: Term, b: Term) -> Term {
    // 非依存の Π。本体は束縛変数を参照しないので de Bruijn のずれは生じない。
    Term::Pi("_".into(), Rc::new(a), Rc::new(b))
}
fn item(name: &'static str, r: Result<(), String>) -> Item {
    match r {
        Ok(()) => Item { name, ok: true, why: String::new() },
        Err(why) => Item { name, ok: false, why },
    }
}

/// compiler : Src → RProg の Src。Src は仕様ファイルで定義された構文でなければならない。
fn source_type(env: &Env, spec_names: &HashSet<String>) -> Result<Term, String> {
    let ty = env.type_of_const("compiler").ok_or("`compiler` is not defined")?;
    let Term::Pi(_, dom, cod) = &ty else {
        return Err("`compiler` is not a function".into());
    };
    if !conv(env, cod, &c("RProg")) {
        return Err("`compiler` must return RProg (the fixed RISC machine)".into());
    }
    match spine(dom).0 {
        Term::Const(ref s) if spec_names.contains(s.as_str()) => Ok((**dom).clone()),
        _ => Err("the syntax (the domain of `compiler`) must be defined in the specification file".into()),
    }
}

fn check_typed(env: &Env, name: &str, want: &Term) -> Result<(), String> {
    let ty = env.type_of_const(name).ok_or(format!("`{}` is not defined", name))?;
    if conv(env, &ty, want) {
        Ok(())
    } else {
        Err(format!("`{}` has the wrong type", name))
    }
}

/// 型の頭が `head` で、先頭 3 引数が `a0 a1 a2` と定義的に等しく、引数がちょうど 4 個か。
fn check_canonical(env: &Env, name: &str, head: &str, a: [Term; 3]) -> Result<(), String> {
    let ty = env.type_of_const(name).ok_or(format!("`{}` is not defined", name))?;
    let (h, args) = spine(&ty);
    if !matches!(h, Term::Const(ref x) if x == head) || args.len() != 4 {
        return Err(format!("the type of `{}` must be ({} …)", name, head));
    }
    for (i, want) in a.iter().enumerate() {
        if !conv(env, &args[i], want) {
            return Err(format!("argument {} of ({} …) does not match", i + 1, head));
        }
    }
    Ok(())
}

/// 6 語すべてを検査する。`spec_names` は仕様ファイルが定義した名前。
pub fn check_contract(env: &Env, spec_names: &HashSet<String>) -> Vec<Item> {
    let src = source_type(env, spec_names);
    let with_src = |f: &dyn Fn(Term) -> Result<(), String>| match &src {
        Ok(s) => f(s.clone()),
        Err(e) => Err(e.clone()),
    };
    vec![
        item("main", with_src(&|s| check_typed(env, "main", &s))),
        item("spec", with_src(&|s| {
            check_typed(env, "spec", &arrow(c("Nat"), arrow(s, arrow(c("List"), c("Obs")))))?;
            if spec_names.contains("spec") {
                Ok(())
            } else {
                Err("`spec` must be defined in the specification file, before the machine exists".into())
            }
        })),
        item("compiler", src.clone().map(|_| ())),
        item("embed", with_src(&|s| check_typed(env, "embed", &arrow(c("CP"), s)))),
        item("satisfaction", with_src(&|s| check_canonical(env, "satisfaction", "Sat", [s, c("compiler"), c("spec")]))),
        item("complete", with_src(&|s| check_canonical(env, "complete", "Complete", [s, c("embed"), c("spec")]))),
    ]
}

/// 課題の予約語(task モード)。`task_names` は課題ファイルが定義した名前。
///
/// | 語       | 要件                                                          |
/// |----------|---------------------------------------------------------------|
/// | task     | 型 = List → Obs → Type0(問題そのものの命題)、課題ファイルで定義 |
/// | solution | 型 = Solves Src spec main task _(conv で厳密一致)             |
pub fn check_task(env: &Env, spec_names: &HashSet<String>, task_names: &HashSet<String>) -> Vec<Item> {
    let task = check_typed(env, "task", &arrow(c("List"), arrow(c("Obs"), Term::Sort(0)))).and_then(|_| {
        if task_names.contains("task") {
            Ok(())
        } else {
            Err("`task` must be defined in the task file".into())
        }
    });
    let solution = source_type(env, spec_names).and_then(|s| {
        let ty = env.type_of_const("solution").ok_or("`solution` is not defined")?;
        let (h, args) = spine(&ty);
        if !matches!(h, Term::Const(ref x) if x == "Solves") || args.len() != 5 {
            return Err("the type of `solution` must be (Solves …)".into());
        }
        for (i, want) in [s, c("spec"), c("main"), c("task")].iter().enumerate() {
            if !conv(env, &args[i], want) {
                return Err(format!("argument {} of (Solves …) does not match", i + 1));
            }
        }
        Ok(())
    });
    vec![item("task", task), item("solution", solution)]
}

/// 言語の証明とプログラムの証明を合わせた、実機上の定理を組み立てて型検査する。
///
///   machine_solves Src compiler spec steps main task fuel satisfaction solution
///     : ∀ 入力. task 入力 (実機を steps (fuel 入力) main 入力 歩走らせた観測)
///
/// 契約と課題の検査がすべて通っていることが前提。返り値は定理の型。
pub fn machine_theorem(env: &Env) -> Result<Term, String> {
    let arg = |name: &str, head: &str, i: usize| -> Result<Term, String> {
        let ty = env.type_of_const(name).ok_or(format!("`{}` is not defined", name))?;
        let (h, args) = spine(&ty);
        match (h, args.get(i)) {
            (Term::Const(ref x), Some(a)) if x == head => Ok(a.clone()),
            _ => Err(format!("the type of `{}` must be ({} …)", name, head)),
        }
    };
    let t = crate::kernel::term::apps(
        c("machine_solves"),
        &[
            arg("solution", "Solves", 0)?,
            c("compiler"),
            c("spec"),
            arg("satisfaction", "Sat", 3)?,
            c("main"),
            c("task"),
            arg("solution", "Solves", 4)?,
            c("satisfaction"),
            c("solution"),
        ],
    );
    crate::kernel::check::infer_closed(env, &t)
}
