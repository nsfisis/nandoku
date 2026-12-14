# Sortilege

A program in this language has no output of its own. It has an output given what the interpreter has been through.

Every program is a polyglot in this one language. The interpreter reads it in
a hundred dialects at once and answers with the reading more of them agree on
than on any other, and which hundred dialects it speaks depends on what it has
read before.

`examples/fib.txt` was written to compute fib(5), which is 8 if fib(0) and
fib(1) are 1. A number is a run of I's; n is five, a and b are one, t is nothing
yet; a round was meant to be t = a, a = b, b = t + b; and b, the one line left
at the end, was meant to be 8. Here it is, four lines:

```
nIIIII := 'n' <nI> | ''
t := 't' <a> ?nI | ''
aI := 'a' <b> ?nI | ''
bI := 'b' <t> <b> | ~
```

```
$ python3 pool.py --fresh examples/fib.txt
generation   1  survived 100/100  answer 'bIIIIIIIIIIIII'  tally 'bIIIIIIIIIIIII':30 'bIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIII':26 'bIIIIIIII':24 'bIIIIIIIIIIIIIIII':20
```

Thirteen, by plurality. The lines of a program are taken in dictionary order,
and the interpreter has not one dictionary but a hundred, its hundred dialects:
30 of them make the program come out as 13 I's, 26 make it 32, 24 make it 8 and
20 make it 16. None of the four is noise. 8 and 13 are fib(5) and fib(6), 16 and 32
are two to the fourth and to the fifth: the four lines are the Fibonacci
recurrence in some dialects and the doubling one in others, run four times or
five. Now run one other program before it, once, and run it again:

```
$ python3 pool.py --fresh examples/fib_trap.txt
generation   1  survived   4/100  answer 'b.IIIIIIII'  tally 'b.IIIIIIII':4
$ python3 pool.py examples/fib.txt
generation   2  survived 100/100  answer 'bIIIIIIII'  tally 'bIIIIIIII':100
```

Eight, unanimously. The other program halts under four of the hundred
dictionaries and under no other; the four survive it, the ninety-six do not,
and the hundred are bred back from the four. Raise the interpreter instead, as
one raises a child, on three two-line programs, ten runs in all, and fib.txt
is sixteen, unanimously: the same four lines, read in the order that upbringing
leaves them, doubling where before they added. `verify.sh` runs both
upbringings, and two more. The program has not changed, and it takes no input.
What has changed is `pool.json`, which is what the interpreter remembers of
everything it has run so far.

Sortilege is divination by lots: a card drawn from a pack, a slip drawn from a
bowl, and read as an answer. The word is *sors*, a lot, and *legere*, to read.
*Sors* is also where *sort* comes from; a sort was a lot, a share allotted,
before it was a kind. Sortle, Scott Feeney's language of 2005 that this one is
built on, sorts its expressions and reads them in that order. This language
draws the order it reads by, and reads the program by it. Sort and sortilege
are the same word, and the lots are not drawn but bred.

## Running it

Python 3, standard library only.

```
python3 pool.py PROGRAM             # one generation, against pool.json in the current directory
python3 pool.py --fresh PROGRAM     # start from a new pool (seed 1, 100 dictionaries; --seed N, --size N)
python3 pool.py --pool FILE PROGRAM # against another pool file: another machine
python3 pool.py -g 5 PROGRAM        # five generations
python3 pool.py -b 5000 PROGRAM     # 5000 turns before a dictionary is judged not to halt (default 1000)
python3 pool.py --trace PROGRAM     # run once under the pool's first dictionary and show the turns (--turns N)
python3 pool.py --show              # what the pool has been through, and its first dictionaries, letters only
sh verify.sh                        # the examples, from fresh pools; ends with ALL OK; removes pool.json
docker build -t sortilege . && docker run --rm sortilege     # verify.sh again, on Ubuntu 24.04
python3 johnson.py                  # three judges take a fresh pool of a thousand twice round six corners; under a minute
python3 johnson.py 4                # four judges, eight corners of a four-dimensional face; about a minute (johnson.py N SIZE for other pools)
```

