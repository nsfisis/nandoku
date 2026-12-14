# Opelang

Opelang is an esoteric programming language that changes binary operator
precedence and associativity at runtime, rebuilding the entire program's
abstract syntax tree (AST). The source stays the same, but its structure and
the path of execution change. Programs use this mechanism for jumps and loops
without recursion.

The whole program is one expression. There are no statements or dedicated
loop constructs. Variables, arrays, I/O, exceptions, short-circuit evaluation,
and user-defined operators are expressed through expressions and binary
operators.

## How to run

Run the following commands from the directory containing this file.

### Docker (recommended)

Install and start Docker. The included Dockerfile builds the CLI with Node.js
22; Node.js and npm are not required on the host. Building requires internet
access to download the base images and npm dependencies.

```sh
docker build -t opelang .
docker run --rm -v "${PWD}:/work:ro" opelang examples/hello.ope
docker run --rm -v "${PWD}:/work:ro" opelang --print-result examples/01-variables.ope
printf opelang | docker run --rm -i -v "${PWD}:/work:ro" opelang examples/echo.ope
printf '1071 462\n' | docker run --rm -i -v "${PWD}:/work:ro" opelang examples/13-gcd.ope
```

These print `Hello, world!` (without a newline), `69.8`, `opelang` (without a
newline), and `21` followed by a newline, respectively. Mounts are read-only;
the scripts must be readable by the container's non-root user. Use `-i` for
stdin and do not add `-t`. The CLI reads stdin through EOF before execution.

To check the quine byte for byte:

```sh
docker run --rm -v "${PWD}:/work:ro" opelang examples/14-quine.ope > /tmp/opelang-quine.ope
cmp examples/14-quine.ope /tmp/opelang-quine.ope
```

`cmp` exits successfully without output when the files match.

### Local Node.js CLI

With Node.js 22 and npm installed:

```sh
npm ci
npm run build:cli
node dist-cli/cli.js examples/hello.ope
node dist-cli/cli.js --print-result examples/01-variables.ope
printf opelang | node dist-cli/cli.js examples/echo.ope
printf '1071 462\n' | node dist-cli/cli.js examples/13-gcd.ope
node dist-cli/cli.js examples/14-quine.ope > /tmp/opelang-quine.ope
cmp examples/14-quine.ope /tmp/opelang-quine.ope
```

The final expression value is normally not printed. Use `--print-result` to
inspect it, `--trace` to print evaluation steps to stderr, and `--max-steps N`
to change the default limit of 100000 steps. Streams 0, 1, and 2 correspond to
stdin, stdout, and stderr. Trace output shares stderr with stream 2.

### Browser documentation and Playground

The browser interface makes the changing AST visible. To run it with Docker:

```sh
docker build --target web -t opelang-web .
docker run --rm -p 127.0.0.1:8080:8080 opelang-web
```

Open `http://localhost:8080`. `/document` contains editable, runnable lessons;
`/playground` contains the execution environment. Select English or Japanese
in the header, or append `?lang=en` or `?lang=ja` to the URL. Stop the server
with Ctrl+C.

Alternatively, after `npm ci`, run `npm run dev` and open the local URL shown
in the terminal.

In the Playground, use Run for ordinary execution or Step mode to inspect the
AST, active node, values, variables, streams, operator rules, and rebuild count.
The operator editor can also change the initial precedence table by dragging
operators. Runtime changes are performed by the program itself.

## Examples

All sample programs are in `examples/`; most include explanatory comments.
For examples whose result is a value rather than stream output, use
`--print-result`.

