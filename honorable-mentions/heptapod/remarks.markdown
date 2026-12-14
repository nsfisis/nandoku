# Heptapod

Heptapod is a programming language whose programs are pictures of things touching.
A program has no beginning, no next instruction, and no direction; it is a set of
constraints, and running it means finding what every solution has in common.

## How to Run

Heptapod requires Python 3 and NumPy. Nothing else — the PNG reader is included.

```sh
sudo apt-get install -y python3 python3-numpy      # alternatively: docker build -t heptapod .

python3 heptapod.py samples/add.png --say "6 7 ?"      # 6 7 13 … (ink-painting form)
python3 heptapod.py samples/graph/add.png --say "? 7 13"  # 6 7 13 … (graph form)
python3 heptapod.py samples/text/not.hpt --say "1 ?"    # 1 0 …     (text form)
python3 heptapod.py samples/mul.png --say "? 13 91"    # 7 13 91 …
python3 heptapod.py samples/mul.png --say "? ? 97"     # ⊥
python3 heptapod.py samples/fizzbuzz.png --say "? FizzBuzz"   # 15 FizzBuzz …
```

```sh
python3 verify_samples.py               # solve every sample and check it (about a minute)
```

`--say` gives the program a sentence with some words filled in and `?` for the
rest. Omitted trailing words are unknown; extra words are rejected. The program
answers with the whole sentence. Reading a large picture
takes a few seconds. The 6263×6263 circular `fizzbuzz.png` is the largest; it
took about 7 seconds and 720 MB in the submission test. Solving is usually
faster than reading.

## Examples

| Program | What it shows | Try |
|---|---|---|
| `add.png`, `sumi/add.png` | 4-bit addition in the ink-painting form. The same picture subtracts | `--say "6 7 ?"`, `--say "? 7 13"` |
| `spiral/add.png` | The same addition with its circuit twisted inward by 50 degrees. Its two splash rings remain circular, and its contacts remain identical | `--say "6 7 ?"` |
| `graph/add.png` | The same addition with no brushwork or splashes | `--say "6 7 ?"` |
| `mul.png` | 4×4-bit multiplication with freehand Bezier routes and minimal junctions. Given the product and one factor it finds the other; 97 is not a product of two 4-bit numbers, so it is ⊥ | `--say "? 13 91"`, `--say "? ? 97"` |
| `fizzbuzz.png` | FizzBuzz for one number, in either direction. A circular graph form; the freehand fabric did not survive polar resampling without changing contacts | `--say 12`, `--say "? FizzBuzz"` |
| `future.png` | Eight states of a 4-bit shift register laid side by side. Time runs along the ring; give the last state and the first follows | `--say "? ? ? ? ? ? ? 10"`, `--say "? ? ? 9"` |
| `hello.png` | A sentence that is only its own text | (no input) |
| `truth.png` | Truth machine. Given `1`, no word can become NUL, so the ring is read forever | `--say 1 --forever`, `--say 0` |
| `and.png`, `and.hpt` | AND, drawn by hand on the hexagonal grid. Given the output 1, both inputs follow; `--say "? 0 1"` is ⊥ | `--say "? ? 1"` |
| `not.hpt` | Three relation cells and a one-cell punctuation | `--say "1 ?"`, `--say "0 0"` |

The sample directory presents one language in four forms:

- The **ink-painting form** is a PNG with freehand Bezier routes, brush pressure,
  distorted coloured junctions and two bands of ink splashes. `samples/add.png`
  is this form and is the main visual sample.
- The **spiral form** keeps that brushwork and those junctions, but twists the
  circuit inward while leaving the two splash rings circular. `samples/spiral/add.png`
  uses a 50-degree twist and has exactly the same contacts as the main `add.png`.
- The **graph form** is a PNG showing the cells and contacts without brush or
  splash effects. These copies are in `samples/graph/`.
- The **text form** is the same contact structure written on a hexagonal grid
  with `o`, `x`, `n` and `@`. These files are in `samples/text/`.

The `samples/sumi/` files are identical copies of the corresponding main PNG
samples. They let the four forms sit alongside one another for comparison.