## The language

A program is a bag of expressions, one per line, `name := alternatives`, the
alternatives separated by `|`; blank lines are skipped, and `#` begins a comment
that runs to the end of the line, so neither a name nor a literal can contain
a `#`. An alternative is a run of pieces:

| piece | value |
|---|---|
| `'text'` | the text |
| `<p>` | the rest, after `p`, of the name of the first expression in dictionary order whose name begins with `p`; the expression whose turn it is counts too. No such expression: the alternative fails |
| `?p` | nothing; but the alternative fails unless some name begins with `p` |
| `~` | the expression's own name |

An expression's value is the concatenation of the pieces of its first alternative
that does not fail; if every alternative fails, the empty string. The value
becomes the expression's new name. If it is empty, the expression is removed. If
it is the name of another expression, that expression is removed: the newcomer
takes it over. Nothing else ever happens to an expression.

Turns go by dictionary order. The first expression in dictionary order goes
first; after an expression has taken its new name, the turn passes to the
expression whose name comes next after that name (after its old name, if it
was removed), and after the last, to the first; as names change, a cycle can
skip an expression or come round to one again. When one expression is left,
its name is the output and the program halts. If none is left, the output is
empty.

That is Sortle, with its regular expressions replaced by a prefix and its
remainder, and `?` and `~` added. Names are the only data, prefixes the only way
to read them and concatenation the only way to write them, so a number is a run
of I's, `<nI>` is one less than n, and `<t> <b>` is t plus b.

## The dictionary

Nothing above says what dictionary order is. In Sortle it is ASCII. Here a
dictionary is three orderings of the 95 printable ASCII characters: one that
decides the first character of a name, one for the second, and one for the third
and every character after it, so that a dictionary can hold one opinion of a
character at the head of a name and another further in; a name that is a prefix
of another comes first. There are 95!³ dictionaries.

An ordering is fixed by saying, for each of the 4465 pairs of characters, which
comes first, so a dictionary is a corner of a hypercube of 4465 dimensions,
three times over: one of the corners whose precedences are consistent with one
another. A two-line program that halts only with one character before another
(there are several below) keeps one half of that cube. fib_trap.txt, which
wants six precedences at once, keeps a sixty-fourth of the corners but a
twenty-fourth of the dictionaries, since only 24 of the 64 ways to set six
precedences among four characters are orderings. A mutation, which swaps two
characters, flips their precedence and theirs with everything between them: one
edge of the cube when they are neighbours, a stride across many when they are
not. A pool
is a hundred corners, a hundred lots; running a program keeps the ones on one
side of a cut and breeds the rest back from them. The genetic algorithm runs on
the hypercube. Most of the examples here reach only the first of the three
orderings, so a mutation that lands in the second or the third changes nothing
they can see; the judges, further down, read the second. The interpreter does
not have one dictionary. It has a hundred.

## The pool

`pool.json` holds a seed, a generation counter, the names of the programs it has
been run on, and a hundred dictionaries. Running a program is one generation:

1. Every dictionary runs the program, with a budget of 1000 turns (`-b`).
2. The dictionaries under which the program halted survive. The others are discarded.
3. The answer is the output most survivors agree on. The tally is printed.
4. The pool is refilled to a hundred with children of survivors: each of the
   three orderings from one parent or the other, and, four times in five, two
   characters of one ordering swapped. The random numbers come from a generator
   seeded with the pool's seed and generation, so the same pool and the same
   program always make the same next pool.
5. If nothing halted, the dictionaries are left as they were, the generation is
   still counted, and the answer is `extinct`.

The only fitness is halting. The interpreter never compares an output with
anything, and it never knows that a program does not halt. All it can notice is
that no dictionary made the program halt within the budget, and it reports that
not as a verdict on the program but as an extinction.

## Reading the examples

`examples/hello.txt` is two lines that halt with `Hello, world!` under every
dictionary: a program that does not care how it is read.

