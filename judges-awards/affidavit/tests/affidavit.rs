//! Affidavit の end-to-end テスト。
//!
//! - Notary の 6 契約がすべて成り立ち、各例が実機 VM で期待どおりに動く
//! - 間違ったコンパイラ(bad_compiler.impl.af)・公理・再定義・機械を参照する spec はすべて拒否される
//! - カーネルで直接評価した spec と、コンパイル結果の実機実行が一致する

use affidavit::contract::check_contract;
use affidavit::kernel::env::Env;
use affidavit::kernel::nterm::{napp, nconst, NTerm};
use affidavit::kernel::reduce::normalize;
use affidavit::kernel::term::{show, spine, Term};
use affidavit::meta::loader::load_language;
use affidavit::reflect::{nat_to_u64, reflect_rprog};
use affidavit::reg::{Halt, Vm};
use std::collections::HashSet;

const SPEC: &str = include_str!("../lang/notary/spec.af");
const IMPL: &str = include_str!("../lang/notary/impl.af");
const PROOF: &str = include_str!("../lang/notary/proof.af");

/// 仕様 → 機械 → 残りのファイル の順にロードする。
fn env_with(spec: &str, rest: &[&str]) -> (Env, HashSet<String>) {
    let rest: Vec<(&str, &str)> = rest.iter().map(|s| ("file", *s)).collect();
    let l = load_language(("spec", spec), &rest).expect("files must load");
    (l.env, l.spec_names)
}

fn load_err(spec: &str, rest: &[&str]) -> String {
    let rest: Vec<(&str, &str)> = rest.iter().map(|s| ("file", *s)).collect();
    match load_language(("spec", spec), &rest) {
        Ok(_) => panic!("must be rejected"),
        Err(e) => e,
    }
}

/// (compiler main) を実機 VM で走らせ、出力バイトを返す。
fn run(prog: &str, input: &[u8]) -> String {
    let (env, spec_names) = env_with(SPEC, &[IMPL, PROOF, prog]);
    let items = check_contract(&env, &spec_names);
    for it in &items {
        assert!(it.ok, "contract `{}` failed: {}", it.name, it.why);
    }
    let rp = normalize(&env, &napp(nconst("compiler"), nconst("main")).lower());
    let code = reflect_rprog(&env, &rp).expect("RProg");
    let mut vm = Vm::new(input.iter().map(|&b| b as i64).collect());
    assert_eq!(vm.run(&code, 100_000_000), Halt::Hlt);
    String::from_utf8(vm.output.iter().map(|&w| w as u8).collect()).unwrap()
}

#[test]
fn notary_satisfies_all_six_contracts() {
    let (env, spec_names) = env_with(SPEC, &[IMPL, PROOF, include_str!("../examples/hello.prog.af")]);
    for it in check_contract(&env, &spec_names) {
        assert!(it.ok, "`{}`: {}", it.name, it.why);
    }
}

#[test]
fn hello() {
    assert_eq!(run(include_str!("../examples/hello.prog.af"), b""), "Hello, world!\n");
}

#[test]
fn fizzbuzz() {
    let want: String = (1..=100)
        .map(|i| match (i % 3, i % 5) {
            (0, 0) => "FizzBuzz\n".to_string(),
            (0, _) => "Fizz\n".to_string(),
            (_, 0) => "Buzz\n".to_string(),
            _ => format!("{}\n", i),
        })
        .collect();
    assert_eq!(run(include_str!("../examples/fizzbuzz.prog.af"), b""), want);
}

#[test]
fn digitsum() {
    let p = include_str!("../examples/digitsum.prog.af");
    for (i, o) in [("27", "9\n"), ("99", "18\n"), ("00", "0\n"), ("19", "10\n")] {
        assert_eq!(run(p, i.as_bytes()), o, "input {i}");
    }
}

#[test]
fn reverse_and_cat() {
    assert_eq!(run(include_str!("../examples/reverse.prog.af"), b"stressed"), "desserts");
    assert_eq!(run(include_str!("../examples/cat.prog.af"), b"notarized\n"), "notarized\n");
}

#[test]
fn primes() {
    let want: String = (2..=100u32)
        .filter(|n| (2..*n).all(|d| n % d != 0))
        .map(|n| format!("{}\n", n))
        .collect();
    assert_eq!(run(include_str!("../examples/primes.prog.af"), b""), want);
}

#[test]
fn brainfuck_interpreter() {
    let bf = b"++++++++[>++++[>++>+++>+++>+<<<<-]>+>+>->>+[<]<-]>>.>---.+++++++..+++.>>.<-.<.+++.------.--------.>>+.>++.!";
    assert_eq!(run(include_str!("../examples/bf.prog.af"), bf), "Hello World!\n");
    assert_eq!(run(include_str!("../examples/bf.prog.af"), b",[.,]!echo"), "echo");
}

