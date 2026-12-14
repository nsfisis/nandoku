# Pollock

Drop ink. Waves spread. Where they collide, a stain is left. That stain is the
result of the computation.

`remarks.markdown` describes the language. This file is only about running it.

## Running

Python 3 and numpy are all it needs — no scipy, no pip.

```sh
docker build -t pollock .
docker run --rm pollock          # no network needed at run time
```

Or straight onto Ubuntu 24.04:

```sh
sudo apt-get install -y python3 python3-numpy
python3 demo.py
```

## The main commands

```sh
python3 demo.py                                    # a tour of the samples (about 40 seconds)
python3 verify_samples.py                          # verify every sample (12 samples, 72 cases)

python3 interpreter.py samples/fizzbuzz.drops --in n=15 --png fizzbuzz.png
python3 interpreter.py samples/sayhello.drops --in "text=HELLO" --png hello.png
python3 interpreter.py samples/putchar.drops  --in char=Z          # => 'Z'
python3 interpreter.py samples/halfadder.drops --in A --in B

python3 interpreter.py samples/ring.drops --in M --aa     # animate in the terminal
python3 interpreter.py samples/ring_hand.drops --in M --aa  # the same ring, written by hand
python3 interpreter.py samples/xor3.drops --html play.html

python3 interpreter.py samples/ring_hand.drops --in M --emit fell.drops --emit-only
python3 interpreter.py fell.drops                        # runs on its own, same dish
```

`--emit` writes out the drops that actually fell: the geometry frozen, the
inputs resolved, every repetition expanded. That file is a program in its own
right — it runs with no `--in` and leaves a dish identical down to the bit.

`--in NAME` puts 1 into that input; `--in NAME=VALUE` passes a number or a
letter. Each program lists the names it accepts at the top of its `.drops` file.

`--png` writes the finished dish. Where a sample answers with the shape of the
stain rather than the bits of the output window, that picture is the result.

A run simulates the medium cell by cell and takes a while: `fizzbuzz` 30–60 s,
`sayhello` about 20 s, `xor3` about 75 s, the rest a second or two.
Progress goes to stderr every few seconds so you can see it is alive.

## Files

| | |
|---|---|
| `medium.py` | the medium itself — the excitable-medium rule, and nothing else |
| `interpreter.py` | the reference implementation. Runs a drop sequence and reads the output |
| `samples/*.drops` | the sample programs |
| `verify_samples.py` | runs every sample and checks it against what it should produce |
| `fizzbuzz.py`, `sayhello.py`, `putchar.py`, … | the generators that wrote those samples |
| `drop.py`, `font5x7.py` | text → drop sequence |
| `compile.py`, `boolexpr.py` | Boolean formula → drop sequence |
| `compile_sample.py`, `ink_geometry_current.py` | wall mask → black drops |
| `anim.py`, `render_*.py` | drawing the result |

A `.drops` file is a generated artifact. Re-running its generator rewrites it.
Two were written by hand instead: `samples/and_hand.drops`, which is three drops
long, and `samples/ring_hand.drops`, which uses the geometry notation. Both
notations are described in `remarks.markdown`.

## Output

The fixed output window `y=[H/5,H/3), x=[W/4,3W/4)` is divided into 8 from the
left, and each cell is read as one bit according to whether it holds a deposit.
The leftmost is bit 0. A program that needs only one bit reads "is there a stain
in the window at all".

A program cannot move the window, add to it, or hand coordinates to a decoder.