`examples/collatz.txt` does not care either, and it computes. A name is a
queue: `<p>` takes characters off its front, a literal puts characters on its
back, and that is a tag system. Its first line is the 2-tag system a → bc,
b → a, c → aaa, with an alternative for each two characters that can stand at
the front of the queue; it takes a run of n a's to n/2 of them, or to
(3n+1)/2. From seven it goes 11, 17, 26, 13, 20, 10, 5, 8, 4, 2, 1; then it
renames itself r followed by what is left of the queue, and the second line,
which was waiting for an r, removes itself. No other name begins with q, so no
dictionary can read it differently, and all hundred answer `ra`.

`examples/trap.txt`:

```
a := 'q'
z := 'a'
```

Under a dictionary that puts z before a, z goes first, renames itself `a`, takes
a over, is alone, and the output is `a`. Under a dictionary that puts a first, a
renames itself `q`; z then renames itself `a` and finds no a to take over; and
`q` and `a` rename themselves to themselves from then on:

```
$ python3 pool.py --fresh --trace --turns 4 examples/trap.txt
   1  'a' -> 'q'  
   2  'z' -> 'a'  
   3  'q' -> 'q'  
   4  'a' -> 'a'  
      ... 1000 turns
output: did not halt
```

On a fresh pool 51 dictionaries survive; one generation later all hundred put z
before a, because their parents did and no child's mutation undid it. This is
the only kind of correctness the language has: a program has one meaning only
when every order that would give it another fails to halt.

`examples/race.txt`, `a := 'z'` and `z := 'a'`, halts either way: whichever goes
first takes the other over, and the output is the name it took. Since every
dictionary halts, halting selects nothing, and a fresh pool answers a, 51 to
49. After trap.txt it answers a, 100 to 0; after trap2.txt, which is trap.txt
with the letters exchanged, z.

`examples/fib.txt` has four expressions whose names begin with n, t, a and b, so
only the first of the three orderings matters, and the 24 orders of four letters
fall into four numbers. n is a counter and removes itself at zero; t copies a
and a copies b while a count is left, and b becomes t and b while there is a t;
then t and a remove themselves and b is alone. Read in the order n t a b, a
round is t = a, a = b, b = t + b, the count goes down before each round, four
rounds are run, and b is 8. Read t, a, b in that cyclic order and a round is a
Fibonacci step; read t, b, a and t hands b its own last value back, so b
doubles; n before t gives four rounds, t before n five: 8, 13, 16, 32. Each of
the four is the same lines read honestly. For a count of n they are fib(n),
fib(n+1), 2^(n-1) and 2^n: the Fibonacci recurrence or the doubling one, run
n - 1 times or n. Try it: make the first line `nIIIIIIII := 'n' <nI> | ''`,
eight I's, and a fresh pool says 55 by plurality, with 256, 34 and 128 behind
it.

`examples/pow.txt` is fib.txt with a and b exchanged. To exchange two letters
in a program is to exchange them in the dictionary, so a pool that reads
fib.txt as 8 reads pow.txt as 16, and a pool that reads fib.txt as 16 reads
pow.txt as 8: what makes one program Fibonacci makes its mirror powers of two.

`examples/fib_trap.txt` is the same four lines written trap-style:

```
n.IIIII := 'n,I' <n.II> ?t. ?a. ?b. | 'n.I' <n,II> ?t, ?a, ?b, | '' ?n. ?t. ?a. ?b. | '' ?n, ?t, ?a, ?b, | 'n!'
t. := 't,' <a.> ?n, | 't.' <a,> ?n. | 't!' ?n | ''
a.I := 'a,' <b.> ?n, ?t, | 'a.' <b,> ?n. ?t. | 'a!' ?n | ''
b.I := 'b,' <t,> <b.> ?n, ?a, | 'b.' <t.> <b,> ?n. ?a. | 'b!'
```