All four are accepted directly by the same interpreter. The main PNG samples use
the complete ink-painting form wherever contact verification permits. The dense
`mul` uses freehand curves with minimal junctions. `fizzbuzz` uses the circular
graph form because circularising its freehand form changed black contacts. `and.png` is
`and.hpt` drawn as a picture. These are representations of the same language,
rather than separate execution modes.

## What a Program Looks Like

A program is a picture in four colours on any background: black, vermilion,
indigo and gold. Each connected black, vermilion or indigo blob is a **cell**;
each gold blob is a **mark**. Two cells that touch share one **arm**, carrying
one bit. Together, the cells, arms and marks with their contacts form a
**fabric**: the program's underlying structure. The picture is one drawing of
that fabric. Constraints depend only on which cells touch. Position is used
only to read the marked words and their bits clockwise.

Three colours are **laws**. A law is a relation on all the arms of its cell,
and it does not care which arm is which:

| Colour | Law |
|---|---|
| black | all arms are equal |
| vermilion | the arms have even parity |
| indigo | the arms are not all equal |

A mark is a word: each separate place where a cell touches it contributes one
bit, and the bits are read clockwise. The marks themselves are read
clockwise around the picture. The start is found from the fabric itself: before
any input is given, exactly one word must be zero in every solution. That word
is the **punctuation**; reading starts after it, and it is neither input nor
displayed. A 7-bit word is a character; any other length is a number.

The same contact structure can be written as text on a hexagonal grid (`.hpt`), using
`o` `x` `n` for the laws and `@` for marks. `not.hpt` shows the whole language
in three cells plus a one-cell punctuation:

```text
@ o n o @

@ x
```

The two marks are each other's negation. Nothing in the file says which is the
input.

## Design

### No cell has an input side

The three laws are symmetric relations. AND is not a gate with two inputs and an
output; it is a small arrangement of cells for which "c is true exactly
when a and b are" is the only consistent assignment. Because the relations have
no direction, neither does the program. `add.png` subtracts when given the sum,
and `mul.png` factors when given the product.

### Running is solving

A **solution** is an assignment of bits to every arm that satisfies every cell.
The output is not one solution but what all solutions agree on: a bit is printed
as `0` or `1` if it has that value in every solution, as `?` if solutions
disagree, and the whole sentence is **⊥** if there are none. The order in which
the implementation explores solutions therefore cannot leak into the meaning.

`--say "? ? 91"` on `mul.png` answers `?1?1 ?1?1 91 …`: 7×13 and 13×7 are both
solutions, and only the bits they share are reported. `--say "? 13 91"` answers
`7 13 91 …`. `--say "? ? 97"` answers ⊥: no two 4-bit numbers have that product.
The output is what every solution agrees on, bit by bit; it does not list the
solutions, and a `?` says nothing about how the unknown bits are related.

### The ring finds its start by being silent

The punctuation is not a fourth law or a special colour. It is any one word
whose bits are zero in every solution before input. Input can only remove
solutions, so it can never move that punctuation. A gold mark touching a
one-armed vermilion cell makes the smallest, one-bit form. The punctuation
remains invisible to input and output, but its successor gives the circular
sentence a stable first word without a geometric gap or a twelve-o'clock mark.

A NUL character is an **end**, distinct from the start. Reading stops there.
A 7-bit punctuation is also a NUL, so it stops the reading when the circle
returns to it. A one-bit punctuation is not a NUL; if no other word can be NUL,
the interpreter prints one turn with `…`, and `--forever` reads it around and
around. `truth.png` given
`1` computes `1` for its second word too, so the ring never ends; given `0` it
computes NUL, so the reading is `0`. Sentences made only of numbers, like
`add.png`'s, end with `…` for the same reason.

### Time is a direction on the paper

