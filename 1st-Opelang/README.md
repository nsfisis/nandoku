# Opelang

English | [日本語](README_ja.md)

Opelang is an **esoteric programming language that changes binary operator precedence and associativity at runtime, rebuilding the entire program's abstract syntax tree (AST)**.

Operator precedence is runtime state. Changing it produces a different AST from the same source and changes where evaluation continues. Programs use this mechanism for jumps and loops without recursion.

The entire program is one expression. There are no statements or dedicated loop constructs. Variables, arrays, standard I/O, exceptions, short-circuit evaluation, and user-defined operators are all expressed through expressions and binary operators.

> [!NOTE]
> Opelang and its runtime are experimental. The language specification may change.

## Features

- One expression per program
- User-defined binary operators with multi-character names
- Runtime changes to precedence and left/right associativity
- Whole-program AST reconstruction after rule changes
- Evaluation resumes at the node that changed the rule
- Jumps and loops through operator rules
- Numbers, arrays, variables, streams, exceptions, and short-circuit evaluation
- A browser Playground with execution, stepping, and AST/JSON views
- A Node.js CLI for `.ope` files

## Quick start

Install Node.js and npm, then install dependencies:

```sh
npm install
```

### Browser

```sh
npm run dev
```

Open the local URL shown in the terminal. `/` introduces the language, `/document` contains topic-based documentation with editable, runnable examples, and `/playground` is the execution environment.

English is the default language. Use the header's language selector for English or Japanese. The selection is retained across pages; `?lang=en` and `?lang=ja` also select a language. Switching languages reloads the current page. Code comments are always English.

The documentation covers arithmetic, bitwise operations, arrays, I/O, logic, assignment, exceptions, sequencing, and dynamic syntax, including edge cases. Its sample pages introduce echo and quine.

### CLI

```sh
npm run build:cli
node dist-cli/cli.js examples/hello.ope
```

Or build and run in one command:

```sh
npm run ope -- examples/hello.ope
```

After `npm link`, use `opelang examples/hello.ope`.

### Docker

With Docker installed and running, build the default CLI image from the repository root. Node.js and npm are only needed inside the image:

```sh
docker build -t opelang .
docker run --rm -v "${PWD}:/work:ro" opelang examples/hello.ope
docker run --rm -v "${PWD}:/work:ro" opelang --print-result examples/01-variables.ope
```

Mount the directory containing your scripts at `/work` and pass the script path relative to that directory. The mount is read-only. CLI options follow the image name; running without arguments displays help. The CLI runs as a non-root user, so mounted scripts must be readable by that user.

Use `-i` to pass standard input (without `-t`, which allocates a terminal):

```sh
printf opelang | docker run --rm -i -v "${PWD}:/work:ro" opelang examples/echo.ope
```

The CLI reads standard input through EOF before execution. For interactive input with `-i`, close standard input when finished.

To view the website locally, build the separate `web` target and start it:

```sh
docker build --target web -t opelang-web .
docker run --rm -p 127.0.0.1:8080:8080 opelang-web
```