Every name carries the parity of a round in its second character, `.` or `,`:
n's is the round's, and the other three catch up with it in turn, each taking
n's parity as it moves. n turns its parity over and drops an I only when t, a
and b carry its current parity, that is, have finished the round; at its last I
it removes itself, again only then. t copies a only while a still carries the
old parity. a copies b only after t has moved. b adds t to itself only after a
has. An expression whose turn comes when the state is not the one it expects
renames itself `n!`, `t!`, `a!` or `b!`, a poison from which nothing returns:

```
$ python3 pool.py --fresh --trace --turns 5 examples/fib_trap.txt
   1  'n.IIIII' -> 'n,IIII'  
   2  'a.I' -> 'a!'  
   3  'b.I' -> 'b!'  
   4  't.' -> 't!'  
   5  'n,IIII' -> 'n!'  
      ... 1000 turns
output: did not halt
```

Of the 24 orders, one halts. Four dictionaries in a fresh pool read n t a b,
every child of theirs happens to, and that is the upbringing fib.txt got at the
top of this file. Its effect reaches past fib.txt: race.txt, about which
fib_trap.txt has nothing to say, answers a 77 to 23 on the pool fib_trap.txt
leaves, where a fresh pool said 51 to 49. Four founders, and their opinions
about z came with them.

`examples/fib_wait.txt` is fib_trap.txt with its four poison pieces replaced by
`~`: an expression whose turn comes too early waits instead of refusing. It
halts under all 24 orders, with 8 under each, and a pool learns nothing from
it. The difference between a program that waits for its turn and one that will
not be read out of turn is one piece per line.

The `train_*.txt` files are trap.txt in other letters: train_nt.txt halts only
with n before t, and so on. train_nt.txt from a fresh pool, then train_ta.txt,
train_ab.txt and train_nt.txt three times over, ten runs, raise the pool to
read fib.txt as 8, as fib_trap.txt does in one run;
train_nt.txt, train_tb.txt and train_ba.txt, the same way, raise it to read
fib.txt as 16, and train_ba.txt, train_at.txt and train_tn.txt to read it as
32, which `verify.sh` checks too; `--show` shows what the second upbringing has
done to the pool, lower-case letters only:

```
$ python3 pool.py --show
generation 10, seed 1, 100 dictionaries
has been through: train_nt.txt train_tb.txt train_ba.txt train_nt.txt train_tb.txt train_ba.txt train_nt.txt train_tb.txt train_ba.txt train_nt.txt
first characters in the order usohkdpmzgjwntlbqcfivaerxy
first characters in the order hntbfjpckvsyegwuolmqaixrzd
first characters in the order uhzfkcexymgqvpntsodwbjilra
first characters in the order nlvukticjgoqmbzyprxadhfews
first characters in the order usohkdpmzgjwntlbqcfivaerxy
```

n before t before b before a, in these five and in the other ninety-five; and
every one of them reads fib.txt as 16.

Selection only concentrates what a pool has. Seed 28 is a fresh pool in which
no lot reads n t a b:

```
$ python3 pool.py --fresh --seed 28 examples/fib_trap.txt
generation   1  survived   0/100  extinct
$ python3 pool.py examples/train_nt.txt
generation   2  survived  47/100  answer 't'  tally 't':47
$ python3 pool.py examples/train_ta.txt
generation   3  survived  23/100  answer 'a'  tally 'a':23
$ python3 pool.py examples/train_ab.txt
generation   4  survived   1/100  answer 'b'  tally 'b':1
$ python3 pool.py examples/train_ab.txt
generation   5  survived  99/100  answer 'b'  tally 'b':99
$ python3 pool.py examples/fib_trap.txt
generation   6  survived  99/100  answer 'b.IIIIIIII'  tally 'b.IIIIIIII':99
```

