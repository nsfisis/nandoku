#!/usr/bin/env python3
"""A short tour of Pollock. The Docker image runs this by default.

    python3 demo.py
"""
import sys
import time

import interpreter as it

# (program, inputs, caption, expected, how to read)
#   "bits" reads the output window, split in 8, straight off as binary
#   "any"  reads only "is there a stain in the window" -- for 1-bit programs
#   "halt" reads whether the program stopped
#   "word" reads whether a deposit formed on the glyph catalyst (for `fizzbuzz`)
TOUR = [
    ("samples/truthmachine.drops", {"M": 0},
     "Truth machine M=0 -- stops, leaving 0", 0, "halt0"),
    ("samples/truthmachine.drops", {"M": 1},
     "Truth machine M=1 -- leaves 1 and never stops", 1, "halt1", 1200),
    ("samples/putchar.drops", {"Z": 1},
     "Print one character, Z -- the window split in 8 is one byte", 90, "bits"),
    ("samples/and3.drops", {"X": 1, "Y": 1, "Z": 0},
     "Three-input AND 1,1,0 -- a stain forms, but outside the window", 0, "any"),
    ("samples/and3.drops", {"X": 1, "Y": 1, "Z": 1},
     "Three-input AND 1,1,1 -- only now does it reach the window", 1, "any"),
    ("samples/mux.drops", {"A": 1, "B": 1, "C": 0},
     "Conditional branch, if A then B else C -- A=1, so it returns B=1", 1, "bits"),
    ("samples/halfadder.drops", {"A": 1, "B": 1},
     "Half adder, 1 + 1 -- binary 10", 2, "bits"),
    ("samples/fizzbuzz.drops", {"N7": 1},
     "FizzBuzz(7) -- not a multiple, so nothing is left on the dish", "", "word", 4737),
    ("samples/fizzbuzz.drops", {"N15": 1},
     "FizzBuzz(15) -- both FIZZ and BUZZ surface", "FIZZBUZZ", "word", 6729),
    ("samples/ring_hand.drops", {"M": 1},
     "Ring memory a person wrote -- 30 lines of outline, not 1,127 of drops",
     0, "halt1", 1200),
]


def main():
    print("=" * 66)
    print("Pollock -- Drop ink. Waves spread. Where they collide, a stain stays.")
    print("=" * 66)
    ok = True
    for entry in TOUR:
        path, values, title, expected, how = entry[:5]
        limit = entry[5] if len(entry) > 5 else None
        print(f"\n{title}")
        print(f"  $ python3 interpreter.py {path}" +
              "".join(f" --in {k}={v}" for k, v in sorted(values.items())))
        with open(path, encoding="utf-8") as handle:
            width, height, drops, ports = it.parse(handle.read())
        extra, _ = it.resolve_inputs(ports, values)
        started = time.time()
        result = it.execute(width, height, drops + extra, max_steps=limit)
        shown = "".join(str(bit) for bit in reversed(result["bits"]))
        halted = result["stopped"] is not None
        if how == "word":
            import fizzbuzz as fga
            plan = globals().setdefault("_FIZZBUZZ", fga.assemble())
            got = "".join(w for w, row in zip(("FIZZ", "BUZZ"), plan["rows"])
                          if int((result["deposit"] & row["glyph"]).sum()) > 500)
        elif how == "any":
            got = int(result["number"] != 0)
        elif how.startswith("halt"):
            got = result["number"]
        else:
            got = result["number"]
        good = got == expected
        if how == "halt0":
            good &= halted
        elif how == "halt1":
            good &= not halted
        ok &= good
        stopped = (f"t={result['stopped']}" if result["stopped"] is not None
                   else f"still running after {limit} steps" if limit
                   else "still running")
        print(f"  {len(drops) + len(extra)} drops / {stopped}"
              f" / {result['cells']} cells deposited / {time.time() - started:.0f} s")
        if how == "word":
            print(f"  word left on the dish = {got or '(none)'}"
                  f"   expected {expected or '(none)'}"
                  f"  {'OK' if good else 'NG'}")
        elif how == "any":
            print(f"  stain in the window = {got}   expected {expected}"
                  f"  {'OK' if good else 'NG'} (raw output {shown})")
        else:
            letter = f"  '{chr(got)}'" if 32 <= got < 127 else ""
            print(f"  OUTPUT = {shown}  ({got}){letter}   expected {expected}"
                  f"  {'OK' if good else 'NG'}")
    print()
    print("=" * 66)
    print("To draw a string:      python3 interpreter.py samples/sayhello.drops"
          ' --in "text=HI"')
    print('To write your own:     python3 drop.py "test,world"')
    print('To write a formula:    python3 compile.py "(A and B) or (not A and C)"')
    print("To verify everything:  python3 verify_samples.py")
    print("=" * 66)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