Open [http://localhost:8080](http://localhost:8080). The documentation at `/document` and Playground at `/playground` support direct navigation and reloads. Press Ctrl+C to stop the server. The web image serves the built site; rebuild it after changing source files.

The commands above use POSIX shell syntax (for example, macOS or Linux).

## Hello, world!

Opelang has no string literals. Represent text as an array of byte values and write it to stream 1:

```opelang
1 ! 72, 101, 108, 108, 111, 44, 32, 119, 111, 114, 108, 100, 33
```

`!` aliases `write`, and `,` constructs arrays. This expression writes the 13 bytes of `Hello, world!` and returns the number of elements written: `13`.

## Language specification

See the [language specification (Japanese)](language_spec.md) for values, syntax, standard operators, dynamic operator control, and user-defined operators. The browser documentation is available in both English and Japanese.

## Browser execution environment

- Left: source editor and operator precedence editor
- Right: execution controls, result, step state, and AST or JSON
- Bottom: standard streams 0, 1, and 2

### Run mode

Run is the default mode. **Run program** starts from the initial state; **Stop** interrupts it. Evaluation runs in small batches so infinite programs do not monopolize the browser. Debug history and variable tables are hidden.

### Step mode

Use **→** to advance one step. **Start**, **Stop**, and **Resume** control automatic stepping, with a delay slider from 0 to 1,000 ms. **Reset** returns to the initial state. Navigation controls and the history slider inspect recorded steps. Execution need not terminate; history retains the latest 2,000 steps to bound memory use.

Each step shows the current AST and active node, values, variables, streams, operator rules, and AST rebuild count.

**Eval order** preserves tree structure and horizontal positions while adjusting node heights to reflect evaluation order, from bottom to top. **Detail radius** limits detailed nodes to neighborhoods of the root and focused node. **Show all** displays the entire tree.

The JSON view is a read-only text area. Focus it and use Select All to copy the AST without selecting the whole page.

### Operator precedence editor

In **Operator precedence**, drag operators to change their precedence and associativity:

- Higher rows have higher precedence.
- Columns select left or right associativity.
- Dropping between rows creates an integer midpoint.
- Dropping above or below creates a level 10 away.
- A gap with no available integer cannot accept a new level.
- **10-step** spaces levels by 10 while preserving their order.
- Drop an operator in the deletion area to remove it.

This editor configures the initial operator table; dynamic control expressions change rules during execution.

## CLI options

```text
Usage: opelang [options] <program.ope>

Options:
  --trace            Print evaluation steps to stderr
  --print-result     Print the final expression value to stdout
  --max-steps <n>     Evaluation step limit (default: 100000)
  -h, --help         Show help
```

Streams 0, 1, and 2 connect to stdin, stdout, and stderr. Trace output shares stderr with any data the program writes to stream 2.

```sh
printf opelang | npm run ope -- examples/echo.ope
npm run ope -- --print-result examples/01-variables.ope
```

## Example programs

The `examples` directory includes commented programs from basic expressions to loops controlled by operator rules.

|   # | File                        | Demonstrates                                           | Result or output     |
| --: | --------------------------- | ------------------------------------------------------ | -------------------- |
|   1 | `01-variables.ope`          | Temperature conversion                                 | `69.8`               |
|   2 | `02-swap.ope`               | Swap through a temporary variable                      | `73`                 |
|   3 | `03-array-update.ope`       | Update an array element                                | `[1, 2, 30, 4]`      |
|   4 | `04-bit-pack.ope`           | Pack RGB into an integer                               | `16744512`           |
|   5 | `05-copy-eight.ope`         | Copy up to eight input bytes                           | Copied bytes         |
|   6 | `06-stderr.ope`             | Write to stderr                                        | `ERROR\n`            |
|   7 | `07-short-circuit.ope`      | Short-circuit side effects                             | `0`                  |
|   8 | `08-catch.ope`              | Recover from an exception                              | `0`                  |
|   9 | `09-catch-bind.ope`         | Bind an exception payload                              | `404`                |
|  10 | `10-pair-operator.ope`      | Define a two-digit operator                            | `37`                 |
|  11 | `11-counted-operator.ope`   | Share a call counter                                   | `[25, 19, 2]`        |
|  12 | `echo.ope`                  | Loop through input using precedence changes            | Input bytes          |
|  13 | `13-gcd.ope`                | Parse decimals and compute a GCD                       | GCD and newline      |
|  14 | `14-quine.ope`              | Reproduce its own source                               | The complete program |
|  15 | `15-evaluation-failure.ope` | An unavailable operand after changing evaluation order | `—`                  |

```sh
npm run ope -- --print-result examples/01-variables.ope
printf opelang | npm run ope -- examples/05-copy-eight.ope
npm run ope -- examples/06-stderr.ope
printf opelang | npm run ope -- examples/echo.ope
printf '1071 462\n' | npm run ope -- examples/13-gcd.ope
```

## Implementation

React 19, TypeScript, Vite, a custom precedence-climbing parser, Vitest, ESLint, and Prettier. The tokenizer matches the longest configured operator. AST nodes retain their source ranges for the Tree and JSON views.

## Development

```sh
npm install
npm run dev
```

Checks:

```sh
npm test
npm run format:check
npm run build
```

```text
src/parser.ts          Parser, AST, evaluator, execution sessions
src/browserRuntime.ts  Browser stream adapter
src/cliCore.ts         CLI arguments and Node.js runtime
src/App.tsx            Playground
src/SitePages.tsx      Home and documentation pages
src/i18n.ts            Language selection and localization
examples/              Commented programs
```
