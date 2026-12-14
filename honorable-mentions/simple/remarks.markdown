# Simple

```
$ pip install hello
$ hello
Hello, world!
```

That was a program. This is another:

```
Name: f_oii{n}
Version: {v:0..8}.{x:0..8}.{y:0..8}
Requires-Dist: f_oi{n}=={x}.*
Requires-Dist: f_o{n}=={y}.*
Requires-Dist: add_eq_{x}_{y}_{v}
Print: {v}
```

```
$ uv pip install fib_oiiiii  # No Python is available in this environment.
$ fib
0
1
1
2
3
5
```

Simple is named after the Simple Repository API (PEP 503), the protocol a
package installer speaks to a package index.

## The language

### Programs

A program is a sequence of stanzas. A stanza is a wheel's `METADATA` file —
`Name:`, `Version:`, `Requires-Dist:` — with holes, and with two fields core
metadata does not have: `Print:` and `Script:`.

```
Name: hello
Script: hello
Print: Hello, world!
```

A stanza without holes is ordinary metadata. Every package ever published is
a Simple program, with nothing to print.

### Stanzas are rules

A stanza describes every package whose name matches its `Name:`. A hole `{x}`
matches any string, including the empty one, and is written back wherever
`{x}` appears in the stanza. Nothing else may be written inside a hole.

When several stanzas match a name, the one with more literal characters wins.
This is the only branching in the language. `chk_{v}_0_{b}` beats
`chk_{v}_{a}_{b}`; the base case is the more specific pattern.

`Version: {v:0..8}` does not compute; it enumerates. The package has nine
versions. Several ranges make a product: `{v:0..8}.{x:0..8}.{y:0..8}` is 729
versions, each a triple.

A requirement is a PEP 440 specifier, all of which are available. `==5.*`
matches `5.3.2`, which is how one package reads a value out of another: by
pinning a prefix of its version.

Names are compared after PEP 503 normalisation. `add_eq`, `add-eq` and
`Add.Eq` are one package.

### The standard tables

Five packages exist in every index before the program adds any. They are
tables, and they are the only place arithmetic happens.

| Package | Meaning |
|---|---|
| `add_eq_{a}_{b}_{c}` | exists if and only if a + b = c. A relation; one version that does not matter, no dependencies |
| `sub_eq_{a}_{b}_{c}` | likewise, for a − b = c |
| `add_{a}_{b}` | one version, a + b |
| `sub_{a}_{b}` | one version, a − b; does not exist if that is negative |
| `add_{a}_{b}_then_{k}`, `sub_…` | requires `{k}_{r}`, where r is the result: a continuation. The result is always the last argument |

### Evaluation

A query is a name. A resolution is an assignment of exactly one version to
the query and to every name reachable from it through `Requires-Dist`, such
that every requirement is satisfied by the version assigned to its target.

**A package that does not exist cannot be assigned.** There is no `false` in
Simple. A name that matches no stanza, a `sub` whose result would be negative,
an `add_eq` whose equation does not hold — these are absent, and a version
that requires an absent package is a version no resolution contains. That
is the whole of failure, and it is where the answers come from: the
resolution of `mul_3_5` contains `ans_3_5==15` because every other version of
`ans_3_5` requires, a few packages down, something that is not there.

**Larger versions are preferred.** When more than one resolution exists, the
language chooses the one with larger versions. `multiple_of_5` asks for a
version of `ans` from which 5 can be subtracted to zero; forty qualify; the
answer is `195`. The order among resolutions beyond that is implementation
defined.

**One version per name.** A name holds one version in a resolution. Two
questions therefore need two names — `ans_3_5` and `ans_2_7` — and a name two
packages both require must satisfy both. In the Fibonacci program `f_oiii` is
required by `f_oiiiii` and by `f_oiiii`; sharing a variable and memoising a
call are the same fact about names.

**Output.** The `Print:` lines of every package in the resolution, in name
order. The Fibonacci output is the sequence because `f_o < f_oi < f_oii < …`.
`Script:` names a command that prints them. The command is a loop in `sh`,
placed in the wheel where installers put scripts; it reads the installed
metadata and nothing else. No Python is involved in the output,
and none need be installed.

A query with no resolution has no output. The program does not fail; it
answers nothing, or, if the typo was elsewhere, something else.

## Programs

