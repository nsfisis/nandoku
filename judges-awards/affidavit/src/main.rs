//! affidavit CLI。
//!
//!   affidavit <language> <program.prog.af>          契約を検査し、(compiler main) を VM で実行
//!   affidavit verify <language> [files...]          契約を検査して報告(実行しない)
//!   affidavit task <task.task.af> <language> <solution.af>
//!                                                   課題の性質を満たすことの証明を検査する
//!
//! <language> は言語ディレクトリ(spec.af, impl.af, proof.af を含む)か、ファイルの並び。
//! 最初のファイルは仕様(構文と意味)で、RISC 機械より前に読み込まれる。

use affidavit::contract::{check_contract, check_task, machine_theorem, Item};
use affidavit::kernel::env::Env;
use affidavit::kernel::nterm::{napp, nconst};
use affidavit::kernel::reduce::normalize;
use affidavit::meta::loader::{load, Job, Loaded};
use affidavit::reflect::reflect_rprog;
use affidavit::reg::{Halt, Vm};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::process::ExitCode;

/// VM の最大ステップ数
const FUEL: u64 = 1_000_000_000;

/// 言語ディレクトリを構成するファイル(この順に読み込む)
const LANGUAGE_FILES: [&str; 3] = ["spec.af", "impl.af", "proof.af"];

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        None | Some("help") | Some("--help") | Some("-h") => {
            help();
            ExitCode::SUCCESS
        }
        Some("verify") => verify(&args[1..]),
        Some("task") => task(&args[1..]),
        Some("eval") => eval(&args[1..]),
        _ => run(&args),
    }
}

fn help() {
    println!("affidavit — no program runs until its language and its solution are proven correct.");
    println!();
    println!("  affidavit <language> <program.prog.af>");
    println!("      <language> is a directory holding spec.af (syntax and meaning), impl.af");
    println!("      (compiler) and proof.af (the proofs), or those files in order.");
    println!("      spec.af is loaded before the RISC machine exists. Every definition is");
    println!("      type-checked, the six reserved words are checked, and (compiler main) runs");
    println!("      on the machine. stdin bytes -> input tape, output tape -> stdout.");
    println!("      e.g. affidavit lang/notary examples/hello.prog.af");
    println!();
    println!("  affidavit verify <language> [files...]");
    println!("      check the files and report each reserved word.");
    println!();
    println!("  affidavit task <task.task.af> <language> <solution.af>");
    println!("      the task file states the problem itself as a proposition");
    println!("      `task : List -> Obs -> Type0` and is loaded before any language exists.");
    println!("      The solution holds main, a fuel, and a proof `solution` that for EVERY");
    println!("      input, the observation of main after that fuel satisfies task.");
    println!("      No test cases. With the language's own proof, this carries to the machine.");
    println!("      e.g. affidavit task tasks/echo.task.af lang/notary tasks/echo.notary.af");
}

/// 引数を読み込むファイルの並びへ展開する(ディレクトリ → spec.af impl.af proof.af)。
fn expand(args: &[String]) -> Vec<PathBuf> {
    let mut out = Vec::new();
    for a in args {
        let p = PathBuf::from(a);
        if p.is_dir() {
            out.extend(LANGUAGE_FILES.iter().map(|f| p.join(f)));
        } else {
            out.push(p);
        }
    }
    out
}

fn read(p: &Path) -> Result<String, String> {
    std::fs::read_to_string(p).map_err(|e| format!("read {}: {}", p.display(), e))
}

/// `(import <dir> …)` の解決: 取り込み元ファイルのディレクトリからの相対パス。
fn resolve(from: &str, dir: &str) -> Result<Vec<(String, String)>, String> {
    let base = Path::new(from).parent().unwrap_or(Path::new("."));
    let d = base.join(dir);
    LANGUAGE_FILES
        .iter()
        .map(|f| {
            let p = d.join(f);
            Ok((p.display().to_string(), read(&p)?))
        })
        .collect()
}

