#!/usr/bin/env python3
"""Run the drop programs in samples/ on the reference implementation and check them.

    python3 verify_samples.py          # every one
    python3 verify_samples.py halfadder  # only those matching the name

A program that takes inputs is run over every combination to check its truth table.
"""
import glob
import itertools
import os
import sys

import boolexpr as be
import interpreter as it


def load(path):
    with open(path, encoding="utf-8") as handle:
        return it.parse(handle.read())


def header_expr(path, ports):
    """Read the logical formula written in the comment at the head of the program.

    A program written by `compile.py` carries `# <formula>` on its first line.
    Verification evaluates that formula directly and compares, so no expected
    value has to be kept here. It is used only when the variables of the formula
    match the inputs.
    """
    with open(path, encoding="utf-8") as handle:
        first = handle.readline().strip()
    if not first.startswith("#"):
        return None
    try:
        node = be.parse(first.lstrip("# ").strip())
    except Exception:
        return None
    if sorted(be.variables(node)) != sorted(ports):
        return None
    return node


def expectation(name, bits, node=None):
    """What each sample should produce. None means: only check that it stops
    and leaves a deposit."""
    if node is not None:
        return int(be.evaluate(node, {k: bool(v) for k, v in bits.items()})), "expr"
    if name.startswith("and3_"):
        digits = name[5:8]
        return int(all(c == "1" for c in digits)), "window"
    if name.startswith("halfadder"):
        return bits["A"] + bits["B"], "A+B"
    if name in ("ring", "ring_hand"):
        # Never stopping is the specification. With M=1 the wave keeps going.
        # A prefix match would also catch rings.drops, so match exactly.
        # `ring_hand` is the same ring written by hand in the geometry phase:
        # ten lines of outline instead of 4,371 lines of DROP K.
        return bits["M"], "never-stops"
    if name == "fizzbuzz_tape":
        return None, "fizzbuzz-tape"
    if name == "fizzbuzz":
        # A multiple of 3 gives FIZZ, of 5 gives BUZZ, of both gives FizzBuzz.
        n = next(int(k[1:]) for k, v in bits.items() if v)
        return n, "fizzbuzz-arg"
    if name == "sayhello":
        # "It stops and leaves a deposit" would also pass a run that drew the
        # wrong letters, so check the picture: every letter asked for has to
        # appear, and nothing may be deposited away from the letters.
        return None, "sayhello"
    if name == "fizzword":
        # The word appears only when both are present. Precision must be 1.000.
        return int(bits["A"] and bits["B"]), "word-appears"
    if name.startswith("echo"):
        return bits["A"], "A+B"          # output = input
    if name == "putchar":
        # The code of the letter dropped becomes the output as it stands
        return ord(next(k for k, v in bits.items() if v)), "A+B"
    if name.startswith("truthmachine"):
        # 0 leaves 0 and stops; 1 leaves 1 and never stops
        return bits["M"], "truth-machine"
    return None, ""


def header_steps(path):
    """Stop after the step count in `# STEPS <n>`, when the program gives one.

    When the picture is finished is a property of each program, and the default
    limit (last drop + 4x the longest side) is not always right -- least of all
    for a program that never stops.
    """
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.startswith("#"):
                break
            if line.startswith("# STEPS "):
                return int(line.split()[2])
    return None


def header_cases(path):
    """Try only the listed inputs when the program gives `# CASES A=1 B=0 | A=0 B=1`.

    For a program with many inputs every combination explodes (`fizzbuzz` has
    30 of them, which is 2^30). This lets the program itself declare which
    combinations are worth trying.

    An empty section stands for the empty input, where nothing is dropped and
    nothing should be left behind. `text=A |` therefore asks for two cases, not
    one: the trailing separator is deliberate, and used by `sayhello`.
    """
    cases = []
    with open(path, encoding="utf-8") as handle:
        spec = it.header_args(handle.read())
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.startswith("#"):
                break
            if line.startswith("# CASES "):
                for part in line[len("# CASES "):].split("|"):
                    bits = {}
                    for token in part.split():
                        name, sep, value = token.partition("=")
                        # Expand before converting to int: some values, such
                        # as the A of `char=A`, are not integers until then.
                        bits[name] = value if sep else "1"
                    # Put it through the same expansion as `--in` (n=15 -> N15).
                    # An empty section survives this as an empty case.
                    cases.append({k: int(v) for k, v in
                                  it.expand_args(spec, bits).items()})
    return cases


