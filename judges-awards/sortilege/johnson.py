# johnson.py [n [size]]: n judges, run in turn, take a pool round 2n corners of the hypercube.
# n pairs of characters, xa xb, yc yd, ve vf, ..., make a corner of n bits, x first, 1 for a pair
# reversed. The corners 00..0, 10..0, 110..0, ..., 11..1, 01..1, ..., 0..01 make a cycle of 2n in
# which each step reverses one pair. Judge k halts only on the corner k+1 steps round and on its
# complement, n steps further. Each run of a judge keeps the lots that stand on its corners and
# breeds the pool back from them; some of the children are already a step ahead, and the next
# judge keeps those. Where a judge finds no one, some of the pool is killed on a pair of letters
# nobody uses, so that children are bred, and the judge is tried again. The judges have period n,
# the pool period 2n. Deterministic; the budget is 200 turns, which the judges never need. The
# three judges for n = 3 are also in examples/, as j0.txt, j1.txt and j2.txt.
import sys, itertools, random, pool

n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
SIZE = int(sys.argv[2]) if len(sys.argv) > 2 else 1000
SEED, BUDGET, TRIES, LAPS = 1, 200, 20, 2
PREFIX, PAIR = "xyvwu"[:n], ["ab", "cd", "ef", "gh", "ik"][:n]
CYCLE = ["1" * i + "0" * (n - i) for i in range(n)] + ["0" * i + "1" * (n - i) for i in range(n)]

def corners(k): return [CYCLE[(k + 1) % (2 * n)], CYCLE[(k + 1 + n) % (2 * n)]]
def judge(k):
    name = lambda bits: "j" + "".join(PAIR[i][int(b)] for i, b in enumerate(bits))
    j = "j := " + " | ".join(f"'z' ?{name(c)}" for c in corners(k)) + " | 'z' ?z | 'j' " + " ".join(f"<{p}>" for p in PREFIX) + "\n"
    return j + "".join(f"{PREFIX[i]}{l} := '' ?z | ~\n" for i in range(n) for l in PAIR[i])
def corner(dna): return "".join("01"[dna[1].index(l1) < dna[1].index(l0)] for l0, l1 in PAIR)
def report(pl, k, note):
    count = {}
    for d in pl["dna"]: c = corner(d); count[c] = count.get(c, 0) + 1
    here = "  ".join(f"{c} {count[c]:4d}" for c in corners(k) if count.get(c, 0) * 50 >= SIZE)
    ahead = sum(count.get(c, 0) for c in corners((k + 1) % n))
    print(f"generation {pl['generation']:3d}  {here:{2 * n + 12}s}  {note}; {ahead} a step ahead", flush=True)

letters = [c for c in "abcdefghiklmnoprstuw0123456789" if c not in PREFIX + "jqz"]
culls = list(itertools.combinations(letters, 2)); random.Random(SEED).shuffle(culls); culls = iter(culls)
def cull(pl):
    p, q = next(culls); pool.generation(pl, pool.parse(f"{q} := '!'\n{p} := '{q}'\n"), BUDGET, f"cull {p}{q}")

pl = pool.fresh_pool(SEED, SIZE)
for step in range(LAPS * 2 * n):
    k = step % n; prog = pool.parse(judge(k)); tries = 0
    while True:
        tries += 1
        found = pool.generation(pl, prog, BUDGET, f"j{k}")[0]
        if found or tries == TRIES: break
        cull(pl)
    if not found: print(f"generation {pl['generation']:3d}  j{k} found no one in {TRIES} tries"); break
    report(pl, k, f"j{k} found {found} after {tries} {'try' if tries == 1 else 'tries'}")