/// 課題(任意)→ 仕様 → 機械 → 実装・証明・プログラムの順にロードする。
fn load_files(task: Option<&Path>, files: &[PathBuf]) -> Result<Loaded, String> {
    let task_src = match task {
        Some(t) => Some((t.display().to_string(), read(t)?)),
        None => None,
    };
    let mut named = Vec::new();
    for f in files {
        named.push((f.display().to_string(), read(f)?));
    }
    let refs: Vec<(&str, &str)> = named.iter().map(|(n, s)| (n.as_str(), s.as_str())).collect();
    let Some((spec, rest)) = refs.split_first() else {
        return Err("no files given".into());
    };
    load(&Job {
        task: task_src.as_ref().map(|(n, s)| (n.as_str(), s.as_str())),
        spec: *spec,
        rest: rest.to_vec(),
        resolve: &resolve,
    })
}

/// カーネルのエラーは項をまるごと含み数 KB になる。各行を切り詰めて示す
/// (AFFIDAVIT_FULL_ERRORS=1 で全文)。
fn brief(e: &str) -> String {
    const MAX: usize = 160;
    if std::env::var_os("AFFIDAVIT_FULL_ERRORS").is_some() {
        return e.to_string();
    }
    let mut cut = false;
    let lines: Vec<String> = e
        .lines()
        .map(|l| {
            if l.chars().count() <= MAX {
                l.to_string()
            } else {
                cut = true;
                l.chars().take(MAX).collect::<String>() + " …"
            }
        })
        .collect();
    let mut out = lines.join("\n");
    if cut {
        out.push_str("\n(terms truncated; set AFFIDAVIT_FULL_ERRORS=1 for the full message)");
    }
    out
}

fn report(items: &[Item]) {
    let note = |n: &str| match n {
        "main" => "the program, written in your language",
        "spec" => "the meaning of your language (Nat -> Src -> List -> Obs), from the specification file",
        "compiler" => "your syntax -> RProg (the fixed RISC machine)",
        "embed" => "the fixed Minsky machine CP -> your language",
        "satisfaction" => "proof of Sat Src compiler spec _",
        "complete" => "proof of Complete Src embed spec _",
        "task" => "the problem itself, a proposition (List -> Obs -> Type0), from the task file",
        _ => "proof of Solves Src spec main task _: for every input, task holds",
    };
    for it in items {
        println!("  {} {:<12} {}", if it.ok { "✓" } else { "✗" }, it.name, note(it.name));
        if !it.ok {
            println!("                   {}", it.why);
        }
    }
}

fn run(args: &[String]) -> ExitCode {
    let l = match load_files(None, &expand(args)) {
        Ok(x) => x,
        Err(e) => {
            eprintln!("REJECTED: a proof failed the kernel check. main was not run.");
            eprintln!("{}", brief(&e));
            return ExitCode::FAILURE;
        }
    };
    let items = check_contract(&l.env, &l.spec_names);
    if items.iter().any(|it| !it.ok) {
        eprintln!("REJECTED: the reserved words are not in order. main was not run.");
        for it in items.iter().filter(|it| !it.ok) {
            eprintln!("  ✗ {}: {}", it.name, it.why);
        }
        return ExitCode::FAILURE;
    }
    execute(&l.env)
}

/// (compiler main) を RProg 値へ正規化し、実機 VM で走らせる。
fn execute(env: &Env) -> ExitCode {
    let rprog = normalize(env, &napp(nconst("compiler"), nconst("main")).lower());
    let machine_code = match reflect_rprog(env, &rprog) {
        Ok(m) => m,
        Err(e) => {
            eprintln!("REFUSED: {}", e);
            return ExitCode::FAILURE;
        }
    };
    let mut input = Vec::new();
    let _ = std::io::stdin().read_to_end(&mut input);
    let mut vm = Vm::new(input.iter().map(|&b| b as i64).collect());
    let halt = vm.run(&machine_code, FUEL);
    let bytes: Vec<u8> = vm.output.iter().map(|&w| w as u8).collect();
    let mut stdout = std::io::stdout().lock();
    let _ = stdout.write_all(&bytes).and_then(|_| stdout.flush());
    match halt {
        Halt::Hlt => ExitCode::SUCCESS,
        Halt::OutOfFuel => {
            eprintln!("(stopped after {} steps without halting; the output so far is a prefix of the specified output)", FUEL);
            ExitCode::FAILURE
        }
        Halt::Overflow => {
            eprintln!("(stopped: a value would exceed 2^63, outside what this machine can represent; the output so far is a prefix of the specified output)");
            ExitCode::FAILURE
        }
    }
}

