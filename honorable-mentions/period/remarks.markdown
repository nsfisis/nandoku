# `.`

"." (rendered as "period" in situations where its actual name would be inconvenient, ambiguous, or disallowed) is an obfuscated language all about periodicity.
- **Programs?** Periodic by construction.
- **Instructions?** Named with (somewhat) periodic mnemonics.
- **Literals?** Extracted from characters with periodic codepoints.
- **Stacks?** Believe it or not, also periodic.

This submission to the 2026 Obfuscated Programming Language Design Contest was designed with three goals in mind:
1. Lots of jokes to do with periodicity
2. Code that is nearly impossible to read *and* to write
3. A language that is nonetheless computationally interesting

### Running .

Run programs from the command-line using the Python interpreter as `python3 __main__.py <filename here> -f <input_file> -i <raw_input> -d <debug_lines> -l <loop_count>`; `--help` explains more of what each of those options mean, with default values corresponding to normal . execution with no input.

Feel free to mess with .'s code by importing `instructions` and/or `util` into your own Python scripts. Tested with Python 3.10-3.12 (Ubuntu 24.04 ships 3.12 by default).

### Programs

Programs in . are infinite, eventually periodic sequences of overlapping instructions represented by single Unicode characters. Execution proceeds in discrete timesteps, represented below going from left to right indefinitely. Such infinite programs are specified finitely in *comPact Periodic Program* notation (PPP), whose parsing proceeds as follows:

1. Characters which appear only once are appended to the end in the order they appear.
2. Each character's first appearance determines its starting position, and the span until its second appearance sets its period. 

Overlapping periods are permitted and lead to program superposition (see below). Future appearances of a character *must* follow its established period *exactly* for some number of repetitions, without holes or gaps. Note that it is possible for positions in the full period of a program to contain no instruction after the elaboration described above; these are simply no-ops. There are no comments or explicit no-ops.

Some examples:
```
ABC => ABCABC => A  A  A  A   ...
                  B  B  B  B
                   C  C  C  C

ABACABA => A A A A A A A A  ...
            B   B   B   B
              C   C   C   C

AABCDCBD => AAAAAAAAAAAAAA    ...
              B   B   B   B
               C C C C C C C
                D  D  D  D  D

AABCDCDBDB => invalid (B is not periodic)
AABCDCDBDC => invalid (C is not exactly periodic)

FALAFEL => FALAFELE => F   F   F   F    ...
                        A A A A A A A
                         L   L   L   L
                          E E E E E E

PERHAPS => PERHAPSERHAS => P    P    P    P    P   ...
                            E     E     E     E
                             R     R     R     R
                              H     H     H     H
                               A     A     A     A
                                 S    S    S    S
```

Multiple characters appearing at the same timestep are in superposition and cause program execution to branch into separate timelines for each character. Each timeline proceeds independently until crashing, with the program terminating completely only when all timelines have ended.

To standardize the consequences of runaway multiversal explosion, which could vary greatly between machines and implementations, the entire program will crash in the event more than 9,192,631,770 timelines concurrently exist. Execution order of branches on the same timestep is, meanwhile, *not* standardized and should not be relied upon.

### Stacks