| File | Demonstrates | Expected value or output |
| --- | --- | --- |
| `hello.ope` | Byte-array output | `Hello, world!` |
| `01-variables.ope` | Temperature conversion | `69.8` |
| `02-swap.ope` | Swap through a temporary variable | `73` |
| `03-array-update.ope` | Update one array element | `[1, 2, 30, 4]` |
| `04-bit-pack.ope` | Pack RGB into an integer | `16744512` |
| `05-copy-eight.ope` | Copy up to eight input bytes | Copied bytes |
| `06-stderr.ope` | Write to stderr | `ERROR` and a newline |
| `07-short-circuit.ope` | Short-circuit side effects | `0` |
| `08-catch.ope` | Recover from an exception | `0` |
| `09-catch-bind.ope` | Bind an exception payload | `404` |
| `10-pair-operator.ope` | Define a two-digit operator | `37` |
| `11-counted-operator.ope` | Share a call counter | `[25, 19, 2]` |
| `echo.ope` | Loop using precedence and associativity changes | Input bytes up to EOF (or a zero byte) |
| `13-gcd.ope` | Parse decimal input and compute a GCD | `21` and a newline for `1071 462` |
| `14-quine.ope` | Reproduce its own source | The complete program, byte for byte |
| `15-evaluation-failure.ope` | Require an unavailable operand after changing evaluation order | The evaluation-failure value `—` |

Start with `hello.ope`, then inspect `echo.ope` in Step mode to see control flow
arise from tree reconstruction. `13-gcd.ope` and `14-quine.ope` are larger examples.

## Design

In most languages, operator precedence is settled before execution. Opelang
makes it runtime state. A rule change reconstructs the whole program's AST,
and evaluation resumes at the node that changed the rule. The node's new
surroundings determine what happens next. Reading a program therefore requires
tracking both values and its changing grammatical structure.

Operators may have multi-character names, and user-defined binary operators
have expression bodies. Programs can change precedence and left/right
associativity. Combined with sequencing and conditional rule changes, these
operations create forward and backward jumps without dedicated loop syntax.

For example, `echo.ope` defines two operators, `x` and `y`, initially at the
same precedence as sequencing. At EOF it lowers `x` to skip the output and
backward jump. Otherwise it writes a byte and changes `y` to right-associative,
returning evaluation to input. Re-evaluating the definition resets the rule for
the next iteration. No recursive operator call is needed for this loop.

Even a familiar-looking arithmetic expression cannot necessarily be understood
using a fixed precedence table. The difficulty comes from execution changing
how the very same source is parsed, rather than from unusual glyphs alone.

There are no string literals. Text is represented as arrays of byte values;
for example, this writes 13 bytes and returns `13`:

```text
1 ! 72, 101, 108, 108, 111, 44, 32, 119, 111, 114, 108, 100, 33
```

Here `!` aliases `write`, and `,` constructs arrays. The language also includes
assignment, array indexing and updates, bitwise operations, short-circuit
logic, exceptions, and exception-payload binding.

See `language_spec.md` for the detailed Japanese specification and the browser
documentation for English and Japanese lessons. `README.md` and `README_ja.md`
provide further usage details.

## Implementation

The reference implementation is TypeScript. `src/parser.ts` contains the
parser, AST, evaluator, and execution sessions. Tokenization matches the
longest configured operator, and parsing uses precedence climbing. AST nodes
retain source ranges for visualization and tracking evaluation across syntax
changes.

`src/cliCore.ts` and `src/cli.ts` provide the Node.js CLI.
`src/browserRuntime.ts` connects browser streams. The React 19 interface
provides execution controls, an AST view, a JSON view, and an operator-rule
editor. Vite builds the browser application.

Tests and build commands (after `npm ci`):

```sh
npm test
npm run build
```

This submission's original source, documentation, and samples are provided
under the MIT license in `LICENSE`. npm dependencies and container base images
are obtained separately and retain their own licenses.

## Limitation

- The language and runtime are experimental; the specification may change.
- Rule changes can make a required operand unavailable in the new evaluation
  order. The evaluation-failure value `—` is demonstrated intentionally in
  `15-evaluation-failure.ope`.
- The CLI buffers stdin through EOF before executing; it is not an interactive
  terminal input implementation.
- `echo.ope` uses zero as its EOF sentinel, so that particular sample also stops
  on a NUL input byte.
- The CLI defaults to 100000 evaluation steps. Increase `--max-steps` for longer
  programs. Programs need not terminate.
- Browser step history retains only the latest 2000 steps. Execution runs in
  batches so long-running programs can be stopped from the interface.
- Docker builds and the initial dependency installation require network access.
  The browser stylesheet requests web fonts; fallback fonts are available.
