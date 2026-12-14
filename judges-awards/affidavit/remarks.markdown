# Affidavit

## 1. A golf judge only sees test cases

At a code golf contest, the judge runs every entry on a few test cases, and the shortest entry that passes wins. So the best entry does exactly what the test cases require and nothing more: it hard-codes the expected outputs, handles only the input lengths the judge happens to use, and stops after the last byte the tests look at. None of this is cheating. It is what the rules reward, because the only question the judge can ask is *did these cases pass?*

## 2. The other loophole: bring your own language

Golfers also choose their language, and golfing languages are built for the job: a task that comes up often becomes a one-character builtin. What such a language means is decided by its implementation, bugs included. There is no definition to check a program against, only the interpreter's behaviour.

## 3. What a judge really wants to know

Two things, neither of which a test case can answer.

- **About the program:** does it solve the task *for every input*? "Sort the input" means: for every input, the output is in ascending order and contains the same values, each as many times. Test cases only sample that sentence.
- **About the language:** is the meaning of its programs actually defined, and does the machine code that really runs do what that definition says?

## 4. What Affidavit is

Affidavit is a system that asks for both of these as proofs, checks them with a small proof kernel, and only then runs the program. It has no built-in programming language: you bring the language too.

An affidavit is a statement sworn before a notary. Here nothing runs until it has sworn, in a form the kernel can check, that it does what it claims: the language swears to its compiler, the solution swears to the task.

**For a language, you provide:**

- its syntax and its meaning (the specification), written as an interpreter;
- a compiler to a fixed 14-instruction RISC machine;
- a proof that the compiled code behaves as the specification says: the same output, and halting at the same point;
- a proof that the language is Turing complete (it can simulate every two-counter Minsky machine).

**For a task, the task author provides a proposition about input and output.** Sorting, for example, is stated as what sorting is, with no reference answer:

```lisp
; tasks/sort.task.af
(def task (-> List (-> Obs Type0))
  (lambda ((inp List) (o Obs))
    (-> (Eq Bool (bytes inp) true)                               ; for every input of bytes 1..255,
      (both (Eq Bool (oHalted o) true)                          ; the program halts,
        (both (Eq Bool (sorted (rev (oOut o))) true)            ; its output is ascending,
              (forall (x Nat) (Eq Nat (count x (rev (oOut o))) (count x inp))))))))  ; each value as often as in the input
```

The byte 0 is left out only because the machine reads 0 at the end of input, so a 0 inside the input could not be told apart from its end. `rev` is there because the observed output tape keeps the newest value first.

**A solution is a program together with a proof** that the proposition holds for every input.

**Affidavit then:**

1. loads everything in a fixed order: the task, then the language's specification, then the fixed machine, then the compiler and its proofs, then the solution. Nothing may refer to what comes later, so for instance the specification cannot mention the machine or the compiler;
2. type-checks every proof, and checks that the required names (`spec`, `compiler`, `satisfaction`, `complete`, `solution`, …) have exactly the types of the fixed propositions. Axioms and redefinitions are rejected;
3. combines the language's proof with the solution's proof into the statement that matters: the compiled program, running on the machine, satisfies the task;
4. runs the compiled program on the VM if everything checks, and runs nothing otherwise.

**What is bundled:**

- two languages:
  - **Notary**, with `goto`, compiled to RISC;
  - **Codicil**, with `when` and `while`, which is translated into Notary and proves its own correctness from Notary's;
- five tasks with solutions: echo, sum, FizzBuzz, FizzBuzz up to an input `n` (proved for every `n` by induction over the loop), and the sort above (a counting sort in Codicil, about 20 lines of program and 1,000 lines of proof);
- two programs that are rejected:
  - `tasks/echo_hack.notary.af` copies only the first eight bytes. It passes `hello`, `abc` and the empty input, but on `hello world!` it prints `hello wo`, so the task is simply false for it and no proof of any kind can exist. It comes with the correct solution's proof copied word for word, and the kernel finds that the loop invariant does not hold for it;
  - `examples/bad_compiler.impl.af` is Notary's compiler with one word changed, so subtraction is compiled to addition, and it comes with Notary's unchanged proof. The kernel finds the false lemma and runs nothing.