Nothing in Heptapod happens after anything else, so a program that needs time
lays it out. `future.png` is a 4-bit linear feedback shift register unrolled
for eight steps: each word is a state, and each step is one vermilion cell
between neighbouring words. Because every constraint is a relation, the past
constrains the future and the future constrains the past in exactly the same
way: `--say 1` lists the eight states that follow, `--say "? ? ? ? ? ? ? 10"`
recovers the seven that came before, and `--say "1 ? ? ? ? ? ? 5"` is ⊥.

### Only touching means anything

Because the constraints live in contacts, any contact-preserving transformation
keeps the same relation between its terminals. The same written input also
requires the clockwise order of marks and bits to stay matched. Rotation
preserves both in principle. A quarter turn moves every pixel exactly and keeps
the program; turning a PNG by any other angle resamples its pixels and may break
contacts. The warps and redrawings in `samples/gallery/` are checked for both.
Mirroring keeps the constraints but reverses the clockwise reading, bits
included: a mirrored `hello.png` answers `B 19 27 '{u 2 26 { 27 27 S 9`, which
is `Hello, World!` read backwards bit by bit. The ink-painting samples were
laid out on a rectangular grid and then wrapped into a ring with ink splashes
added. Each splash touches nothing, or touches a single black cell and merges
into it, since black touching black is one cell; either way it adds no arm.
Every sample was checked after wrapping by solving it.

`samples/gallery/` makes the point directly: `add` and `future` drawn as a
rectilinear circuit, as rings starting at different angles, warped, buried in
ink, bare, drawn freehand, or given a dry-brush finish. `convert.py` produced them from one another
and checked that each reads back as the same structure; `verify_samples.py`
asks all of them the same questions.

The freehand variant is the sharpest test of the claim. It keeps only the
terminals at laws, marks and crossovers, then routes each physical black
component through free space again. The new paths take shortcuts, diagonals or
meanders unrelated to the old rectilinear wire route. Their turns may be loose
and rounded or sharp and off-centre, while every contact returns to its exact
junction.

The brush variant uses the same geometry with restrained pressure and
dry-brush streaks. A pixel is removed only when the black around it stays in
one piece, so the stroke remains the same cell. Colours outside the palette are
void, so the pale wash behind the ring is decoration the interpreter never sees.

## Implementation

The interpreter (`heptapod.py`, with `fabric.py`) reads a PNG, finds the connected components of each colour, and
records which components touch. Black components become nets; the other laws
become constraints on the nets they touch. A small DPLL solver with unit
propagation finds one solution, then tests each output bit's opposite value to
decide whether it is fixed in all solutions.

`layout.py` and `make_samples.py` generated the larger samples: a circuit is
placed on a grid, wires are routed with crossings realised as three vermilion
cells (`p = a⊕b`, `a' = p⊕b`, `b' = p⊕a`), and the picture is read back by the
interpreter and checked against the circuit before it is written. `ink.py` warps
the rectangle into a ring and decorates it, and `make_sumi_samples.py` adds the
brushwork; each step checks again that no contact was created or lost.

## Limitations

A program is a finite set of bits solved once, so it is a circuit: Heptapod is
not Turing complete. The samples' sizes are fixed at 4 bits (`add`, `mul`,
`fizzbuzz`).

Solving is NP-hard in general. The samples are answered in seconds because most
of them propagate; a picture written to be hard for the solver will be hard.
Finding the punctuation also requires solving before input, so a fabric that
is hard to solve can be hard even to start reading.

The pictures are sensitive to contact. Anti-aliasing, JPEG compression, or a
stray pixel of ink bridging two blobs changes the program.

## Prior Work

| Area | Examples |
|---|---|
| Constraint-solving esolangs | But Is It Art? (tiles that must fit a rectangle), Precognition (nondeterministic rules that "happen to work") |
| Declarative and logic programming | Prolog, Answer Set Programming (whose cautious reasoning is the same "what all answers agree on") — Heptapod's difference is the combination: three symmetric laws, a picture read by contact, and a boundary that is input and output at once |
| Tiling as computation | Wang tiles; Berger's proof of undecidability |
| Pictures as programs | Piet — a picture walked by a pointer, where Heptapod's is only touched |
| The image of a language without direction | the semasiographic writing in Ted Chiang's *Story of Your Life* |
