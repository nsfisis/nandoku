# Pollock

Pollock is a programming language in which computation begins by dropping ink into a simulated excitable medium.
The input is where and when the drops fall; the output is the ink stain, or *tache*, left in the dish.

## How to Run

Pollock requires Python 3 and NumPy.

```sh
sudo apt-get install -y python3 python3-numpy      # alternatively: docker build -t pollock .

python3 interpreter.py samples/sayhello.drops --in "text=HELLO WORLD" --png hello.png
python3 interpreter.py samples/fizzbuzz.drops --in n=15 --png fizzbuzz.png
python3 interpreter.py samples/fizzbuzz.drops --in n=15 --aa
```

`--png` saves an image of the dish after execution. In some samples, the ink left behind is itself the output, read as a picture rather than as bits.

`--aa` animates the spreading waves in the terminal.

```sh
python3 demo.py                         # run the demonstration (about 40 seconds)
python3 verify_samples.py               # verify all samples (12 samples, 72 test cases)
```

The simulation updates the medium cell by cell, so execution takes some time.
Progress is reported to standard error every few seconds. As a guide, measured runtimes are
30–60s for `fizzbuzz`, about 20s for `sayhello`, and about 75s for
`xor3`, the largest sample. Smaller samples finish in 1–2s.

## Examples

Each program defines its own input names. `--in X` sets input X to 1; omitting it leaves X at 0.
For example, `xor3.drops` has inputs A, B, and C, so `--in A --in C` means A=1, B=0, C=1.

Use `=` to supply a number, character, or string to a sample that accepts one.

`and_hand.drops` is the place to start. It is three drops long, has no walls at all, and
every part of the language is visible in it at once.

| Program | What it demonstrates | Input |
|---|---|---|
| `and_hand.drops` | The whole language in three drops: two colors meeting on catalyst | `--in X --in Y` |
| `fizzbuzz.drops` | FizzBuzz for a number supplied as input, for n = 1..30 | `--in n=15` |
| `sayhello.drops` | The input string rendered as a picture | `--in "text=HELLO WORLD"` |
| `putchar.drops` | One character encoded as a byte in eight divisions of the output window | `--in char=Z` |
| `fizzbuzz_tape.drops` | An alternative that marks all 15 terms at once, using the beat pattern of periods in a 3:5 ratio | — |
| `truthmachine.drops` | Input 0 produces 0 and stops; input 1 keeps running | `--in M` |
| `mux.drops` | Conditional selection: `if A then B else C` | `--in A --in B` |
| `halfadder.drops` | Binary addition: `1 + 1 = 10` | `--in A --in B` |
| `and3.drops` | Three-input AND; stains outside the output window do not count | `--in X --in Y --in Z` |
| `xor3.drops` | `A xor B xor C`, a worst-case example for sum-of-products form | `--in A --in B --in C` |
| `ring.drops` | A nonterminating program that stores one bit | `--in M` |
| `ring_hand.drops` | The same ring memory, written by hand using channel outlines | `--in M` |

Three examples have a specific scope:

- `sayhello.drops` draws up to 11 character positions using uppercase A–Z and spaces. Its
  26 × 11 = 286 input ports select letter shapes whose drop placements were prepared by
  the generator; this example does not demonstrate general string processing.
- `truthmachine.drops` sets one output bit when M=1 and keeps a separate ring running.
  It does not repeatedly emit 1; it adapts the truth machine to this language's output.
- `fizzbuzz_tape.drops` marks the terms on the dish. A sample-specific `decode()` reads
  stain positions as Fizz, Buzz, or numbers and converts numbers to text. The fixed output
  window alone does not produce that string.

## What a Program Looks Like

A program specifies drops of ink. Once they fall, spreading waves and reactions in the medium carry out the computation.
The basic notation is:

```text
CANVAS <width> <height>
DROP <ink> <x> <y> <t>
```

There are five inks. Every one of them falls as a disc of radius 8; no ink has a size of
its own.

| Ink | Name | Role |
|---|---|---|
| `K` | black | An inert wall. Waves neither enter it nor leak through it. |
| `C` | catalyst | The surface a reaction needs. It carries no signal by itself. |
| `R` | red | A color. It excites the medium and spreads as a wave. |
| `B` | blue | A color. |
| `A` | amber | A color. |

`K` and `C` do not move once they have fallen, so their time is always 0.

There are two phases.
First, drops of inert material are imagined to solidify into walls,
leaving channels through which reactions can travel. The walls act as no-flux boundaries.
In this phase, dropping ink amounts to drawing the layout. Most of a program is devoted to
these walls: what matters is where the drops land, rather than their timing.

Next, timed drops initiate reactions in the channels. In a narrow channel, excitation is
concentrated enough to sustain a wave. In an open area, it can become too dilute, and the wave dies.
Timing enters in this second phase, with the drops that drive the computation.