All stack elements are [real numbers with eventually periodic decimal expansion](https://en.wikipedia.org/wiki/Rational_number). The stack itself is periodic, with four operations to manipulate it.
- Push: Put a value at the top, increasing the period
- Pop: Put the topmost value at the bottom, cycling the period
- Unpop: Put the bottommost value at the top, cycling the period in the other direction
- Discard: Remove the topmost value, decreasing the period

In this way, repeatedly popping from a stack will yield the starting stack contents in a loop. It also makes the stack kinda look like a queue if you squint. Popping, unpopping, or discarding from the empty stack is a runtime error.

A sample stack evolution, with `...` denoting the apparent period:
1. `Push x to [] = [x x ...]`
2. `Push y to [x] = [y x y x ...]`
3. `Pop from [y, x] = [x y x y ...]`
4. `Unpop from [x, y] = [y x y x ...]`
5. `Discard from [y, x] = [x x ...]`

Stacks are completely independent across timelines. At program start, the stack is `[11 ... ]`.

### Instructions

Instructions operate on the top of the stack `[a b c ... ]`, collecting and discarding however many elements their action requires once before computation.

| __Instruction__    | __Action__                      | __Instruction__     | __Action__                             |
|--------------------|---------------------------------|---------------------|----------------------------------------|
| `8` (zero)         | Push `0`                        | `𝄪` (double sharp) | Push `a` incremented by two semitones* |
| `C` (perChanCe)    | Peek; if `11`, pop              | `𝄫` (double flat)  | Push `a` decremented by two semitones* |
| `D` (DiscarD)      | Discard                         | `#` (add)           | Push `a + b`                           |
| `E` (ElEvEn)       | Push `11`                       | `=` (subtract)      | Push `a - b`                           |
| `G` (GooGol)       | Push `10 ** 100`                | `≡` (negate)        | Push `-a`                              |
| `N` (NiNe)         | Push `9`                        | `✹` (multiply)      | Push `a * b`                           |
| `P` (PoP)          | Pop                             | `⫽` (divide)        | Push `a / b`                           |
| `R` (RiveR)        | Push a character from the river | `:` (decimal)       | Push `a / 10`                          |
| `S` (SwapS)        | Push `a`; push `b`              | `⫻` (flip)          | Push `1 / a`                           |
| `T` (ouTpuT)       | Print `a`                       | `∥` (divides)       | Push `11` if `b % a == 0`, else `0`    |
| `U` (qUadrUple)    | Push `a` four times             | `∬` (integrate)     | Push `(a ** (b + 1)) / (b + 1)`        |
| `"` (double quote) | Print `chr(floor(a))`           | `≣` (equal)         | Push `abs(a - b)`                      |
| `⁇` (maybe)        | Peek; if `0`, discard           | `≪` (less than)     | Push `max(b - a, 0)`                   | 
| `‼` (unpop)        | Unpop                           | `≫` (greater than)  | Push `max(a - b, 0)`                   |
*The integers are the notes of the C major scale, with middle C at `0`

Any character appearing in a program not in the above table is a character literal. At compile time, its Unicode codepoint value is represented in hexadecimal. The (longest) period in its representation is extracted as an integer; the character literal is then an instruction to push this value to the stack. For example, `'3'` is codepoint `0x33`, so its repeated period `3` is pushed to the stack. If there is no repeated period, an error is raised at compile time. Characters from the input stream are, meanwhile, pushed without this decoding step.

Runtime errors occur in the situations you'd expect (e.g. dividing by zero, printing an illegal character, exhausting input, etc.). These are the only way to terminate execution.

### Input

The input stream, called the *river*, repeats indefinitely, with a null byte between each period. For example, the program `R"` on input `Test` prints `Test\0Test\0...` forever.

### Writing .

The periodicity of everything to do with execution requires one to solve at least one of the following problems when attempting to write a program in .:
- Carefully complete some finite execution within a single full period and then crash (see `hello_world.period`).
  - This often involves "dummy operations" to pad certain key instructions onto a usable period.
- Arrange instructions to line up across multiple periods, and then maybe crash (see `echo.period`).
  - Initialization is extremely challenging in this case; the nonemptiness of the initial stack is a small crutch to enable any nontrivial progress in this department.
  - Single, finite loops can meanwhile be attacked using `𝄪` and `𝄫`; multiple loops in series requires some serious superposition shenanigans.
- Invoke superposition to achieve conditional execution (really hard).
  - Superposition seems to make itself useful mostly as a funny coincidence when golfing (see `polygraph.period` for an exemplary near-miss truth machine).
  - Generally, though, superposition is more of an obstacle to program writing than an execution tool (which is partly the point), but I would love to be proven wrong!
- Get really lucky.

If you so choose to subject yourself to the torture of attempting to write . by hand, there are some aids in `util.py`.

### Computational Complexity


We'll demonstrate the Turing completeness of . by simulating [Echo Tag](https://esolangs.org/wiki/Echo_Tag) programs stored in the river. An arbitrary *n*-Echo Tag program is given by an initial data queue and a list of productions, each exactly *n* bits. The initial data queue in our case can simply be the default stack, `[11 ... ]`, justified by an argument analogous to Lemma 7 of [this paper](https://arxiv.org/abs/1312.6700), so our program is really just a list of productions.

A single loop of execution enqueues the next production if and only if the head of the data queue is `\1`, then dequeues the head bit. The following snippet performs the enqueueing step one bit (denoted `_`) a time, where the queue is stored on the stack backwards:
```
RS‼∬⁇∥ª≫:P
[8 z y ... b 0]  -> [_ 8 z y ... b 0]  -> [8 _ z y ... b 0]  -> [0 8 _ z y ... b]  -> [0 _ z y ... b]            -> [_ z y ... b]              -> [1 _ z y ... b]              -> [11 z y ... b]  -> [10 11 z y ... b]  -> [0 z y ... b]    -> [0 z y ... b]   -> [z y ... b 0]
[8 z y ... b 1]  -> [_ 8 z y ... b 1]  -> [8 _ z y ... b 1]  -> [1 8 _ z y ... b]  -> [1/9 _ z y ... b]          -> [1/9 _ z y ... b]          -> [1 1/9 _ z y ... b]          -> [0 _ z y ... b] -> [10 0 _ z y ... b] -> [10 _ z y ... b] -> [1 _ z y ... b] -> [_ z y ... b 1]
[8 z y ... b 11] -> [_ 8 z y ... b 11] -> [8 _ z y ... b 11] -> [11 8 _ z y ... b] -> [2357947691/9 _ z y ... b] -> [2357947691/9 _ z y ... b] -> [1 2357947691/9 _ z y ... b] -> [0 _ z y ... b] -> [10 0 _ z y ... b] -> [10 _ z y ... b] -> [1 _ z y ... b] -> [_ z y ... b 1]
```
The case of `11` handles the initial data queue. From here, we could append another copy of this snippet, but with a `DiscarD` instead of a `PoP`, and duplicate the entire thing to specify a complete and periodic 2-Echo Tag implementation (a slight golf of which appears in `2-echo-tag.period`). Unfortunately, 2-Echo Tags are not yet proven Turing complete (though they probably are; see [TPIMI](https://esolangs.org/wiki/The_Program_Is_Mostly_Ignored)).

The smallest *n* for which Turing completeness *is* known is *n* = 68, arising from a small universal Turing machine, [UT19](https://esolangs.org/wiki/UT19). We can break through to such large *n* by instead joining our first snippet with:
```
NRC‼✹⁇E#3=⫻D
[9 z y ... b a] -> [0 9 z y ... b a]  -> [0 9 z y ... b a]  -> [a 0 9 z y ... b]  -> [0 9 z y ... b]  -> [9 z y ... b]    -> [11 9 z y ... b]    -> [20 z y ... b]    -> [3 20 z y ... b]    -> [-17 z y ... b]    -> [-1/17 z y ... b]    -> [z y ... b]
[9 z y ... b a] -> [11 9 z y ... b a] -> [9 z y ... b a 11] -> [11 9 z y ... b a] -> [99 z y ... b a] -> [99 z y ... b a] -> [11 99 z y ... b a] -> [110 z y ... b a] -> [3 110 z y ... b a] -> [-107 z y ... b a] -> [-1/107 z y ... b a] -> [z y ... b a]
```
This will dequeue the head bit if the next character from the river is `\0`, and do nothing if it's `\v`. It also aligns with our first snippet at key operations, thus preserving the periodicity of the whole program. The requisite program encoding is now clear: after each of the *n* bits of a production, we put a `\v`, except at the very end, where we put a `\0` (which is handy, since a period of the river ends in `\0` by default!).

Encoding UT19 first into 68-Echo Tag productions, and then into our interwoven `\v` format, we achieve Turing completeness. Actually writing this down is left as an exercise for the reader, but the simulator can be found in `n-echo-tag.period` (as the simulator itself does not specify *n*; the encoding does).

An interesting dead-end along the way is recorded in `weave-tag.period`, which simulates a variation on [Bitwise Cyclic Tag](https://esolangs.org/wiki/Bitwise_Cyclic_Tag) made only of commands `10110` and `11110`. It's one of the simplest programs I've found that is clearly a) not plainly periodic, 2) doing many seemingly arbitrary things, and d) not exploding, and I have no idea if it's Turing complete. The name and behavior are reminiscent of [Grill Tag](https://esolangs.org/wiki/Grill_Tag), which *is* known to be Turing complete, so maybe?

None of the programs mentioned in this section actually output anything, so if you want to peek at the stack after each loop to see what's actually going on and confirm that the bits are indeed being fiddled, run them with the `-d m` flag (where the length of the program is `2m`).

These systems of computation seem to best suit .'s strengths and, more importantly, weaknesses, though I could only implement and explore so much in the contest time allotted. Perhaps even greater computational heresy lies on the horizon, but I've enjoyed devising this smattering already, and I hope you've enjoyed reading about it too.