/// ★ 間違ったコンパイラ: 仕様は正しいまま、実装のコンパイラだけが引き算を足し算へ翻訳する。証明は同じでも、カーネルが拒否する。
#[test]
fn bad_compiler_is_rejected() {
    let err = load_err(SPEC, &[include_str!("../examples/bad_compiler.impl.af"), PROOF]);
    assert!(err.contains("exec_op"), "{err}");
}

/// ★ 抜け道 1: 証明の代わりに公理を置く。
#[test]
fn axioms_are_rejected() {
    let err = load_err(SPEC, &["(axiom lie (Eq Nat O (S O)))"]);
    assert!(err.contains("axiom `lie`"), "{err}");
    let err = load_err("(axiom lie (Eq Nat O (S O)))", &[]);
    assert!(err.contains("axiom `lie`"), "{err}");
}

/// 宇宙レベルの溢れ: Sort(u32::MAX) の型が Sort0 に戻ってはならない。
#[test]
fn universe_levels_do_not_wrap() {
    let err = load_err(SPEC, &["(def big (Sort 0) (Sort 4294967295))"]);
    assert!(err.contains("no successor"), "{err}");
}

/// ★ 抜け道 2: 正準命題や機械を定義し直す。
#[test]
fn redefinitions_are_rejected() {
    // 実装ファイルで機械・命題・仕様を定義し直す
    for src in ["(def Sat Nat O)", "(def run Nat O)", "(inductive RI 0 (RNop))", "(inductive Fresh 0 (RHlt))", "(def spec Nat O)"] {
        let err = load_err(SPEC, &[src]);
        assert!(err.contains("already defined"), "{src}: {err}");
    }
    // 仕様ファイルで機械の名前を先取りする(機械の読み込みが失敗する)
    let err = load_err("(def run Nat O)", &[]);
    assert!(err.contains("already defined") && err.contains("machine"), "{err}");
}

/// ★ 抜け道 3: 言語の意味を「コンパイル結果を RISC で走らせたもの」と定義する。
///   仕様ファイルは機械より前に読み込まれるので、機械の名前はまだ存在せず、読み込みが失敗する。
#[test]
fn spec_cannot_mention_the_machine() {
    let spec = "
      (inductive Cheat 0 (cheat))
      (def spec (-> Nat (-> Cheat (-> List Obs)))
        (lambda ((n Nat) (p Cheat) (inp List)) (robs (run n (rcons RHlt rnil) (rinit_in inp)))))";
    let err = load_err(spec, &[]);
    assert!(err.contains("robs") || err.contains("run") || err.contains("RHlt"), "{err}");
}

/// ★ 抜け道 4: spec を仕様ファイルではなく実装ファイルに書く。契約違反。
#[test]
fn spec_outside_the_specification_is_rejected() {
    let impl_src = "
      (def compiler (-> Pg RProg) (lambda (p Pg) (rcons RHlt rnil)))";
    let spec_file = SPEC.replace("(def spec ", "(def spec_orig ");
    let (env, spec_names) = env_with(&spec_file, &[impl_src,
        "(def spec (-> Nat (-> Pg (-> List Obs))) (lambda ((n Nat) (p Pg) (inp List)) (robs (run n (compiler p) (rinit_in inp)))))"]);
    let items = check_contract(&env, &spec_names);
    let spec = items.iter().find(|i| i.name == "spec").unwrap();
    assert!(!spec.ok && spec.why.contains("specification file"), "{}", spec.why);
}

fn nat(n: u64) -> NTerm {
    (0..n).fold(nconst("O"), |t, _| napp(nconst("S"), t))
}
fn list(xs: &[u64]) -> NTerm {
    xs.iter().rev().fold(nconst("nil"), |t, &x| napp(napp(nconst("cons"), nat(x)), t))
}
fn list_value(env: &Env, t: &Term) -> Vec<u64> {
    let mut out = Vec::new();
    let mut t = normalize(env, t);
    loop {
        let (h, args) = spine(&t);
        match h {
            Term::Const(c) if c == "nil" => return out,
            Term::Const(c) if c == "cons" => {
                out.push(nat_to_u64(env, &args[0]).expect("Nat"));
                t = args[1].clone();
            }
            _ => panic!("not a list: {}", show(&t)),
        }
    }
}

/// ★ カーネルで直接評価した意味(spec)と、実機 VM の実行が一致する。
#[test]
fn spec_agrees_with_the_machine() {
    let (env, _) = env_with(SPEC, &[IMPL, PROOF, include_str!("../examples/digitsum.prog.af")]);
    // spec 8 main "27" = obs [10, 57] true(出力テープは新しい順)
    let spec = napp(napp(napp(nconst("spec"), nat(8)), nconst("main")), list(&[50, 55]));
    let out = list_value(&env, &napp(nconst("oOut"), spec.clone()).lower());
    assert_eq!(out, vec![10, 57]);
    // steps 8 main "27" ≥ 8(進行)
    let steps = napp(napp(napp(nconst("steps"), nat(8)), nconst("main")), list(&[50, 55]));
    assert!(nat_to_u64(&env, &steps.lower()).unwrap() >= 8);
}

