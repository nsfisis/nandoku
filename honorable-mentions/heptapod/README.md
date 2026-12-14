# Heptapod

A program is a picture of blobs touching. Give it a sentence with holes; it
answers with the sentence.

`remarks.markdown` describes the language. This file is only about running it.

## Running

Python 3 and NumPy are all it needs. The PNG reader is included.

```sh
docker build -t heptapod .
docker run --rm heptapod          # no network needed at run time
docker run --rm heptapod python3 heptapod.py samples/add.png --say "6 7 ?"
```

Or straight onto Ubuntu 24.04:

```sh
sudo apt-get install -y python3 python3-numpy
python3 verify_samples.py
```

## The main commands

```sh
python3 verify_samples.py                                 # solve every sample and check it

python3 heptapod.py samples/add.png --say "6 7 ?"         # ink-painting form → 6 7 13 …
python3 heptapod.py samples/graph/add.png --say "? 7 13"  # graph form → 6 7 13 …
python3 heptapod.py samples/text/not.hpt --say "1 ?"      # text form → 1 0 …
python3 heptapod.py samples/mul.png --say "? 13 91"       # 7 13 91 …
python3 heptapod.py samples/mul.png --say "? ? 91"        # ?1?1 ?1?1 91 … (7×13 and 13×7)
python3 heptapod.py samples/mul.png --say "? ? 97"        # ⊥
python3 heptapod.py samples/fizzbuzz.png --say 12         # 12 Fizz
python3 heptapod.py samples/fizzbuzz.png --say "? FizzBuzz"   # 15 FizzBuzz …
python3 heptapod.py samples/truth.png --say 1             # 11 …
python3 heptapod.py samples/truth.png --say 1 --forever   # 11 11 11 … (never stops; Ctrl-C)
python3 heptapod.py samples/truth.png --say 0             # 0
python3 heptapod.py samples/hello.png                     # Hello, World!
python3 heptapod.py samples/future.png --say "? ? ? ? ? ? ? 10"   # 1 2 4 9 3 6 13 10 …

python3 heptapod.py samples/and.hpt --png and.png         # text form → picture

python3 convert.py samples/add.png add_flat.png --as flat  # any picture → a rectilinear redrawing
python3 convert.py samples/add.png add_hand.png --as ring --style hand     # → a freehand ring
python3 convert.py samples/add.png add_brush.png --as ring --style brush   # → the same strokes with a dry-brush finish
python3 convert.py add_flat.png add_ring.png --as ring --keep --angle 137 --wobble 3   # → an ink ring
python3 gallery.py add                                    # the variants in samples/gallery/
```

## Four forms

The interpreter accepts the same language in four representations:

| Form | Location | Description |
|---|---|---|
| Ink-painting form | the main PNG samples, `samples/sumi/` | Freehand Bezier routes, brush pressure, varied coloured junctions and ink splashes |
| Spiral form | `samples/spiral/` | The ink-painting form with the circuit twisted inward while the two splash rings stay circular |
| Graph form | `samples/graph/`, `samples/fizzbuzz.png` | PNG cells and contacts without brush or splash effects |
| Text form | `samples/text/` | Hexagonal-grid `.hpt` source using `o`, `x`, `n` and `@` |

The executable PNG examples use the most expressive drawing that passes contact
verification. `add`, `hello`, `truth` and `future` use the complete ink-painting
form. The dense `mul` circuit uses freehand Bezier routes with minimal junctions.
`fizzbuzz` uses the circular graph form: the freehand fabric did not survive
polar resampling without changing contacts. `and.png` is the explanatory rendering
of the hand-written `and.hpt`.
The four forms use the same cell-and-contact semantics and the same interpreter.
The files under `samples/sumi/` are identical copies of their main sample names;
they make the ink-painting form easy to compare with `graph/` and `spiral/`.

`samples/spiral/add.png` twists the inner edge by 50 degrees. It is the same
addition program as `samples/add.png`: both pass exact contact verification and
answer `6 7 13`. The pair demonstrates that geometry may change substantially
while contacts and the clockwise order of the marked terminals remain unchanged.

`samples/gallery/` holds the same programs drawn differently — re-laid out as a
circuit, wrapped into a ring at another angle, warped, buried in splashes,
drawn freehand, or given a dry-brush finish. Every one of them answers the same; `verify_samples.py`
checks them too.

`--style hand` keeps the contacts and the open composition, but discards the
rectilinear wire routes. It connects each physical black component's fixed
terminals through free space again, producing shortcuts, long diagonals and
meanders. It then draws loose rounded or offset sharp turns and gives each path
slow drift and slight width variation. `--style brush` starts from those same lines, adds restrained
pressure variation, and carves dry-brush streaks along them. It does not add
bristle tufts or ink splashes. None of this changes what touches what, so the
picture is the same program.

For the gallery's `add_hand.png` and `add_brush.png`, the generator also keeps
the original `add` placement and uses a wide inner radius. This preserves its
large empty centre and off-centre balance while letting the wires take new
routes.

`--say` takes words separated by spaces. `?` is one unknown word. Omitted
trailing words are also unknown; giving more words than the picture has is an
error. A 7-bit word
takes a character, so a token fills one 7-bit word per character (`Fizz` is four
words, `1` is the character '1'); a word of any other length takes an integer.
Every readable fabric has exactly one **punctuation word**: the word whose bits
are zero in every solution before any input is given. Reading starts after it,
and the punctuation is neither an input nor displayed. A one-bit punctuation
can be made by touching a gold mark to a one-armed vermilion cell. The
interpreter rejects a satisfiable fabric with no punctuation or more than one.
Giving the same cell two different input values is ⊥.

A sentence ends at a NUL character. A seven-bit punctuation is itself a NUL,
so it stops the sentence after one turn; a one-bit punctuation lets the ring
repeat. A ring that cannot contain another NUL has no end:
it is printed once with `…` after it, and `--forever` really reads it around
and around. `--bits` prints every word as bits. `--limit SECONDS` bounds the
search.

Reading a large picture takes a few seconds. The 6263×6263 circular `fizzbuzz.png`
is the largest; it took about 7 seconds and 720 MB in the submission test.

## Files

| | |
|---|---|
| `heptapod.py` | the interpreter: reads a picture or `.hpt` text, solves, prints the sentence |
| `fabric.py` | picture / text → cells, arms, words |
| `solver.py` | DPLL with unit propagation; the backbone of all solutions |
| `pngio.py` | PNG reading and writing with NumPy and zlib only |
| `samples/` | sample programs in ink-painting, spiral, graph and text forms |
| `verify_samples.py` | solves every sample and checks the answers |
| `make_samples.py`, `make_sumi_samples.py`, `layout.py`, `ink.py` | the generators that drew the samples: circuit → placed and routed picture → ring |
| `convert.py`, `gallery.py` | redraw any picture as a circuit diagram, a freehand or dry-brush ring, or a ring with different decoration, seam angle or warp |

The `.png` samples are generated; `make_samples.py` draws the graph forms and
`make_sumi_samples.py` draws the submission forms using the verified fallback order.
`not.hpt` and `and.hpt` were written by hand.