```sh
affidavit task tasks/sort.task.af lang/codicil tasks/sort.codicil.af      # SOLVED, for every input
affidavit task tasks/echo.task.af lang/notary  tasks/echo_hack.notary.af  # REJECTED
printf 27 | affidavit lang/notary/spec.af examples/bad_compiler.impl.af lang/notary/proof.af examples/digitsum.prog.af  # REJECTED
```

## What writing in Affidavit is like

The program is the easy part. Echo in Notary is five statements; its proof is about forty more lines. The counting sort is about 20 lines of Codicil; the proof that it sorts is about 1,000 lines of kernel terms, written without tactics, holes or automation, in a lambda calculus where every rewrite is spelled out by hand as a chain of `cong` and `trans`, both built from `J`. Notary's compiler is about 70 lines, and the proof that it is correct is over 1,400. Every one of those lines is re-checked each time you run hello world.

A rejected proof is answered with the two kernel terms that failed to match, in de Bruijn indices. That is the whole error message.

## Quick start

The supplied Dockerfile builds the reference implementation and installs `affidavit` as its entrypoint.

```sh
docker build -t affidavit .
docker run -i --rm affidavit lang/notary examples/hello.prog.af < /dev/null
docker run -i --rm affidavit lang/codicil examples/fizzbuzz.codicil.af < /dev/null
docker run -i --rm affidavit task tasks/echo.task.af lang/notary tasks/echo.notary.af
```

On Ubuntu 24.04, install a current stable Rust toolchain, then:

```sh
curl --proto '=https' -sSf https://sh.rustup.rs | sh -s -- -y && . "$HOME/.cargo/env"
cargo build --release
target/release/affidavit lang/notary examples/hello.prog.af < /dev/null
```

| command | what it does |
|---|---|
| `affidavit <language> <program>` | check the language's proofs, compile `main`, run it on the RISC VM |
| `affidavit verify <language> [files…]` | check and report each reserved word, without running |
| `affidavit task <task> <language> <solution>` | check the language's proofs, the solution's proof, and the derived machine-level theorem |

`<language>` is a directory containing `spec.af`, `impl.af` and `proof.af`, or those three files given in order. Standard input bytes become the input tape; every output word is written to standard output as its low eight bits.

Every run re-checks all the proofs before anything happens: about a second for a Notary program, a few seconds for Codicil, and about 15 seconds, silently, for `task` on the sort. Rejections print each kernel term cut to one line; set `AFFIDAVIT_FULL_ERRORS=1` to see them whole.

## Loading order is part of the rules

Files are loaded in stages, and a later stage cannot be seen by an earlier one.

1. The standard library (`lang/std.lang`): numbers, lists, the observation type `Obs`.
2. The task file, in task mode: the property. No language and no machine exist yet.
3. The language's `spec.af`: syntax and meaning. The RISC machine and the compiler do not exist yet, so the meaning cannot mention them.
4. The fixed machine, the fixed Minsky machine, and the fixed propositions `Sat`, `Complete` and `Solves`.
5. The language's `impl.af` (the compiler) and `proof.af` (its proofs), then the program or solution.

Every stage after the standard library is loaded with the same rules: no axioms, and no redefinition of any existing name. A specification that claims a machine name makes the machine fail to load; a solution that redefines `task` is rejected.

## What must be proved

### The language: six reserved words

| word | required type and role |
|---|---|
| `main` | `Src`, where `Src` is the domain of `compiler` and is defined in the specification file |
| `spec` | `Nat → Src → List → Obs`: fuel, program, input tape → observation; defined in the specification file |
| `compiler` | `Src → RProg`, into the framework's fixed RISC program type |
| `embed` | `CP → Src`, from the framework's fixed Minsky-program type |
| `satisfaction` | a proof of `Sat Src compiler spec steps` |
| `complete` | a proof of `Complete Src embed spec cfuel` |

Types are compared by definitional equality, not by name. `Obs` is an output tape and a halted flag.