### The Notation in Full

Drawing a wall one disc at a time is what makes `ring.drops` 1,127 lines long. Since a wall
only ever matters as an outline, the first phase can be written as outlines instead and the
discs worked out from them. `ring_hand.drops` is the same ring in 30 lines.

```text
CANVAS <width> <height>

# Phase 1 -- laying out the dish. These lines carry no time.
FILL  <K|C>                      fill the whole dish
WALL  <shape>                    add wall
CARVE <shape>                    cut wall away, leaving a channel
CAT   <shape>                    lay down a catalyst surface

  <shape> is  RECT  <x1> <y1> <x2> <y2>
              DISC  <cx> <cy> r=<radius>
              LINE  <x1> <y1> <x2> <y2> w=<width>
              ARC   <cx> <cy> r=<radius> a=<from>..<to> w=<width>
              TAPER <x1> <y1> <x2> <y2> w=<from>..<to>
                                 angles run counterclockwise

# Phase 2 -- the computation. These lines carry a time.
DROP <K|C|R|B|A> <x> <y> <t> [x<count>] [+<interval>]
IN   <port> <R|B|A> <x> <y> <t> [x<count>] [+<interval>]

# STEPS <n>                      how many steps to watch, when the default will not do
# CASES A=1 B=0 | A=0 B=1        which inputs `verify_samples.py` should try
```

`x8 +249` repeats a drop eight times at intervals of 249. `IN` names an input port: the
drops on that line fall only when the port is set, and one port may have as many lines as
it needs. A port that is never set simply drops nothing.

The boundary between the phases is implicit. The first colored drop freezes the geometry,
and at that moment every `FILL`, `WALL`, `CARVE` and `CAT` becomes plain `DROP K` and
`DROP C` lines. Only the layer of black discs that lines the channel is placed; the inside
of a wall is left empty, because no wave ever reaches it. Color may therefore not be
dropped inside a wall, and a program that tries is rejected. `interpreter.py --emit` writes
out the drops a program really comes down to, with the geometry frozen, the inputs resolved
and the repeats expanded; the file it writes runs on its own and leaves the same dish.

## Design

The simulation uses a Greenberg–Hastings-type excitable medium. Each cell passes through
three phases: resting, excited, and refractory. A resting cell becomes excited when at least
26% of its non-wall neighbors are excited.

The wave propagates as a chemical excitation passed from one part of the medium to the next,
rather than as the mechanical motion of a liquid.

### Logic from Collisions

Two colors meeting is not enough on its own. A reaction needs a catalyst surface beneath it,
and needs **exactly two** colors excited there. A third color reaching the same cell stops
the reaction rather than adding to it.

Where exactly two colors meet on catalyst, they produce the third color and leave a permanent
deposit. The three colors form a cycle, so the product of a pair is always the color that is
missing from it:

```text
R + B -> A        B + A -> R        A + R -> B
```

- A reaction takes both of its colors to happen, and the deposit it leaves cannot be removed. This provides **AND**.
- When waves of the same color collide head-on, they annihilate each other. An input wave can therefore cancel a reference wave, providing **NOT**.

A catalyst surface also remembers. The first pair to react anywhere on one connected
surface is the only pair that surface will accept from then on, and that memory never
fades. Without it a reaction would run backwards: the amber that `R + B` leaves behind
would meet the red still arriving and turn straight back into blue.

This memory is a rule of Pollock, not a property of a real dish, and it is deliberately
not local. Two chambers joined by a thread of catalyst share one memory, so a pair locked
in at one end is binding at the other in the same step. Giving each chamber a catalyst
surface of its own is what keeps the chambers independent, and every sample here is built
that way.

Both gates use the behavior of the medium itself, and the color produced carries the result
on to the next stage. The verified samples include `xor3`, a worst-case example for
sum-of-products form. What the samples establish is that these circuits work; a general
construction for an arbitrary Boolean function has not been demonstrated here.

### Wiring with Channels

The shape of the walls determines how signals split and which way they can travel.

- A gently forking channel lets a wave continue down both branches.
- An abrupt widening makes the wave die.
- A funnel combines gradual and abrupt widening to form a one-way valve. A wave passes in one direction, while a wave arriving from the other direction meets an abrupt widening and dies.

### Computing with Periods

A wave circulating in a closed channel acts as an oscillator with a precise period determined
by the channel's length.

`fizzbuzz` uses this to test divisibility. Straight sections of length 301 and 550 give periods
of 3 × 249 = 747 and 5 × 249 = 1245, respectively. The drop for `n` falls at time
`1494 + 249n` and reaches the meeting point 203 steps later. The rings are started so that
their phase is congruent to that arrival, and once the offset common to every `n` is taken
out, what is left to satisfy is:

```text
249n ≡ 0 (mod  747)  ⟺  n ≡ 0 (mod 3)
249n ≡ 0 (mod 1245)  ⟺  n ≡ 0 (mod 5)
```