`index/*.metadata`. Times are the reference implementation in its container.

| | stanzas | output | | |
|---|---|---|---|---|
| `hello` | 1 | `Hello, world!` | 0 s | 1 request |
| `fact_5` → `fact` | 9 | `120` | 1 s | 98 |
| `mul_3_5` → `mul` | 7 | `15` | 11 s | 3147 |
| `fib_oiiiii` → `fib` | 4 | `0 1 1 2 3 5` | 5 s | 357 |
| `multiple_of_5` → `multiple` | 4 | `195` | 2 s | 401 |
| `sat` | 8 | `x1 = 0` `x2 = 1` `x3 = 1` | 1 s | 22 |
| `mul_3_5` with candidates `0..14` | 7 | *(no resolution)* | 1 s | 107 |

Factorial is a chain — each package requires one next package, and `ans_120`
is reached because nothing else is. It is the least interesting program here
and the only kind that needs no search.

3 × 5 is a search. This is the whole of `mul.metadata`:

```
Name: mul_{a}_{b}                  Name: chk_{v}_{a}_{b}
Requires-Dist: ans_{a}_{b}         Requires-Dist: sub_{v}_{b}_then_next_{a}_{b}
Script: mul
                                   Name: next_{a}_{b}_{v}
Name: ans_{a}_{b}                  Requires-Dist: sub_{a}_1_then_swap_{v}_{b}
Version: {v:0..199}
Requires-Dist: chk_{v}_{a}_{b}     Name: swap_{v}_{b}_{a}
Print: {v}                         Requires-Dist: chk_{v}_{a}_{b}

                                   Name: chk_{v}_0_{b}
                                   Requires-Dist: zero_{v}

                                   Name: zero_0
```

`ans_3_5` has two hundred versions; version v requires `chk_v_3_5`, which
subtracts 5 from v three times through the `sub` table and then requires
`zero_r`, of which only `zero_0` exists. `next` and `swap` are there because
a continuation receives its result as the last argument, and the arguments
must be put back in order before `chk` can be called again. The index checks;
the resolver searches; neither knows the answer.

Fibonacci is the stanza at the top. n is unary, so n − 1 is a pattern, not a
subtraction. The version is a triple — the value and the two it is the sum of
— and `f_oi{n}=={x}.*` asks the previous package to agree on a prefix.

`sat.metadata` is satisfiability. A variable is a package with versions `0`
and `1`. A clause is a package whose version is a pair of literal values, and
which requires each of its variables to agree with its literal: `x1=={p}.*`
for x1, `x1!={p}.*` for its negation — exclusion is PEP 440 too. The clause
also requires `or_{p}_{q}`, which exists when p + q is positive, because
`sub_{t}_1` does not exist when t is 0. Four clauses over three variables is
eight stanzas, and the resolution is the assignment. Four clauses that each
pin `x2` pin one `x2`, because a name holds one version; that is the whole
mechanism. That the program is short is not luck. Deciding whether a set of
dependencies can be installed at all is this problem, by this construction
run in reverse; an installer has to be able to do it, and so it can.

There is also `remarks.metadata`. `pip install remarks && remarks` prints the
first seven lines of this document.

## Implementations

A faithful implementation of Simple, written from nothing, is a large
undertaking: a resolver that searches, backtracks and backjumps over version
constraints, with years of cases behind it. Fortunately, running Simple
programs has been a long-standing aspiration of our species, and a
considerable ecosystem was built toward that end — a package format, an index
protocol, several installers, and a registry with half a million packages
already written in the language. The reference implementation borrows from
it, and comes to about a hundred lines.

The hundred lines are `index/server.py`: it reads the stanzas, serves the
Simple Repository API on a local port, builds wheels in memory when asked,
and implements the five tables. Everything else — the search, the
backtracking, the preference for larger versions — is done by whichever
installer you point at it. `index/server.rb` is the same in Ruby, and
serves the same bytes; it is what lets the second program at the top run
without Python.

The reference implementation runs the index under `pip`. It asks nothing of
pip that pip does not do for every project every day: fetch an index page,
download metadata, pick versions, back out when a requirement cannot be met.
Nothing is patched. The index is the program; pip is how it is run.