fib_trap.txt is extinct on it. The pool is then taught the pairs one at a time,
and the third pair finds one lot. It is not one of the hundred the pool started
with, none of which read n t a b, and not a crossing of any of them, since a
child takes each ordering whole from a parent. It is a child whose two swapped
characters happened to put a before b. It was there before train_ab.txt asked;
the asking only showed it. Its descendants are the pool, and fib_trap.txt halts
under them. It does not always go so well. Mutation happens only in children,
and children are bred only where lots die. On seed 2 no such child turns up:
train_ab.txt is extinct, and extinction leaves the dictionaries as they were;
the other two pairs, which every lot now passes, kill none and breed none; the
pool is stuck until a program on other letters kills some of it. On seed 16 the
child that reads a before b has lost t before a on the way, and train_ta.txt is
extinct on its descendants.

## Reading the dictionary, and going round a face of it

Programs can steer a pool as well as narrow it. `<p>` reads the first name in
dictionary order that begins with p, so a program can read its own dictionary,
and three programs that do, run in turn, walk a pool round a cycle of six
settings of it, the cycle of a Johnson counter. `examples/j0.txt` is the first
of them, a judge:

```
j := 'z' ?jbce | 'z' ?jadf | 'z' ?z | 'j' <x> <y> <v>
xa := '' ?z | ~
xb := '' ?z | ~
yc := '' ?z | ~
yd := '' ?z | ~
ve := '' ?z | ~
vf := '' ?z | ~
```

xa and xb share a first character, so which of them comes first is the second
ordering's business, and `<x>` says which; `<y>` and `<v>` do the same for yc
and yd, ve and vf. j reads the three into its own name: jace if every pair is
in the order written, jbdf if every pair is reversed, and so on, eight names in
all. Call such a setting a corner, and write it as a bit per pair, x first, 1
for a pair reversed. j0.txt halts on two corners, 100 and 011, a corner and its
complement: there j, finding its own name, becomes z, stays z by its third
alternative, and the pair lines, which were waiting for a z, remove themselves.
On the other six corners j reads the same name again for ever, and the pair
lines go on waiting. j1.txt halts on 110 and 001, j2.txt on 111 and 000.

The three pairs are three coordinates of the hypercube, and their eight corners
are a cube, the hypercube seen in those three coordinates. Six of them make a
cycle in which each step reverses one pair: 000, 100, 110, 111, 011, 001, and
round again. Run j0, j1, j2, j0 and so on. Say the pool stands on 100, kept by
j0, and j1 is run. Of the three neighbours of 100, the one behind, 000, is a
corner only j2 halts on; the one off the cycle, 101, no judge halts on; the one
ahead, 110, is j1's. It is the same at every corner: the judge that halts on
the corner behind is the one before last. So each judge lets a pool out of its
corner by one edge, forward. `johnson.py` does this to a fresh pool of a
thousand:

```
$ python3 johnson.py
generation   1  100  541  011  450  j0 found 229 after 1 try; 3 a step ahead
generation   2  110  673  001  318  j1 found 3 after 1 try; 1 a step ahead
generation   3  111  991            j2 found 1 after 1 try; 2 a step ahead
generation   4  011  988            j0 found 2 after 1 try; 2 a step ahead
generation   5  001  988            j1 found 2 after 1 try; 6 a step ahead
generation   6  000  988            j2 found 6 after 1 try; 5 a step ahead
generation   7  100  980            j0 found 5 after 1 try; 4 a step ahead
generation   8  110  755  001  234  j1 found 4 after 1 try; 5 a step ahead
generation   9  111  578  000  408  j2 found 5 after 1 try; 4 a step ahead
generation  10  011  984            j0 found 4 after 1 try; 9 a step ahead
generation  11  001  990            j1 found 9 after 1 try; 5 a step ahead
generation  12  000  988            j2 found 5 after 1 try; 1 a step ahead
```