def check(path):
    name = os.path.splitext(os.path.basename(path))[0]
    width, height, base, ports = load(path)
    steps = header_steps(path)
    node = header_expr(path, ports) if ports else None
    rows = []
    ok = True
    combos = header_cases(path)
    if not combos:
        combos = [dict(zip(sorted(ports), values))
                  for values in itertools.product((0, 1), repeat=len(ports))] \
            if ports else [{}]
    for bits in combos:
        extra, _ = it.resolve_inputs(ports, bits) if ports else ([], {})
        result = it.execute(width, height, base + extra, max_steps=steps)
        expected, kind = expectation(name, bits, node)
        if kind == "expr":
            got = int(result["number"] != 0)
            good = got == expected and result["stopped"] is not None
            verdict = f"formula gives {expected}"
        elif kind == "truth-machine":
            halted = result["stopped"] is not None
            good = (result["number"] == expected) and (halted == (expected == 0))
            got = result["number"]
            verdict = "leaves 0 and stops" if expected == 0 else "leaves 1, never stops"
        elif kind == "fizzbuzz-tape":
            import fizzbuzz_tape as fb
            _, _, _, parts, entry, xr, _, _ = fb.emit()
            got_seq, _ = fb.decode(result["deposit"], parts, entry["A"], xr)
            good = got_seq == fb.expected()
            got = result["cells"]
            verdict = "1..15 matches FizzBuzz"
        elif kind == "fizzbuzz-arg":
            import fizzbuzz as fga
            plan = expectation.__globals__.setdefault(
                "_FIZZBUZZ_PLAN", fga.assemble())
            deposit = result["deposit"]
            words = ""
            for word, row in zip(("FIZZ", "BUZZ"), plan["rows"]):
                if int((deposit & row["glyph"]).sum()) > 500:
                    words += word
            want = fga.expected(expected)
            good = words == want
            got = expected
            verdict = f"n={expected} -> {want or '(none)'}"
        elif kind == "sayhello":
            import sayhello as sh
            from medium import disc_sum
            deposit = result["deposit"]
            total = int(deposit.sum())
            # Raise only the glyphs this case asked for. Building all 286 of
            # them with their drops takes over two minutes; this takes no time.
            glyphs = sh.glyphs_for([port for port, on in bits.items() if on])
            wanted = [glyphs[port] for port in sorted(glyphs)]
            got = total
            if not wanted:
                good = total == 0
                verdict = "nothing dropped, nothing remains"
            else:
                # The deposit is the interface between the red and the blue
                # territory, so it lands just outside the glyph, not inside it.
                union = wanted[0].copy()
                for glyph in wanted[1:]:
                    union |= glyph
                on_edge = int((deposit & (disc_sum(union, sh.OUTLINE) > 0)).sum())
                missing = sum(
                    1 for glyph in wanted
                    if int((deposit & (disc_sum(glyph, sh.OUTLINE) > 0)).sum()) < 100)
                good = total > 0 and on_edge == total and not missing
                verdict = ("every letter traced, nothing outside them"
                           if good else
                           f"{on_edge}/{total} on edge, {missing} missing")
            good &= result["stopped"] is not None
        elif kind == "word-appears":
            import fizzword_emit as fwe
            glyph = expectation.__globals__.setdefault(
                "_FIZZWORD_GLYPH", fwe.emit()[3])
            deposit = result["deposit"]
            total = int(deposit.sum())
            inside = int((deposit & glyph).sum())
            got = total
            if expected:
                good = total > 0 and inside == total
                verdict = "the word appears, nothing outside it"
            else:
                good = total == 0
                verdict = "nothing remains"
        elif kind == "never-stops":
            got = int(result["stopped"] is None)
            good = got == expected
            verdict = "keeps going" if expected else "stops"
        else:
            got = result["value"] if kind == "window" else result["number"]
            good = result["stopped"] is not None
            if expected is None:
                good &= result["cells"] > 0
                verdict = "a deposit is left"
            else:
                good &= got == expected
                verdict = f"expected {expected}"
        ok &= good
        label = name if not bits else \
            name + " " + " ".join(f"{k}={v}" for k, v in sorted(bits.items()))
        shown = "".join(str(v) for v in reversed(result["bits"]))
        rows.append((label, len(base) + len(extra), result["stopped"],
                     result["cells"], shown, result["number"],
                     verdict, good))
    return rows, ok


def main(argv):
    pattern = argv[1] if len(argv) > 1 else ""
    paths = sorted(p for p in glob.glob(os.path.join("samples", "*.drops"))
                   if pattern in os.path.basename(p))
    if not paths:
        print("nothing in samples/. Run python3 compile_sample.py or the like first")
        return 2
    print(f"{'program':>30} | {'drops':>7} {'stop':>6} {'cells':>7} |"
          f" {'output':>10} {'val':>4} | verdict")
    print("-" * 92)
    ok = True
    for path in paths:
        rows, good = check(path)
        ok &= good
        for label, count, stopped, cells, shown, number, verdict, row_ok in rows:
            print(f"{label:>30} | {count:>7} {str(stopped):>6} {cells:>7} |"
                  f" {shown:>10} {number:>4} | {'OK' if row_ok else 'NG'}"
                  f" {verdict}")
    print()
    print("verified:", "* all passed" if ok else "some failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
