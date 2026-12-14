# Sortilege: Sortle with the dictionary taken away and a population put in its place.
#
#   name := alt | alt | ...      an alt is a run of 'literal'  <prefix>  ?prefix  ~ ; its value is their concatenation
#   <prefix>   the rest, after prefix, of the name of the first expression in dictionary order whose name
#              begins with prefix (the expression itself included). No such expression: the alt fails.
#   ?prefix    requires such an expression; contributes nothing.
#   ~          the expression's own name.
#   All alts fail: the value is empty. Empty new name: the expression is removed. Another expression's
#   name: that one is removed (taken over). Turn: the expression whose name follows the new name (the
#   old name, if it was removed) in dictionary order; after the last, the first. One expression left:
#   its name is the output.
#   A dictionary is three orderings of printable ASCII: first character, second, third and later.
import sys, json, re, random, argparse, collections, os

ALPHA = "".join(chr(c) for c in range(32, 127))
TOK = re.compile(r"'([^']*)'|<([^>]*)>|\?([^\s|'<>~]+)|(~)|(\|)|(\S)")

def parse(text):
    prog = []
    for ln, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line: continue
        if ":=" not in line: raise SyntaxError(f"line {ln}: no :=")
        name, body = line.split(":=", 1)
        name = name.strip()
        if not name: raise SyntaxError(f"line {ln}: empty name")
        if any(c not in ALPHA and c != "\t" for c in line): raise SyntaxError(f"line {ln}: not printable ASCII")
        if any(n == name for n, _ in prog): raise SyntaxError(f"line {ln}: {name!r} twice")
        alts, cur = [], []
        for m in TOK.finditer(body):
            lit, ref, test, me, bar, junk = m.groups()
            if junk is not None: raise SyntaxError(f"line {ln}: unexpected {junk!r}")
            if bar: alts.append(cur); cur = []
            elif lit is not None: cur.append(("lit", lit))
            elif ref is not None: cur.append(("ref", ref))
            elif test is not None: cur.append(("test", test))
            else: cur.append(("me", None))
        alts.append(cur)
        prog.append((name, alts))
    return prog

def key(name, dna):
    return tuple(dna[min(i, 2)].index(c) if c in dna[min(i, 2)] else 999 for i, c in enumerate(name))

def run(prog, dna, budget, trace=False):
    """(output or None if it did not halt within budget, turns, trace lines)"""
    exprs = [[n, alts] for n, alts in prog]
    if not exprs: return "", 0, []
    lines = []
    cur = min(exprs, key=lambda e: key(e[0], dna))
    steps = 0
    while True:
        if len(exprs) <= 1:
            return (exprs[0][0] if exprs else ""), steps, lines
        if steps >= budget: return None, steps, lines
        old = cur[0]
        value = None
        for alt in cur[1]:
            parts, ok = [], True
            for kind, arg in alt:
                if kind == "lit": parts.append(arg)
                elif kind == "me": parts.append(cur[0])
                elif kind == "test":
                    if not any(e[0].startswith(arg) for e in exprs): ok = False; break
                else:
                    cands = [e for e in exprs if e[0].startswith(arg)]
                    if not cands: ok = False; break
                    parts.append(min(cands, key=lambda e: key(e[0], dna))[0][len(arg):])
            if ok: value = "".join(parts); break
        if value is None: value = ""
        note = ""
        if value == "":
            exprs.remove(cur); note = "removed"
        else:
            for e in exprs:
                if e is not cur and e[0] == value:
                    exprs.remove(e); note = f"takes over {e[0]!r}"; break
            cur[0] = value
        steps += 1
        if trace: lines.append(f"{steps:4d}  {old!r} -> {value!r}  {note}")
        if not exprs: continue
        k = key(value if value != "" else old, dna)
        later = [e for e in exprs if key(e[0], dna) > k]
        cur = min(later, key=lambda e: key(e[0], dna)) if later else min(exprs, key=lambda e: key(e[0], dna))