// ---------------------------------------------------------------------------
// Codicil: Notary を取り込み、その証明を引用して自分の証明を組み立てる
// ---------------------------------------------------------------------------

use affidavit::contract::{check_task, machine_theorem};
use affidavit::meta::loader::{load, Job, Loaded};

const NOTARY: [&str; 3] = [SPEC, IMPL, PROOF];

/// `(import "../notary" notary)` の解決(テストでは埋め込んだ Notary を返す)。
fn resolve(_from: &str, dir: &str) -> Result<Vec<(String, String)>, String> {
    assert_eq!(dir, "../notary");
    Ok(["spec.af", "impl.af", "proof.af"].iter().zip(NOTARY).map(|(n, s)| (n.to_string(), s.to_string())).collect())
}

fn load_job(task: Option<&str>, lang: [&str; 3], prog: &str) -> Result<Loaded, String> {
    load(&Job {
        task: task.map(|t| ("task", t)),
        spec: ("spec", lang[0]),
        rest: vec![("impl", lang[1]), ("proof", lang[2]), ("program", prog)],
        resolve: &resolve,
    })
}

const CODICIL: [&str; 3] = [
    include_str!("../lang/codicil/spec.af"),
    include_str!("../lang/codicil/impl.af"),
    include_str!("../lang/codicil/proof.af"),
];

#[test]
fn codicil_is_proven_on_top_of_notary() {
    let l = load_job(None, CODICIL, include_str!("../examples/primes.codicil.af")).expect("loads");
    for it in check_contract(&l.env, &l.spec_names) {
        assert!(it.ok, "`{}`: {}", it.name, it.why);
    }
    // Notary の証明は接頭辞付きで取り込まれている
    assert!(l.env.get("notary.satisfaction").is_some());
    let rp = normalize(&l.env, &napp(nconst("compiler"), nconst("main")).lower());
    let code = reflect_rprog(&l.env, &rp).expect("RProg");
    let mut vm = Vm::new(vec![]);
    assert_eq!(vm.run(&code, 100_000_000), Halt::Hlt);
    let out = String::from_utf8(vm.output.iter().map(|&w| w as u8).collect()).unwrap();
    let want: String = (2..=100u32).filter(|n| (2..*n).all(|d| n % d != 0)).map(|n| format!("{}\n", n)).collect();
    assert_eq!(out, want);
}

// ---------------------------------------------------------------------------
// task: テストケースではなく、性質の証明
// ---------------------------------------------------------------------------

fn solve(task: &str, lang: [&str; 3], sol: &str) -> Result<(), String> {
    let l = load_job(Some(task), lang, sol)?;
    for it in check_contract(&l.env, &l.spec_names).iter().chain(check_task(&l.env, &l.spec_names, &l.task_names).iter()) {
        if !it.ok {
            return Err(format!("{}: {}", it.name, it.why));
        }
    }
    machine_theorem(&l.env).map(|_| ())
}

#[test]
fn tasks_are_solved_for_every_input() {
    let echo = include_str!("../tasks/echo.task.af");
    solve(echo, NOTARY, include_str!("../tasks/echo.notary.af")).expect("echo");
    solve(include_str!("../tasks/sum.task.af"), NOTARY, include_str!("../tasks/sum.notary.af")).expect("sum");
    // 同じ課題を別の言語で
    solve(echo, CODICIL, include_str!("../tasks/echo.codicil.af")).expect("echo in Codicil");
    // 入力のない課題: 証明はカーネルの計算そのもの
    solve(include_str!("../tasks/fizzbuzz.task.af"), NOTARY, include_str!("../tasks/fizzbuzz.notary.af")).expect("fizzbuzz");
    // 入力で与えた n まで: すべての n について
    solve(include_str!("../tasks/fizzbuzz_n.task.af"), CODICIL, include_str!("../tasks/fizzbuzz_n.codicil.af")).expect("fizzbuzz_n");
    // ソート: 正解の出力ではなく性質(止まる・昇順・各値の個数が同じ)
    solve(include_str!("../tasks/sort.task.af"), CODICIL, include_str!("../tasks/sort.codicil.af")).expect("sort");
}

/// ★ テストケースのハック: 短い入力なら echo と同じ出力。だが全入力についての証明は通らない。
#[test]
fn test_case_hacks_are_rejected() {
    let err = solve(include_str!("../tasks/echo.task.af"), NOTARY, include_str!("../tasks/echo_hack.notary.af")).unwrap_err();
    assert!(err.contains("echo_loop"), "{err}");
}

/// ★ 課題の性質を解答側で書き換えることはできない(課題ファイルが先に読み込まれる)。
#[test]
fn solutions_cannot_redefine_the_task() {
    let sol = "(def task (-> List (-> Obs Type0)) (lambda ((i List) (o Obs)) Unit))";
    let err = solve(include_str!("../tasks/echo.task.af"), NOTARY, sol).unwrap_err();
    assert!(err.contains("already defined"), "{err}");
}