/// ユーザーファイルで証明された定理(型の結論が Eq のもの)の名前。
fn theorems(l: &Loaded) -> Vec<String> {
    use affidavit::kernel::term::{spine, Term};
    let mut thms: Vec<String> = l
        .user_names
        .iter()
        .filter(|k| {
            l.env.type_of_const(k).is_some_and(|ty| {
                let mut t = ty;
                while let Term::Pi(_, _, b) = t {
                    t = (*b).clone();
                }
                matches!(spine(&t).0, Term::Const(ref c) if c == "Eq")
            })
        })
        .cloned()
        .collect();
    thms.sort();
    thms
}

fn verify(args: &[String]) -> ExitCode {
    if args.is_empty() {
        eprintln!("usage: affidavit verify <language> [files...]");
        return ExitCode::FAILURE;
    }
    let l = match load_files(None, &expand(args)) {
        Ok(x) => x,
        Err(e) => {
            eprintln!("✗ REJECTED (a proof failed the kernel check): {}", brief(&e));
            return ExitCode::FAILURE;
        }
    };
    println!("✓ loaded: the kernel type-checked every definition (every proof in these files is valid)");
    println!("reserved words:");
    let items = check_contract(&l.env, &l.spec_names);
    report(&items);
    let ok = items.iter().all(|it| it.ok);
    println!("  -> {}", if ok { "may run" } else { "may NOT run" });
    let thms = theorems(&l);
    println!("checked theorems ({}): {}", thms.len(), thms.join(", "));
    if ok { ExitCode::SUCCESS } else { ExitCode::FAILURE }
}

fn task(args: &[String]) -> ExitCode {
    if args.len() < 3 {
        eprintln!("usage: affidavit task <task.task.af> <language> <solution.af>");
        return ExitCode::FAILURE;
    }
    let l = match load_files(Some(Path::new(&args[0])), &expand(&args[1..])) {
        Ok(x) => x,
        Err(e) => {
            eprintln!("✗ REJECTED (a proof failed the kernel check): {}", brief(&e));
            return ExitCode::FAILURE;
        }
    };
    println!("✓ loaded: the kernel type-checked every definition (every proof in these files is valid)");
    println!("the language:");
    let lang = check_contract(&l.env, &l.spec_names);
    report(&lang);
    println!("the solution:");
    let prog = check_task(&l.env, &l.spec_names, &l.task_names);
    report(&prog);
    if lang.iter().chain(prog.iter()).any(|it| !it.ok) {
        println!("  -> NOT SOLVED");
        return ExitCode::FAILURE;
    }
    match machine_theorem(&l.env) {
        Ok(_) => {
            println!("  ✓ machine_solves checked: for EVERY input, the observation of (compiler main)");
            println!("    on the RISC machine after steps (fuel input) main input steps satisfies task.");
            println!("  -> SOLVED ({})", args[0]);
            ExitCode::SUCCESS
        }
        Err(e) => {
            println!("  ✗ machine_solves: {}", e);
            println!("  -> NOT SOLVED");
            ExitCode::FAILURE
        }
    }
}

/// 開発用: ファイルを読み込み、項を正規化して表示する(契約は検査しない)。
///   affidavit eval <language> [files...] -- '<term>'
fn eval(args: &[String]) -> ExitCode {
    let Some(sep) = args.iter().position(|a| a == "--") else {
        eprintln!("usage: affidavit eval <files...> -- '<term>'");
        return ExitCode::FAILURE;
    };
    let l = match load_files(None, &expand(&args[..sep])) {
        Ok(x) => x,
        Err(e) => {
            eprintln!("✗ {}", e);
            return ExitCode::FAILURE;
        }
    };
    for src in &args[sep + 1..] {
        let t = affidavit::sexp::parse(src)
            .and_then(|f| f.first().cloned().ok_or("empty term".to_string()))
            .and_then(|s| affidavit::sexp::read_term(&s));
        match t {
            Ok(t) => println!("{}", affidavit::kernel::term::show(&normalize(&l.env, &t.lower()))),
            Err(e) => eprintln!("✗ {}", e),
        }
    }
    ExitCode::SUCCESS
}