```
docker build -t simple index && docker run --rm simple     # the table above, ~30 s
index/run.sh index/fib.metadata fib_oiiiii fib             # one program, pip
INSTALLER=uv index/run.sh index/fib.metadata fib_oiiiii fib  # the same, uv
SERVER=rb INSTALLER=uv index/run.sh index/fib.metadata fib_oiiiii fib   # Ruby index, uv
```

The second program at the top runs in `index/Dockerfile.nopython`. The index
is `server.rb`; the installer is uv; and Python is removed from the image
before the program runs — the interpreter, the standard library, the shared
library — leaving a two-line shell script named `python3` that runs `false`.
uv needs to know which Python an environment is for, and asks once, at build
time, while Python still exists; it caches the answer and does not ask
again. If it had asked, the install would have failed. What remains is a
Ruby script and a Rust binary holding a conversation about Python packages.

```
$ python3 --version
sh: python3: not found
```

```
docker build -t simple-nopython -f index/Dockerfile.nopython index && docker run --rm simple-nopython
```

### Three implementations, one program

| | pip 26.0.1 | uv 0.9.14 | poetry 1.6.1 |
|---|---|---|---|
| `hello` | `Hello, world!` | `Hello, world!` | `Hello, world!` |
| `fact_5` | `120` — 1 s | `120` — 0 s | `120` — 3 s |
| `mul_3_5` | `15` — 11 s, 3147 requests | `15` — 5 s, 3147 | `15` — 34 min, 3147 |
| `fib_oiiiii` | `0 1 1 2 3 5` — 5 s, 357 | the same — 3 s, 736 | crashed |
| `multiple_of_5` | `195` | `195` | `195` — 27 s |
| `mul_3_5`, candidates `0..14` | *No matching distribution found for `sub_0_5_then_next_3_5`* | a 365-line proof ¹ | — |

¹ *Because `sub-0-5-then-next-3-5` was not found … we can conclude that
`ans-3-5<1` cannot be used. (1) … And because we know from (14) that
`ans-3-5<14` cannot be used, we can conclude that all versions of `ans-3-5`
cannot be used … we can conclude that your requirements are unsatisfiable.*
Induction from 0 to 14. pip names the last thing it tried; uv writes the
proof. All three make the same 3147 requests for 3 × 5 — the same path — and
differ only in what a step costs: poetry's grows with every step taken.

poetry also noticed something the other two did not: the wheels were being
made up on the spot, and their hashes changed between lock and install. The
server now stamps every file 1980-01-01, so that the same name and version
are the same bytes. That is a rule of the language now.

### What pip is like

These belong to the implementation, not the language, and the language has no
way of hiding them.

- **Which pip.** The same `mul.metadata`:

  | pip | `pip install mul_3_5` |
  |---|---|
  | 21.3 – 23.0 | `15` |
  | 23.1 – 25.0 | *No matching distribution found for `zero_184`* |
  | 25.1 – 26.0 | `15` |

  Fibonacci resolves under all of them. In 3 × 5 the absent package sits at
  the end of a chain of single-version packages below the choice point; in
  Fibonacci it is a direct dependency of the choice. Two years of pip could
  backjump to the second and not the first. The Dockerfile pins `pip==26.0.1`.
- **How you write it is how long it takes.** A first Fibonacci, in decimal
  with a continuation for n − 1 and a package per guess, took 72 s with
  candidates `0..8` and had not finished `0..20` after ten minutes. The one
  above takes six seconds.
- **Search may not end.** The language says which resolution is chosen; it
  does not say it will be found.

## Limitations

- Values are strings, matched and written back. The only arithmetic is the
  addition and subtraction in the tables; everything else is a chain of those,
  or a search constrained by them.
- One value per name; put the question in the name.
- Slow. Every step is a round trip and a resolver decision.
- No meaningful error messages. A mistake is a package that does not exist,
  and the installer reports whichever one it noticed last.

## Side effects

A bug in a certain installer was found while this language was being
designed; a fix was sent upstream and has since been merged.

## Acknowledgements

PEP 503 and PEP 440, which between them are the whole syntax; pip, uv and
poetry, which did not know they were being used; Prolog, for clause order as
control flow.

And npm, which was to have been the star. It does not backtrack, because it
never needed to: where two packages disagree, it installs both, nested. It
solved dependency hell by declining to have it — a fine decision, and a fatal
one for a language whose only instruction is *back out and try again*.
Simple is Python's because pip could not avoid the problem.
