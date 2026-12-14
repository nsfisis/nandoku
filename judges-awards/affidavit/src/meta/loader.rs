//! 言語の段階的なロード。
//!
//! 課題・仕様(構文と意味)・実装(コンパイラ)・証明は別物なので、段階を分けて読み込む。
//!
//!   1. prelude(Rust)+ std.lang            … 機械に依存しない道具
//!   2. 課題ファイル(*.task.af、task モードのみ) … 性質 pre / post。言語も機械もまだ存在しない
//!   3. 仕様ファイル(spec.af)               … 構文と意味。RISC 機械はまだ存在しない
//!   4. machine.lang / machine_lemmas.lang / minsky.lang / task.lang … 固定の機械と正準命題
//!   5. 実装・証明・プログラムファイル         … コンパイラ、証明、main、solution
//!
//! 仕様は機械より前に読み込まれるので、機械やコンパイラを参照しようがない。
//! 機械層は再定義禁止のローダで読むので、仕様が機械の名前を先取りしていれば読み込みが失敗する。
//!
//! 段階 5 のファイルは `(import <言語ディレクトリ> <接頭辞>)` で、証明済みの別の言語を
//! 部品として取り込める。取り込んだ言語が定義する名前はすべて `<接頭辞>.` 付きになる
//! (例: `(import "../notary" notary)` → `notary.compiler`、`notary.satisfaction`)。

use crate::kernel::env::Env;
use crate::meta::base_env;
use crate::sexp::{defined_names, load_str, load_user_form, load_user_str, parse, rename, Sexp};
use std::collections::HashSet;

/// ロード済みの言語。
pub struct Loaded {
    pub env: Env,
    /// 課題ファイルが定義した名前
    pub task_names: HashSet<String>,
    /// 仕様ファイルが定義した名前(構文と意味)
    pub spec_names: HashSet<String>,
    /// ユーザーファイル(課題・仕様・実装・証明・プログラム)が定義した名前
    pub user_names: HashSet<String>,
}

/// (名前, 内容)。名前はエラー表示と import の相対パス解決に使う。
pub type File<'a> = (&'a str, &'a str);

/// import の解決: (取り込み元ファイル名, 書かれたディレクトリ) → その言語のファイル群(spec, impl, proof)
pub type Resolver<'r> = &'r dyn Fn(&str, &str) -> Result<Vec<(String, String)>, String>;

/// 読み込むファイル一式。
pub struct Job<'a, 'r> {
    pub task: Option<File<'a>>,
    pub spec: File<'a>,
    pub rest: Vec<File<'a>>,
    pub resolve: Resolver<'r>,
}

fn keys(env: &Env) -> HashSet<String> {
    env.decls.keys().cloned().collect()
}

/// 固定の機械層と正準命題を読み込む(再定義禁止)。
fn load_machine(env: &mut Env) -> Result<(), String> {
    for (name, src) in [
        ("machine.lang", include_str!("../../lang/machine.lang")),
        ("machine_lemmas.lang", include_str!("../../lang/machine_lemmas.lang")),
        ("minsky.lang", include_str!("../../lang/minsky.lang")),
        ("task.lang", include_str!("../../lang/task.lang")),
    ] {
        load_user_str(env, src).map_err(|e| {
            format!("{}: {} (the specification may not define names the machine uses)", name, e)
        })?;
    }
    Ok(())
}

/// `(import <dir> <prefix>)` なら (dir, prefix)。
fn as_import(form: &Sexp) -> Option<Result<(String, String), String>> {
    let Sexp::List(items) = form else { return None };
    if items.first().and_then(Sexp::as_atom) != Some("import") {
        return None;
    }
    let atom = |i: usize| items.get(i).and_then(Sexp::as_atom).map(|s| s.trim_matches('"').to_string());
    Some(match (atom(1), atom(2), items.len()) {
        (Some(d), Some(p), 3) => Ok((d, p)),
        _ => Err("(import <language directory> <prefix>)".into()),
    })
}

/// 証明済みの言語を接頭辞付きで取り込む。
fn load_library(env: &mut Env, files: &[(String, String)], prefix: &str) -> Result<(), String> {
    let mut parsed = Vec::new();
    for (name, src) in files {
        parsed.push((name, parse(src).map_err(|e| format!("{}: {}", name, e))?));
    }
    let names: HashSet<String> = parsed.iter().flat_map(|(_, fs)| fs.iter().flat_map(defined_names)).collect();
    let pre = format!("{}.", prefix);
    for (name, forms) in &parsed {
        for f in forms {
            if as_import(f).is_some() {
                return Err(format!("{}: an imported language may not import again", name));
            }
            load_user_form(env, &rename(f, &names, &pre)).map_err(|e| format!("{} (as {}): {}", name, prefix, e))?;
        }
    }
    Ok(())
}

fn load_rest(env: &mut Env, (name, src): File, resolve: Resolver) -> Result<(), String> {
    for form in parse(src).map_err(|e| format!("{}: {}", name, e))? {
        match as_import(&form) {
            Some(imp) => {
                let (dir, prefix) = imp.map_err(|e| format!("{}: {}", name, e))?;
                let files = resolve(name, &dir).map_err(|e| format!("{}: import {}: {}", name, dir, e))?;
                load_library(env, &files, &prefix)?;
            }
            None => load_user_form(env, &form).map_err(|e| format!("{}: {}", name, e))?,
        }
    }
    Ok(())
}

/// 課題・仕様・機械・残りのファイルを段階的に読み込む。
pub fn load(job: &Job) -> Result<Loaded, String> {
    let mut env = base_env();
    load_str(&mut env, include_str!("../../lang/std.lang")).map_err(|e| format!("std.lang: {}", e))?;
    let before = keys(&env);
    if let Some((name, src)) = job.task {
        load_user_str(&mut env, src).map_err(|e| format!("{}: {}", name, e))?;
    }
    let task_names: HashSet<String> = keys(&env).difference(&before).cloned().collect();
    let before = keys(&env);
    load_user_str(&mut env, job.spec.1).map_err(|e| format!("{}: {}", job.spec.0, e))?;
    let spec_names: HashSet<String> = keys(&env).difference(&before).cloned().collect();
    load_machine(&mut env)?;
    let before_rest = keys(&env);
    for f in &job.rest {
        load_rest(&mut env, *f, job.resolve)?;
    }
    let mut user_names: HashSet<String> = keys(&env).difference(&before_rest).cloned().collect();
    user_names.extend(spec_names.iter().cloned());
    user_names.extend(task_names.iter().cloned());
    Ok(Loaded { env, task_names, spec_names, user_names })
}

/// import を使わない言語の読み込み(課題なし)。
pub fn load_language(spec: File, rest: &[File]) -> Result<Loaded, String> {
    let no_import = |_: &str, d: &str| Err(format!("cannot resolve `{}` here", d));
    load(&Job { task: None, spec, rest: rest.to_vec(), resolve: &no_import })
}
