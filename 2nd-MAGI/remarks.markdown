# MAGI: Multi-Agent General Intelligence

MAGI is a language in which three machines, M, B and C, read the same program
at the same time and decide where to go next by majority vote and what to
output by unanimous vote.

The source contains instructions for only two of the machines. The third
machine's instruction is computed as the XOR of the two written symbols.

## How to run

With Docker:

```
$ docker build -t magi .
$ docker run --rm magi                              # runs `make test`
$ docker run --rm magi ./magi samples/hello.magi    # runs a particular sample
```

To build directly on Ubuntu 24.04 (a C compiler, Ruby 3, git and make are required):

```
$ sudo apt install build-essential ruby git
$ make          # builds ./magi and the samples (fetches ELVM for the samples written in C)
$ make test
```

The reference implementation is `magi.c`. Run a program with `./magi PROGRAM.magi`;
standard input becomes the program's input.
`./magi -t PROGRAM.magi` additionally enables tracing.

```
$ ./magi samples/hello.magi
Hello, World!
$ ./magi samples/fizzbuzz.magi | head -3
1
2
Fizz
$ ./magi samples/bf.magi < samples/hello.bf
Hello, World!
$ ./magi samples/magi.magi < samples/hello.magi
Hello, World!
```

## Language specification

### Machines

Source code is executed by three machines, called M, B and C here.
They share the same instruction set, and each has its own stack.
Stack elements are 64-bit signed integers (overflow wraps around).
The depth of a stack is limited only by available memory.

### Instructions

Eight instructions are defined.
An instruction that reads the top of the stack treats an empty stack as if a 0 were on top.

* OUT ( -- )
    * Tries to write the top of the stack, modulo 256, to standard output (see "Execution")
* ONE ( -- 1 )
    * Pushes 1
* DUP ( a -- a a )
    * Duplicates the top of the stack
* ROT ( ... n -- ... )
    * Pops n. If n is positive, moves the element at depth n to the top;
      if n is negative, moves the top element down to depth |n|
    * The top of the stack (after popping n) is at depth 1. When n is 1, nothing happens
    * |n| is clamped to the range from 1 to the stack size (so n = 0 also does nothing)
* POP ( a -- )
    * Discards the top of the stack
* IN ( -- a )
    * Reads one byte from standard input and pushes it
    * Pushes -1 on EOF
* JZ ( c t -- )
    * Pops t, then pops c. If c is 0, the proposed next PC (program counter) is the current PC plus t;
      otherwise it is the current PC plus 1
* SUB ( a b -- c )
    * Pops b, then pops a, and pushes a-b

### Syntax

BNF:

```
program ::= instructions

instructions ::= <empty> | instructions instruction

instruction ::= instruction-m | instruction-b

instruction-m ::= '.' | '+' | '=' | '@' | '_' | ',' | '?' | '-'
instruction-b ::= ';' | '*' | '&' | '%' | '^' | '$' | '!' | '~'
```

A program is a sequence of symbols. Each instruction is assigned two symbols, one from each series.

| Instruction | Code | Series M | Series B |
| --- | --- | --- | --- |
| OUT | 0 | `.` | `;` |
| ONE | 1 | `+` | `*` |
| DUP | 2 | `=` | `&` |
| ROT | 3 | `@` | `%` |
| POP | 4 | `_` | `^` |
| IN  | 5 | `,` | `$` |
| JZ  | 6 | `?` | `!` |
| SUB | 7 | `-` | `~` |

Take the sequence of the series-M symbols in the source, in order, and likewise the sequence of
the series-B symbols. The i-th symbols of the two sequences together form the i-th step.
If one sequence is shorter, the missing symbols are treated as OUT.
Whitespace and newlines are ignored, and `#` starts a comment that runs to the end of the line.
Any other character is an error.
Since the two series share no characters, the reading is unambiguous however the symbols are arranged.
The samples alternate between them.

### Execution

Each machine executes a different reading of the program:

* Machine M executes the instruction for the series-M symbol
* Machine B executes the instruction for the series-B symbol
* Machine C executes the instruction whose code is m xor b, where m and b are the codes of the instructions executed by M and B

Each step proceeds as follows:

1. Each of the three machines decodes the step in its own way and executes the instruction on its own stack
2. Each machine proposes a "next PC" and an "output" (none, or a single byte)
3. The next PC is decided by majority: a value proposed by two or more machines is adopted. If all three differ, execution aborts with an error
4. Output happens only by unanimity: the byte is written only when all three machines propose the same byte; otherwise it is silently discarded
5. If the adopted PC is outside the program, execution terminates normally

