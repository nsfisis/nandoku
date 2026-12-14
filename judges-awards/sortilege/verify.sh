#!/bin/sh
# Runs the examples from fresh pools and checks the answers. Prints ALL OK at the end.
set -u
cd "$(dirname "$0")"
P="python3 pool.py"
ok=1
check() { exp="$1"; shift; out=$("$@" | tail -1); echo "$out"
  ans=$(printf '%s\n' "$out" | sed -n "s/.*answer '\([^']*\)'.*/\1/p"); [ "$ans" = "$exp" ] || { echo "   expected answer '$exp'"; ok=0; }; }
rm -f pool.json
echo "== hello: every dictionary halts"; check 'Hello, world!' $P --fresh examples/hello.txt
echo "== trap: only dictionaries with z before a halt; one generation later all of them do"; check a $P --fresh -g 2 examples/trap.txt
echo "== race on a fresh pool: both answers occur"; out=$($P --fresh examples/race.txt); echo "$out"
  { printf '%s\n' "$out" | grep -q "'a':" && printf '%s\n' "$out" | grep -q "'z':"; } || { echo "   expected both a and z"; ok=0; }
echo "== race after trap: a"; $P --fresh -g 3 examples/trap.txt >/dev/null; check a $P examples/race.txt
echo "== race after trap2: z"; $P --fresh -g 3 examples/trap2.txt >/dev/null; check z $P examples/race.txt
echo "== fib on a fresh pool: several answers"; out=$($P --fresh examples/fib.txt); echo "$out"
  n=$(printf '%s\n' "$out" | grep -o "'bI*':" | wc -l); [ "$n" -ge 2 ] || { echo "   expected several answers"; ok=0; }
echo "== fib_trap: only dictionaries that read n t a b halt"; check b.IIIIIIII $P --fresh examples/fib_trap.txt
echo "== fib after fib_trap: 8"; check bIIIIIIII $P examples/fib.txt
echo "== collatz: a 2-tag system; every dictionary halts with the same answer"; out=$($P --fresh examples/collatz.txt); echo "$out"
  { printf '%s\n' "$out" | grep -q "survived 100/100" && printf '%s\n' "$out" | grep -q "answer 'ra'"; } || { echo "   expected 100/100 and ra"; ok=0; }
echo "== fib_wait: every dictionary halts, 8"; out=$($P --fresh examples/fib_wait.txt); echo "$out"
  { printf '%s\n' "$out" | grep -q "survived 100/100" && printf '%s\n' "$out" | grep -q "answer 'b.IIIIIIII'"; } || { echo "   expected 100/100 and b.IIIIIIII"; ok=0; }
echo "== seed 28: fib_trap extinct on a fresh pool, alive once the pairs find a mutant"; out=$($P --fresh --seed 28 examples/fib_trap.txt); echo "$out"
  printf '%s\n' "$out" | grep -q extinct || { echo "   expected extinct"; ok=0; }
  for p in train_nt train_ta train_ab train_ab; do $P examples/$p.txt >/dev/null; done; check b.IIIIIIII $P examples/fib_trap.txt
echo "== fib after being raised n t a b: 8"; $P --fresh examples/train_nt.txt >/dev/null
  for i in 1 2 3; do for p in train_ta train_ab train_nt; do $P examples/$p.txt >/dev/null; done; done; check bIIIIIIII $P examples/fib.txt
echo "== fib after being raised n t b a: 16, and its mirror pow: 8"; $P --fresh examples/train_nt.txt >/dev/null
  for i in 1 2 3; do for p in train_tb train_ba train_nt; do $P examples/$p.txt >/dev/null; done; done; check bIIIIIIIIIIIIIIII $P examples/fib.txt; check aIIIIIIII $P examples/pow.txt
echo "== two machines: 8 and 16, and the first is extinct on the second's upbringing"; rm -f one.json two.json
  $P --pool one.json --fresh examples/train_nt.txt >/dev/null; for i in 1 2 3; do for p in train_ta train_ab train_nt; do $P --pool one.json examples/$p.txt >/dev/null; done; done
  $P --pool two.json --fresh examples/train_nt.txt >/dev/null; for i in 1 2 3; do for p in train_tb train_ba train_nt; do $P --pool two.json examples/$p.txt >/dev/null; done; done
  check bIIIIIIII $P --pool one.json examples/fib.txt; check bIIIIIIIIIIIIIIII $P --pool two.json examples/fib.txt
  out=$($P --pool one.json examples/train_ba.txt); echo "$out"; printf '%s\n' "$out" | grep -q extinct || { echo "   expected extinct"; ok=0; }; rm -f one.json two.json
echo "== the three judges: each halts, with z, under some of a fresh pool"
  for k in 0 1 2; do check z $P --fresh examples/j$k.txt; done
echo "== fib after being raised b a t n: 32"; $P --fresh examples/train_ba.txt >/dev/null
  for i in 1 2 3; do for p in train_at train_tn train_ba; do $P examples/$p.txt >/dev/null; done; done; check bIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIII $P examples/fib.txt
rm -f pool.json
[ $ok = 1 ] && echo ALL OK || { echo FAILED; exit 1; }