`Sat` (in `lang/machine.lang`) states, for every fuel `n`, program `p` and input `inp`:

```text
cert (robs (run (steps n p inp) (compiler p) (rinit_in inp))) (n ≤ steps n p inp)
= cert (spec n p inp) true
```

After the author-chosen number of machine steps, the compiled program has exactly the source observation, and the machine has taken at least `n` steps. The progress half connects the theorem to a running VM: at any time, the output so far is a prefix of an output the specification allows, and if the VM halts, its output is one the specification gives.

`Complete` (in `lang/minsky.lang`) uses a two-counter Minsky machine with an extra `cout` instruction that prints counter A:

```text
spec (cfuel p n) (embed p) nil = cobs (crun n p cinit)
```

Your language must reproduce, under its own meaning, what every Minsky program prints and whether it has halted, after every number of steps. A language that passes is Turing complete.

### The program: two reserved words

| word | required type and role |
|---|---|
| `task` | `List → Obs → Type0`: the problem, as a proposition about an input and an observation; defined in the task file |
| `solution` | a proof of `Solves Src spec main task fuel` |

`Solves` (in `lang/task.lang`) is only the frame around the task: `∀ inp. task inp (spec (fuel inp) main inp)`. The fuel is the author's witness that the program gets there. The runner then type-checks `machine_solves` applied to `satisfaction` and `solution`, which yields `∀ inp. task inp (the RISC machine's observation after steps (fuel inp) main inp steps)`. Because `task` speaks about one observation at a time, any proposition carries over by rewriting with the observation equation in `Sat`.

## Bundled languages

### Notary: `goto`, compiled to RISC

Notary has variables, unbounded array cells, arithmetic, numbered statements and `goto`, and byte I/O. Its compiler evaluates expressions in temporary registers, expands each statement into a variable-length RISC block, and resolves jump targets through an address table. `lang/notary/proof.af` proves it against the machine-independent meaning in `spec.af`: 47 equality theorems.

| form | meaning |
|---|---|
| `(sset v e)` | set variable `v` to `e` |
| `(sstore a e)` | set the variable numbered by `a` to `e` (arrays) |
| `(sjz e l)` | jump to statement `l` if `e` is zero |
| `(sjmp l)` | jump to statement `l` |
| `(sgetc v)` | read the next input byte into `v`; end of input reads 0 |
| `(sputc e)` | output `e` |
| `(shalt)` | halt; running off the end also halts |

Expressions are `(enum n)`, `(evar v)`, `(eload e)` and `(ebin op e1 e2)` with `op` one of `oadd`, `osub` (stops at zero), `omul`, `odiv`, `omod`.

### Codicil: blocks, compiled through Notary

Codicil has the same expressions and I/O as Notary, but structured control and no `goto`: `(seq s t)`, `(when e s t)` (`s` if `e ≠ 0`, else `t`), `(while e s)`, `(skip)`, `(stop)`. Its meaning is big-step; fuel counts `while` iterations.

Its compiler flattens nested blocks into numbered Notary statements, filling in jump targets, and hands the result to `notary.compiler`. Its correctness proof has three parts:

- `sim`: running the translated statements on Notary's semantics agrees with Codicil's semantics, for every statement, fuel, placement and state (big-step on one side, small-step on the other);
- `sat_from_sim`: `sim` plus Notary's own `satisfaction` gives `Sat` for Codicil on the RISC machine;
- `complete`: a Minsky program becomes `while 1 { dispatch on pc }`, one iteration per Minsky step.

```lisp
; echo: read a byte; while it is not 0, write it and read the next
(def main Cm (seq (read 0) (while (evar 0) (seq (write (evar 0)) (read 0)))))
```

Program files may define ordinary kernel functions to build code, so string output is a function from a list of bytes to a sequence of `write`s: macros are just functions.

## Demos

| command | result |
|---|---|
| `affidavit lang/notary examples/hello.prog.af` | `Hello, world!` |
| `affidavit lang/notary examples/fizzbuzz.prog.af` | FizzBuzz from 1 to 100 |
| `affidavit lang/notary examples/primes.prog.af` | primes through 100 (sieve) |
| `printf 27 \| affidavit lang/notary examples/digitsum.prog.af` | `9` |
| `printf stressed \| affidavit lang/notary examples/reverse.prog.af` | `desserts` |
| `printf '<program>!<input>' \| affidavit lang/notary examples/bf.prog.af` | a Brainfuck interpreter written in Notary |
| `affidavit lang/codicil examples/fizzbuzz.codicil.af` | FizzBuzz, in Codicil |
| `affidavit lang/codicil examples/primes.codicil.af` | the sieve, in Codicil |
| `affidavit task tasks/echo.task.af lang/notary tasks/echo.notary.af` | SOLVED: echo, for every input |
| `affidavit task tasks/sum.task.af lang/notary tasks/sum.notary.af` | SOLVED: the sum of the input bytes |
| `affidavit task tasks/fizzbuzz.task.af lang/notary tasks/fizzbuzz.notary.af` | SOLVED: FizzBuzz, proved by the kernel running it |
| `affidavit task tasks/fizzbuzz_n.task.af lang/codicil tasks/fizzbuzz_n.codicil.af` | SOLVED: FizzBuzz up to an input n, for every n (Codicil, by induction) |
| `printf '\017' \| affidavit lang/codicil examples/fizzbuzz_n.codicil.af` | FizzBuzz up to 15 |
| `affidavit task tasks/sort.task.af lang/codicil tasks/sort.codicil.af` | SOLVED: sorting, stated as a property (see below) |
| `printf sorting \| affidavit lang/codicil examples/sort.codicil.af` | `ginorst` |
| `affidavit task tasks/echo.task.af lang/codicil tasks/echo.codicil.af` | SOLVED: the same task, in Codicil |
| `affidavit task tasks/echo.task.af lang/notary tasks/echo_hack.notary.af` | REJECTED: passes short tests, fails the proof |
| `printf 27 \| affidavit lang/notary/spec.af examples/bad_compiler.impl.af lang/notary/proof.af examples/digitsum.prog.af` | REJECTED before `main` runs |

`examples/bad_compiler.impl.af` is Notary's compiler with one word changed: subtraction is compiled to addition. It is paired with Notary's unchanged specification and unchanged proof. The kernel catches the false lemma `exec_op` while loading, and nothing runs.

## Kernel and machine

- `src/kernel/`: a small Calculus of Inductive Constructions fragment with inductive types, recursors, equality elimination, reduction and type checking.
- `src/reg/`: a 14-instruction RISC VM, mirrored instruction for instruction by `lang/machine.lang`.

Languages, compilers, proofs, tasks and solutions are all input, checked on every load. The loader and the contract checker enforce the loading order and the reserved words.

Kernel numbers are unbounded; VM words are non-negative `i64`. `src/reflect.rs` refuses to run a compiled program whose constants do not fit, and the VM stops with `Overflow` rather than wrapping. On fuel exhaustion or overflow the runner reports failure and labels the output so far as a prefix.

## Files

| path | contents |
|---|---|
| `lang/std.lang` | machine-independent data types and lemmas, `Obs` |
| `lang/machine.lang`, `lang/machine_lemmas.lang` | the RISC model, `Sat`, reusable machine lemmas |
| `lang/minsky.lang` | the Minsky model and `Complete` |
| `lang/task.lang` | `Solves` and `machine_solves` |
| `lang/notary/` | Notary: `spec.af`, `impl.af`, `proof.af` |
| `lang/codicil/` | Codicil: `spec.af`, `impl.af` (imports Notary), `proof.af` |
| `examples/` | programs (`*.prog.af` Notary, `*.codicil.af` Codicil) and `bad_compiler.impl.af` |
| `tasks/` | task files (`*.task.af`), solutions, and the rejected `echo_hack.notary.af` |
| `src/meta/loader.rs` | staged loading and `import` |
| `src/contract.rs` | the reserved-word checks and the machine-level task theorem |
| `src/kernel/`, `src/reg/`, `src/reflect.rs` | proof kernel, VM, checked reflection |
| `tests/affidavit.rs` | end-to-end demos and rejection tests |