def fresh_pool(seed, size):
    rng = random.Random(seed)
    def perm():
        l = list(ALPHA); rng.shuffle(l); return "".join(l)
    return {"seed": seed, "size": size, "generation": 0, "history": [],
            "dna": [[perm(), perm(), perm()] for _ in range(size)]}

def breed(survivors, size, rng):
    new = [list(d) for d in survivors]
    while len(new) < size:
        a, b = rng.choice(survivors), rng.choice(survivors)
        child = [a[i] if rng.random() < 0.5 else b[i] for i in range(3)]
        if rng.random() < 0.8:
            i = rng.randrange(3); l = list(child[i]); x, y = rng.randrange(len(l)), rng.randrange(len(l))
            l[x], l[y] = l[y], l[x]; child[i] = "".join(l)
        new.append(child)
    return new

def generation(pool, prog, budget, label):
    rng = random.Random(pool["seed"] * 1000003 + pool["generation"])
    outs = [run(prog, dna, budget)[0] for dna in pool["dna"]]
    survivors = [d for d, o in zip(pool["dna"], outs) if o is not None]
    counts = collections.Counter(o for o in outs if o is not None)
    pool["generation"] += 1
    pool["history"].append(label)
    if survivors:
        pool["dna"] = breed(survivors, pool["size"], rng)
    return len(survivors), counts

def main():
    ap = argparse.ArgumentParser(description="Sortilege: run a program against the pool of dictionaries, one generation per run")
    ap.add_argument("program", nargs="?")
    ap.add_argument("--pool", default="pool.json", help="the pool file (default pool.json in the current directory)")
    ap.add_argument("--fresh", action="store_true", help="start from a new pool")
    ap.add_argument("--seed", type=int, default=1, help="seed of a new pool")
    ap.add_argument("--size", type=int, default=100, help="dictionaries in a new pool")
    ap.add_argument("-g", "--generations", type=int, default=1, help="generations to run")
    ap.add_argument("-b", "--budget", type=int, default=1000, help="turns before a dictionary is judged not to halt")
    ap.add_argument("--trace", action="store_true", help="run once under the pool's first dictionary and show the turns")
    ap.add_argument("--turns", type=int, default=30, metavar="N", help="turns shown by --trace")
    ap.add_argument("--show", action="store_true", help="show what the pool has been through and its first dictionaries")
    a = ap.parse_args()
    if a.fresh or not os.path.exists(a.pool):
        pool = fresh_pool(a.seed, a.size)
    else:
        pool = json.load(open(a.pool))
    if a.show:
        print(f"generation {pool['generation']}, seed {pool['seed']}, {len(pool['dna'])} dictionaries")
        print("has been through:", " ".join(pool["history"]) if pool["history"] else "nothing")
        letters = "abcdefghijklmnopqrstuvwxyz"
        for d in pool["dna"][:5]:
            print("first characters in the order", "".join(c for c in d[0] if c in letters))
        return
    if not a.program: ap.error("program required")
    prog = parse(open(a.program, encoding="utf-8").read())
    if a.trace:
        out, steps, lines = run(prog, pool["dna"][0], a.budget, trace=True)
        print("\n".join(lines[:a.turns] + ([f"      ... {len(lines)} turns"] if len(lines) > a.turns else [])))
        print("output:", repr(out) if out is not None else "did not halt"); return
    for _ in range(a.generations):
        n, counts = generation(pool, prog, a.budget, os.path.basename(a.program))
        tally = " ".join(f"{o!r}:{c}" for o, c in counts.most_common())
        if counts:
            print(f"generation {pool['generation']:3d}  survived {n:3d}/{pool['size']}  answer {counts.most_common(1)[0][0]!r}  tally {tally}")
        else:
            print(f"generation {pool['generation']:3d}  survived   0/{pool['size']}  extinct")
    json.dump(pool, open(a.pool, "w"), ensure_ascii=False)

if __name__ == "__main__":
    main()