Each line shows the corners of the judge just run that hold at least a fiftieth
of the pool, with their counts, and how many lots stand already on a corner of
the next judge. A run of a judge keeps the lots that stand on its corners and
breeds the thousand back from them, and of the children a few, three in the
first line, have had a pair reversed by their mutation and stand a step ahead.
They are all the next judge finds, and the pool is bred from them in turn:
every step after the first is a bottleneck of a handful, and the number a step
ahead in one line is the number found in the next. The first judge keeps the
lots of a fresh pool that happen to stand on its two corners, about a quarter,
and they are two flocks half the cycle apart, since the two corners of a judge
are opposite. They go round together under two judges. After the second only
one child stood ahead, a child of the flock at 110, and the third judge found
it alone. At generation 8 a second flock is back: of the four lots j1 found
there, one stood on 001, the complement, and its descendants last two steps.
The complement is the one way a pool can leave a corner other than forward: it
is two pairs away, and a single swap can reverse two pairs, when it exchanges a
character of one pair with a character of another across their partners.

The judges have a period of three and the pool a period of six: the pool
itself keeps one bit of the phase. Two judges could not do it: the judge being
run would also be the judge before last, and would let the pool back as readily
as on. More pairs do it better. `johnson.py 4` takes four pairs and four
judges, each halting on the next corner and its complement, round eight
corners; the complement is then three pairs away, out of reach of one swap, and
after the first step there is one flock:

```
$ python3 johnson.py 4
generation   1  1000  522  0111  467  j0 found 110 after 1 try; 1 a step ahead
generation   2  1100  986             j1 found 1 after 1 try; 1 a step ahead
generation   3  1110  983             j2 found 1 after 1 try; 2 a step ahead
generation   4  1111  981             j3 found 2 after 1 try; 4 a step ahead
generation   5  0111  984             j0 found 4 after 1 try; 4 a step ahead
generation   6  0011  989             j1 found 4 after 1 try; 2 a step ahead
generation   7  0001  984             j2 found 2 after 1 try; 7 a step ahead
generation   8  0000  989             j3 found 7 after 1 try; 4 a step ahead
generation   9  1000  997             j0 found 4 after 1 try; 0 a step ahead
generation  12  1100  985             j1 found 4 after 2 tries; 2 a step ahead
generation  13  1110  984             j2 found 2 after 1 try; 3 a step ahead
generation  14  1111  984             j3 found 3 after 1 try; 4 a step ahead
generation  15  0111  980             j0 found 4 after 1 try; 5 a step ahead
generation  16  0011  981             j1 found 5 after 1 try; 4 a step ahead
generation  17  0001  985             j2 found 4 after 1 try; 2 a step ahead
generation  18  0000  980             j3 found 2 after 1 try; 4 a step ahead
```

Four judges, eight corners. At generation 9 no child was ahead, and the next
judge found no one: generation 10 is its failed try and generation 11 a cull.
`johnson.py` culls the pool on two first characters that no judge uses, so that
children are bred, and tries the judge again. A cull of a pool so inbred kills
nearly all or nearly none; this one left five of the thousand, and among their
children four were ahead. What sets the pace is how many children are bred and
how often a mutation reverses the pair wanted: three or four times in a
thousand. A pool of a hundred breeds too few. `python3 johnson.py 3 100` takes
three steps, finds at the third that no child is ahead, and in twenty tries
breeds none that is. `johnson.py` gives each dictionary 200 turns, not 1000; a
judge needs fewer than thirty.

## What this is

Two things are missing from a program in this language: the order in which its
lines are evaluated, and the history of the machine that evaluates them. Sortle
put the first in ASCII and had no second. Here the order lives in a dictionary,
the dictionary lives in a population, and the population is whatever survived
the programs that were run before. A program is written as a bag and run as a
bag, and whether it means 8 or 16 is decided by how the interpreter was brought
up.

- Given `pool.json`, everything is determined: a run under a dictionary uses no
  randomness, the breeding is seeded, and two machines with the same pool give
  the same answer to the same program. To make an answer reproducible, ship the
  pool with the program. Every sequence in `verify.sh` starts from `--fresh`.