Stack operations that have been executed are never undone, whatever the outcome of the vote.
IN consumes standard input, and the read position is never rewound either.
Note that each machine has its own read position.

## Samples

* `samples/hello.magi`
    * Hello, World
    * Written in a dedicated assembly language and converted by the assembler described below
* `samples/fizzbuzz.magi`
    * FizzBuzz from 1 to 100
    * Written in a dedicated assembly language and converted by the assembler described below
* `samples/bf.magi`
    * A Brainf\*ck interpreter. Input up to `!` or EOF is the Brainf\*ck program; the rest is the input to that program
    * Written in C and converted with ELVM (see below)
* `samples/magi.magi`
    * A MAGI interpreter. Input up to the first empty line or EOF is the MAGI program; the rest is the input to that program
    * The reference implementation ported so that ELVM's compiler can compile it, then converted with ELVM (see below).
      Its behavior differs from the reference implementation in some respects
        * This porting was performed by AI agent
    * It runs `fizzbuzz.magi` correctly, but takes about an hour on my machine

## Tools

* `tools/asm.rb` — the assembler. It converts a program in the MAGI assembly language (`.masm`, described below)
  into MAGI. It chooses the two symbols of each step by breadth-first search (`tools/_scheduler.rb`)
  so that the three machines execute the same instruction sequence
    * `ruby tools/asm.rb [--chunk N] SOURCE.masm > PROGRAM.magi`
    * `--chunk N` sets how many instructions the scheduler searches at once
      (default 6; larger gives shorter code but is slower)
* `tools/optimizer.rb` — a superoptimizer. It searches by brute force for the shortest instruction sequence
  that has the given effect on a single machine.
  The builtin macros of the assembler were found with it
    * `ruby tools/optimizer.rb [-n MAXLEN] OPS`, where OPS is instruction names, `ADD`, `NEG` and integers
      joined with `+` (e.g. `ruby tools/optimizer.rb NEG`)
* `tools/_magi.rb` — the instruction and symbol tables, `ROT` and the output formatting, shared by the above
* `tools/_search.rb` — runs instructions on a single machine for `optimizer.rb`

### Assembly language

The assembly language describes a single ordinary stack machine. The assembler expands each instruction
so that all three machines execute it, so the three stacks are always the same at instruction boundaries
(the scheduler temporarily pushes junk in between, but always removes it).

A source file is processed line by line. Tokens are separated by whitespace, and `#` starts a comment that
runs to the end of the line.

| Syntax | Meaning |
| --- | --- |
| `OUT` `ONE` `DUP` `ROT` `POP` `IN` `SUB` | MAGI instructions |
| `n` | Pushes the integer `n` |
| `SWAP` | ( a b -- b a ) |
| `NEG` | ( a -- -a ) |
| `ADD` | ( a b -- a+b ) |
| `PICK` | ( ... n -- ... x ) Pushes a copy of the element x at depth n (the top is depth 1) |
| `POKE` | ( ... v n -- ... ) Replaces the element at depth n with v (the top is depth 1) |
| `name:` | Defines a label |
| `JZ name` | Pops a value and jumps to `name` if it is 0 |
| `JNZ name` | Pops a value and jumps to `name` if it is not 0 |
| `JMP name` | Jumps to `name` |
| `macro NAME BODY ...` | Defines a macro (see below) |

A macro definition takes a whole line beginning with `macro`. Using `NAME` afterwards is the same as
writing `BODY` in its place. A body may use other macros, branches and labels. Inside a body,
`@name` becomes a different label for each expansion, so a macro containing a loop can be used more than once.

```
macro DOUBLE DUP 0 -2 ROT SUB SUB                    # ( a -- 2a )
macro GETC IN DUP -1 SUB JNZ @ok POP 0 @ok:          # ( -- c ) reads 0 at EOF
```

The assembler chooses short code for some common forms: constants are pushed with the shortest sequence
found by Dijkstra's algorithm, and `n ADD`, `n SUB`, `n PICK` and `n POKE` with a constant `n` have cheaper
expansions than the general ones. These do not change the meaning.

## ELVM backend

There is a MAGI backend for [ELVM](https://github.com/shinh/ELVM). `samples/bf.magi` and `samples/magi.magi`
depend on it. `make elvm` fetches ELVM and applies the patch `elvm/magi-backend.patch` that adds the backend.
ELVM's memory and registers are placed on the stack and addressed by their depth.

The patch was entirely written by an AI agent.