The divisibility tests are built into the geometry. They require no division, comparison,
or conditional-branch instructions.

What the dish shows is FIZZ, BUZZ, both, or nothing at all. A number that is divisible by
neither is left blank, because writing the number itself would call for a decimal rendering
the medium does not perform. The channel lengths fix the periods, and so the divisors; how
far the program counts is a separate matter, decided by running time. The shipped file
carries one input port per value and stops at n = 1..30 for that reason.

### The Output Remains

The reaction leaves an irreversible deposit. A fixed rectangle of the canvas serves as the
output window: the presence or absence of a deposit in each division is read as a bit.
Other samples use the pattern of deposited ink as a picture. In either case, the result is
what remains in the dish.

### The Rules in Full

What follows is everything that decides the result. It is the reference implementation
stated in words.

**The medium.** Each color has its own field over the same dish, and the three propagate
independently. A cell is resting, then excited for 2 steps, then refractory for 8, then
resting again. A resting non-wall cell becomes excited when at least 26% of the non-wall
cells within radius 3 of it are excited. Walls never excite and are left out of that count,
which is what makes them no-flux boundaries. The comparison is between integers, so there
is no rounding to argue about.

**What a reaction needs.** Three things at once: a catalyst cell underneath, exactly two of
the three colors excited there, and that cell not inside its reaction refractory period. A
third color arriving in the same cell stops the reaction instead of adding to it.

**Catalyst surfaces.** Catalyst cells that touch through their four edge-neighbors form one
surface. Diagonal contact does not join them. The surface, not the cell, is what remembers.

**Which pair a surface takes.** Until a surface has locked in, the three reactions are tried
in the order `R+B`, `B+A`, `A+R`, and the first one occurring anywhere on that surface is the
pair the surface keeps. The order therefore decides the outcome when two different pairs meet
on one surface in the same step: if `R+B` happens at one end and `B+A` at the other, `R+B`
wins and `B+A` does not react at all, however far apart they are. Once taken, the pair is
fixed for the rest of the run.

**Two memories, not one.** The pair a surface has taken never expires. Separately, each cell
that has reacted cannot react again for 20 steps. The first is per surface and permanent; the
second is per cell and temporary; neither affects the other.

**Where the product appears.** At the cells that reacted and the cells within radius 1 of
them, minus any wall. That is what lets a reaction hand its result to the next stage.

**One step, in order.** Drops scheduled for this time fall, clipped so that nothing lands in
a wall. The excited cells are read. Reactions are worked out from that reading, deposits are
added, and the product colors are excited. The stop condition is tested. Then every field
advances one state.

**Stopping.** A program has stopped when no drops are left to fall and no field has an
excited cell anywhere. Refractory cells may still be settling; they are not waited for.
`--steps` and `# STEPS` do something different: they end the observation, which proves
neither that the program stops nor that it does not. `ring.drops` is known not to stop for
a stronger reason — the whole dish returns to a state it held before, after 468 steps.

## Implementation

The excitation rules use integer comparisons, with no floating-point arithmetic.
The same program therefore leaves the same pattern of deposits, bit for bit, on any machine.

A straightforward simulation would spend much of its time updating inactive cells.
The implementation skips regions that cannot change on the next step: activity can only
spread within the medium's interaction radius. When several active regions are far enough
apart to be updated independently, each is enclosed in its own rectangle and updated separately.
Together, these optimizations produced an 8–10× speedup.

## Limitations

### Layouts Must Be Tested

Wave propagation is sensitive to the grid. Whether a wave can negotiate a bend does not vary
monotonically with the bend's radius. Even a single missing wall cell can effectively widen
a channel and change its behavior. A layout cannot be trusted on the strength of a formula
alone; it has to be tested in the medium.

### Memory and Scale

The implementation supports reusable gates, NOT, branching, and memory stored in a circulating
wave. It does not yet provide a way to extend memory as the problem grows, so algorithms such
as general-purpose sorting remain beyond the current implementation.

### An Idealized Medium

Reaction waves, walls acting as no-flux boundaries, and one-way valves draw on the properties
of real media. Sustaining the reactions, however, would require a supply of reagents large
enough to be treated as inexhaustible.

## Prior Work

| Area | Examples |
|---|---|
| Universal logic with droplets | Katsikis et al., “Synchronous universal droplet logic and control,” *Nature Physics* (2015) |
| Reaction–diffusion computing | Adamatzky and colleagues' BZ reaction computers: logic gates in physical Petri dishes |
| Fluidic logic | Prakash & Gershenfeld, “Microfluidic Bubble Logic,” *Science* (2007) |
| Collision-based computing | Fredkin & Toffoli's billiard-ball model |
| What it means for a physical system to compute | Horsman et al., “When does a physical system compute?” (2014) |
| Programming with pictures | Piet |