- Two machines with different pasts are two readers. Raise one on train_nt,
  train_ta and train_ab, the other on train_nt, train_tb and train_ba, and send
  both fib.txt:

  ```
  $ python3 pool.py --pool one.json examples/fib.txt
  generation  11  survived 100/100  answer 'bIIIIIIII'  tally 'bIIIIIIII':100
  $ python3 pool.py --pool two.json examples/fib.txt
  generation  11  survived 100/100  answer 'bIIIIIIIIIIIIIIII'  tally 'bIIIIIIIIIIIIIIII':100
  $ python3 pool.py --pool one.json examples/train_ba.txt
  generation  12  survived   0/100  extinct
  ```

  Eight and sixteen, and neither is wrong; and the first machine cannot so much
  as run the second's upbringing. What the two share is not a semantics but a
  pragmatics, and the only way to be read alike is to have been raised alike,
  which is what shipping the pool does.
- A program has one meaning on every machine only if no order halts with
  another. Either the orders agree, as in fib_wait.txt and collatz.txt, and a
  pool learns nothing from the program; or the others never halt, as in
  trap.txt and fib_trap.txt, and halting being the only fitness, the program
  raises the pool. fib.txt does neither: its other orders halt with other
  numbers, each an honest reading of the same lines, which is why a pool has to
  be raised before it says one thing. The parity guard of fib_trap.txt looks
  general enough for any program whose lines take turns in a fixed cycle, and
  has been tried on one. Whether every program can be written trap-style, so as
  to raise a pool, we do not know.
- A program here is a polyglot in one language. Each dictionary is a dialect;
  fib.txt is the Fibonacci recurrence in some and the doubling one in others,
  collatz.txt says the same thing in all of them, and fib_trap.txt is a
  sentence in only one dialect in twenty-four. The interpreter speaks a hundred
  dialects, and an upbringing changes which.
- Under any one dictionary the language is Turing complete, without Sortle's
  regular expressions: 2-tag systems are, and collatz.txt shows how to write
  one in two lines, with an alternative for every two symbols that can stand
  at the front of the queue. More symbols want more alternatives, and a long
  run a bigger budget, `-b`. The pool adds no power. It adds the question of
  which reading a program gets.
- The history is real elsewhere. A profile-guided compiler or a JIT cache gives
  a program a different run, and git's rerere a different outcome, depending on
  what ran before it; and a dictionary is a locale, so `sort` orders a file
  differently on a machine whose LC_COLLATE was set differently. This
  interpreter has a hundred locales and breeds them.

## Limitations

- The budget is 1000 turns. A program that needs more halts under no dictionary
  and goes extinct; `-b` raises it.
- A fresh pool is a hundred lots. fib_trap.txt halts under one order in 24.
  About four of the hundred read it; on some seeds none does, and the program
  is extinct. A program strict about five first letters, one order in 120,
  would be extinct on nearly half of fresh pools. A bigger pool (`--size`)
  helps; raising the pool a pair of letters at a time helps when the order is
  there to be concentrated, and otherwise waits on a mutation, as seed 28
  shows, and can get stuck, as seeds 2 and 16 do.
- The answer is a plurality; ties go to the survivor that comes first in the pool.
- Only the first three characters of a name get an ordering of their own; the
  third ordering serves all the rest.
- The population size, the crossover and the mutation rate were chosen once and
  never tuned. Tallies come from Python's random module with fixed seeds;
  `verify.sh` checks answers and a few totals, not the tallies.
- `pool.json` lives in the current directory and is rewritten by every run. Two
  programs run at once would race for it, which is fitting, and unsupported.

## Acknowledgements

Sortle, by Scott Feeney (2005), for the machine, and for putting the order of
evaluation in the alphabet, where it could be taken out. John Holland, for
genetic algorithms. Salvador Luria and Max Delbrück, for showing that the
mutants were there before the selection. glibc 2.28, which changed its
collation and quietly invalidated every PostgreSQL index built under the old
one, for the reminder that a dictionary is a locale. And, from Godzilla
Singular Point, Yun Arikawa, "Genetic Algorithm on Hyper Cube as the Model of
the Evolution of Genetic Algorithm", submitted to J. Biol. Comput.
