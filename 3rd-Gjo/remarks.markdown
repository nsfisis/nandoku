# 渠 (Gjo)

Gjo is a language whose programs are written entirely in CJK ideographs and
Ideographic Description Characters — the sixteen Unicode characters
(⿰⿱⿵…) that describe how a kanji is assembled from parts. A Gjo program is
therefore two things at once: a sequence of instructions, and a recipe for a
character that has never existed. `quine.txt` is 72 code points:

```
⿺廴⿱⿵⿾八彙⿶一⿼彡⿰⿷⿵彡⿸⿱彉⿸彠⿵⿾一⿾彠⿵⿰⿾千⿱⿾八⿾八⿾⿱彾⿾彠⿾丂⿰⿰⿱⿱湺鵴⿱湱湵⿱⿱湾迫⿱鷙湶⿰⿱⿱貀湼⿱鷡自⿱⿱水到⿱渠成
```

```
$ python3 interp.py quine.txt | cmp - quine.txt && echo same
same
$ sh fonts.sh                                     # the fonts it draws with (not included)
$ python3 render.py "$(cat quine.txt)" out.svg    # the same 72 code points, drawn: quine.svg
```

Run, it prints itself. And there are two ways to count its length. By code
points it is 72. By characters it is 1: an Ideographic Description Sequence
is Unicode's own notation for a single ideograph that has no code point of
its own, and the whole file is one — a tree of description characters whose
leaves are all ideographs, exactly as the grammar has it. So the flagship
program of Gjo is one character, and a quine whichever way you count.

Drawn (`quine.svg`, included), that character is: a 廴 enclosing a crown of
八 over 彙, a four-by-four block of rare kanji, and a 彡 at the right edge.

<img src="quine.svg" width="480" alt="quine.txt, drawn: one character">

`word.txt` began as a hedge — older editions of Unicode capped an IDS at
sixteen code points — and turned into a 五言絶句: a quatrain, four lines of
five characters, 240 code points in all:

```
$ python3 interp.py word.txt | cmp - word.txt && echo same
same
```

Each of the twenty characters is an IDS of its own, none longer than
fifteen code points. Drawn (`word.svg`), the poem reads top to bottom,
right to left; how it prints itself is told below, once the machine is.

<img src="word.svg" width="480" alt="word.txt, drawn: a quatrain of twenty characters">

Two more programs are relays. `relay_kanji.txt` is one character of 293
code points whose leaves are all radicals; run, it prints the same character
with every leaf moved into Khitan small script. Run that, and it comes back
in Nüshu; run that, Tangut; run that, and the radicals return. `wuxing_wood.txt`
(301 code points) does the same around the five phases — 木, 火, 土, 金, 水 —
each program written only in the kanji of one radical. See *The relay* below.

```
$ python3 interp.py relay_kanji.txt | cmp - relay_khitan.txt && echo next
next
$ sh verify.sh          # both quines, and both relays around their cycles
ALL OK
```

Python 3, standard library; `docker build -t gjo . && docker run --rm gjo`
runs `verify.sh` on Ubuntu 24.04.

## The machine

Memory maps integers to integers, with Unicode supplying the initial state:
an unwritten cell holds minus the numeric value Unicode assigns the
character at its address (`unicodedata.numeric`), or 0 if it has none. Cell 0x516B (八) starts at −8; cell 0x5343
(千) starts at −1000. Constants are not written in Gjo; they are already in
memory, and a program digs them out.

Twelve operators, all of them Ideographic Description Characters, parsed
in prefix form (⿴ ⿹ ⿻ ⿽ stay reserved). Anything else is a leaf and evaluates to its own code point
(a source leaf must be something the IDS grammar admits as a component: an
ideograph — CJK, Tangut, Nüshu, Khitan — a radical, or a stroke; other
characters are undefined behavior).

| | | returns |
|---|---|---|
| ⿾ A | deref: `mem[A]` | the value |
| ⿿ D | jump: IP += D | old IP |
| ⿰ A B | A × B | product |
| ⿱ A B | A + B | sum |
| ⿵ A B | B − A | difference |
| ⿶ A B | B ÷ A (truncated; B ÷ 0 = 0) | quotient |
| ⿲ A B C | A × B × C | product |
| ⿳ A B C | A + B + C | sum |
| ⿷ C O | branch: if C < 0 then IP += O | old IP |
| ⿸ D V | mov: `mem[D] ← V` | V |
| ⿼ A T | quote: write T's code points at A, A+1, … | length of T |
| ⿺ R A | eval: parse a prefix tree at `mem[A…]`, run it, result → `mem[R]` | its length |

Children evaluate left to right, with one exception: ⿵ and ⿶ evaluate
their second child first, then the subtrahend or divisor. (⿸ writes after
evaluating both, destination first.) Programs lean on this: an expression
can store a value as a side effect and the small child then reads it.

A program is a forest of such trees, executed in order under an instruction
pointer. When it halts, every cell that was written and holds a positive
Unicode scalar is printed as that character, in address order — output is a
memory dump, and printing something means leaving it at the right address.
The dump covers the code space only: a cell at a negative address is
scratch, written as freely as any other and never printed.
`⿸丁渠` writes 0x6E20 into cell 丁 and prints `渠`. And classical verse is
already valid Gjo. Wang Zhihuan's quatrain, exactly as it was written —
no punctuation:

```
白日依山盡黃河入海流欲窮千里目更上一層樓
```

runs: twenty leaves, each evaluating to its code point, nothing written,
silence. The Yellow River enters the sea and no cell hears about it. The
same holds for anything in Chinese characters alone — strip the modern
punctuation from Lu Xun and his prose, too, runs silently. What his most
famous story cannot survive is its own title: the Latin Q of 阿Q正傳 is
not a CJK ideograph, and by decree the program is undefined. Every poem in Gjo runs, and almost
every poem is silent; the quatrain of `word.txt` above has a voice only
because it speaks about itself.

Note the parser needs ⿼, ⿾ and ⿿, which Unicode added in 15.1 (2023).

## Reading the quine, left to right

**`⿺廴`** — the whole program is one eval, and 廴 is its result cell. Every
loop iteration ends by writing a 0 there (a branch returns the old IP, 0,
and T multiplies it by the rest), so the wrapper that holds the character
together contributes nothing to its output.

**`⿱ ⿵⿾八彙 ⿶一 ⿼彡 T`** — the address expression. ⿵⿾八彙 is 彙 − (−8)
= 彡. ⿶一⿼彡T quotes T into memory starting at address 彡 and divides the
returned length by 一 = 0x4E00, truncating to 0. Their sum is 彡: eval is
pointed at the very tree that the address computation just copied there. The
program installs itself before every step of running itself, and the quote
is idempotent, so this is merely wasteful, not wrong.

**`⿰ ⿷…⿾丂 D`** — T itself, a product whose left factor is the loop body
and whose right factor is the data. The body is one branch. Its condition
decodes a single cell: with p the counter (cell 彠 = 彡−1, incremented
in-place inside the destination expression), it computes
`mem[彾+p] − 16000`, stores that just below 彡, and compares the stored
value against 彡. While the comparison is negative, the branch offset ⿾丂
(cell 丂, value 0) holds the instruction pointer at 0 and the whole
statement — install, decode one cell, compare — runs again.

**`D`** — sixteen leaves under a scaffold of ⿰⿱. The first eleven are the
header `⿺廴⿱⿵⿾八彙⿶一⿼彡`, each code point shifted up by
K = 16000 = (−*千) × (−(*八 + *八)). The decoder subtracts K from every
cell it visits: D's scaffold cells come out negative and never print; the
eleven shifted leaves come out as the header, in order, at the addresses
just below 彡 — immediately followed, address-wise, by T sitting in memory
verbatim. The memory dump at halt is header, then T: the source. Only the
eleven-character header is ever encoded; the loop body rides along inside T,
copied by the quote as raw text. K had to clear 0x2FFF (so scaffold cells go
negative), keep 廴+K inside the kanji block, and within that window it was
chosen for the water: the shifted ⿱ is 湱, ⿶ is 湶, ⿾ is 湾, and the
shifted 廴, 彙, 彡 are the birds 鵴, 鷙, 鷡.

**The stop.** The eleventh leaf, 鷡, decodes to 彡 itself: the comparison
reaches zero, the branch declines to jump, and the program falls off its own
end. That final decoded 彡 lands at address 彡−1 — the counter's cell — so
the loop's only piece of scratch state is overwritten by the last character
of the header, and nothing needs to be cleaned up because nothing is left.

**`水到渠成`** — the five leaves after the sentinel are never read by the
decoder, so they are unconstrained; D is built column-major so that four of
them stand as the rightmost column of the block, top to bottom: *when the
water arrives, the channel forms of itself*. The proverb is the language's
name (渠, Middle Chinese *gjo*, a channel), and it sits in the one region of
the program that execution cannot reach. The fifth unread leaf, just left
of the column, is 自 — so the bottom row of the block closes on the two
characters 自成: it forms of itself.

The quine uses nine of the twelve operators; ⿿, ⿲ and ⿳ go unused (the
quatrain uses the last two). ⿿ alone is demonstrated nowhere, and never
has to be: ⿷⿾一 is already an unconditional jump, since −1 is always
negative. jump is sugar. It survives because ⿾ deserved its rotation
twin — in a language whose operators were chosen for their looks, one
instruction is allowed to exist for its looks alone.

## Reading the quatrain

The first two lines of `word.txt` are ten quotes, each copying its data
block to the address its own second code point names. The third line turns
to the machine — three characters of constants (one of them a nested mov
that fills two cells at once) and the decoding loop, whose closing branch
spills onto the fourth line. The rest of the fourth line is the seam loop,
which rebuilds each block's two-character prefix arithmetically — ⿼
recovered as "the decoded ⿾, minus two" — and the poem closes on a single
unadorned 川. The machine text is exactly ninety characters, nine leaves
times ten blocks: not one padded cell — two dense lines of data, a turn,
and a light line of control flowing into the river.

## The assignment

The operator set was fitted to the picture, not the other way around. The
goal was a quine that stands as one character, and 𰻞 — the biángbiáng
noodle character — shows how a character that busy stays one thing: a
single walking radical underneath holds all the chaos together. So the
outermost operator of the quine had to be an enclosure. eval, the operator
that runs the whole tree, took ⿺, the surround from the lower left; its
result cell doubles as the glyph that does the surrounding, and 廴 wraps
the program. quote took ⿼, the surround from the right, so that its
address argument stands as the right-side radical — the 彡 of the quine —
while the copied data fills the body.

The rest follows the same rule — an operator's layout is its IDC's
official shape, and the assignment decides which operation deserves which
shape. Side by side and stacked are the two ways kanji compose, so ⿰ is ×
and ⿱ is + (⿲ and ⿳ extend them to three). The most frequent operator,
deref, is ⿾, mirroring — the transform that damages a kanji least — while
the rare jump gets the conspicuous rotation ⿿. Subtraction and division
take the subtrahend and the divisor first because the first child of a
surround is the part drawn small: what a program subtracts is usually a
counter or a constant, and it sits on its expression the way a hat sits on
a character.

## The glyph

`render.py` lays the tree out deterministically, one rule per IDC: ⿰ and ⿱
halve their box, each surround gives its first child a strip or corner and
its second the rest, ⿾ mirrors its subtree, ⿿ rotates it. The strip's
thickness is the only thing that varies: an expression gets a bit over a
quarter of the box; a single character is stacked with its body at one
scale, in the ratio of their inks — 宀 over 子 is 字 — a third of the box at
most, or nearly half when the body is a character too (息 is 自 over 心);
a mirrored character, a cell being read, is a band, a fifth at most. No
rule is allowed to make one IDC look like another: the picture is the
program, and a reader who can name each operator from its shape can run
the character in their head. An
enclosing character's interior is measured from its ink: the wrapper is
rasterised at the same natural size it is drawn, and the largest empty
rectangle of its em box becomes the inner box — for 廴 that rectangle
already runs from the top of the em down to just above the sweep, so the
contents come out large and low — and leaves stretch to their box's aspect
ratio (capped at 1:3), the way 門 flattens its 二. A forest is set as
classical text: top to bottom, right to left. The face is a serif
(Mincho) on purpose: the entry strokes and hooks are what make a
mirrored 一 readable as mirrored, and deref (⿾) is drawn with them.

Size and shape are separate knobs: a glyph first scales uniformly until
its ink is inscribed in its box — a huge 一 in a thin strip is a
full-width stroke with zero distortion — and only then stretches, within
the 1:3 cap. A strip is as thick as its ink needs: 一 as a ground line
gets a baseline, not a third of the box, while inside the data block every
leaf is set at one size, so the block reads as set text rather than a
ransom note.

One decision went the other way. With ⿲ and ⿳ the data tree compresses:
drop the colophon entirely and the quine is 57 code points; keep it, in
three wide columns, and it is 66 — but the columns widen and the character
stops being quiet about its own motto. The program stays at 72. Fifteen
code points are the price of having a colophon at all, and six more the
price of one that whispers.

For contrast, here is the same machine with no choices made — the wrapper
丁, the address 形, the crown a plain W−2, the offset the first
thousand that clears 0x2FFF (no water, no birds), the data with its first
character enthroned across the whole upper half and the other ten crowded
into a two-column cellar, no colophon:

```
⿺丁⿱⿵⿾二彠⿶二⿼形⿰⿷⿵形⿸⿱彌⿸彡⿵⿾一⿾彡⿵⿰⿾千⿱⿾六⿾七⿾⿱彿⿾彡⿾丂⿱拂⿰⿱⿰胉抹⿰抽⿰拆腔⿱⿰鈨⿰抾腔⿰拄鈪
```

A perfectly valid quine, ten code points shorter than the flagship. Drawn
(`artless.svg`, included), it comes apart politely: the renderer,
finding in 丁 no hollow worth the name, demotes it to a small corner
radical — an enclosure must concede about a fifth of its em to
keep the seat — and the data looms beside it, one enormous
character over a basement of ten — two rows facing three across the
aisle — every character legible, none of them placed.
Nothing in the language forbids that quine, and nothing in it demanded
ours: the distance between the two is the room Gjo leaves to its writer.
Somewhere in that room there may stand a character better than 72. We
could not find it, and would be glad to see someone else do. That picture is
what every rule in this section exists to avoid.

<img src="artless.svg" width="480" alt="the artless quine, drawn">

## The relay

The Quine Relay changes language at every hop. Gjo has one language and
several scripts, and the IDS grammar is indifferent to which: its leaves may
be ideographs of any kind — CJK, Tangut, Nüshu, Khitan small script — or
radicals. So a Gjo program can be one character in each of four scripts, and
the relay is a single tree whose output is the same tree with every leaf
shifted by a constant into the next block:

```
$ python3 interp.py relay_kanji.txt | cmp - relay_khitan.txt && echo next     # 部首 → 契丹
$ python3 interp.py relay_khitan.txt | cmp - relay_nushu.txt && echo next     # 契丹 → 女書
$ python3 interp.py relay_nushu.txt | cmp - relay_tangut.txt && echo next     # 女書 → 西夏
$ python3 interp.py relay_tangut.txt | cmp - relay_kanji.txt && echo next     # 西夏 → 部首
```

Tangut comes last on purpose: after Nüshu it looks like a return to kanji,
and is not. Each program is 293 code points, 136 leaves from 40 distinct
characters, all inside a window 342 code points wide; the shift moves the
window, and the operators stay put. The kanji face is written in the
radical blocks (U+2E80–2FD5) rather than the unified ideographs, for two
reasons that turned out to be one: ⻌, the walking radical that holds the
character together, lives there, and so do the parts from which kanji are
assembled — which is what the constants are made of.

**The machine.** The header is the quine's, shorn: `⿺⻌ ⿵⿾⼇ ⿶⼀ ⿼⿾⼁ T`
quotes T at the address in cell ⼁ — after a first, dry run at 0, always a
negative address, the scratch below the paper — and evals it there; cell ⼇ holds the address negated, which is
why the lid is drawn mirrored. Each run of the program writes one cell of
the page: cell *i* − 2 receives *f* of the corresponding cell of the fresh
copy, where *f*(v) = v + Δ·flag(v). The flag is g ÷ g, where
g = (C − v) ÷ D for two constants picked so that g is zero exactly for the
sixteen description characters and nonzero for every leaf of every script;
0 ÷ 0 = 0, and anything else divided by itself gives 1.
The copies march down memory in steps of one less than their own length,
so that each copy's tail — the
header, verbatim, plus one free leaf ε — lies just below the next copy and
supplies the page's first cells; the free leaf is the one cell the program
reads to learn which script it is written in: t = ε ÷ m (m a third
constant) takes the values 0, 8, 9 and 7 in the four scripts, and
Δ = Σ *d*ⱼ·[t = tⱼ], each indicator written 1 − x ÷ x — and how a relay
writes 1 is the next paragraph's business. After 295 runs the condition turns and the character
falls off its own end, leaving a page that is the next character.

**The constants.** No cell's numeric value is used; every constant is a
difference of two leaves, or a product of such differences, and so is the
same in all four scripts. The differences were chosen from a dictionary of
135 stackings of one radical on another that make a kanji — ⿵⼧⼨ is 守 and reads
as 1, ⿵⼧⼦ is 字 and reads as −1, 台 is 2, 六 is 4, 公 is 16, 召 is 12 — so
that where the machine needs 282 it writes 需名, where it needs 295 it
writes 穹尖, and the four shifts into the next script are 王天交, 宗負,
見良 and 息息窒字. The windows of the other three scripts were slid within
their blocks until those products existed. The dictionary was read off
Unicode's own description sequences: every ⿱X Y in the IDS data with both
parts radicals and a school grade is a value, and the renderer, stacking a
radical on a radical at one scale, draws the kanji.

**The five phases.** The unified ideographs are in radical order, so 木部,
火部, 土部, 金部 and 水部 are five runs of code points, and the same tree
can walk them: `wuxing_wood.txt` prints `wuxing_fire.txt`, and so on around
木生火, 火生土, 土生金, 金生水, 水生木, in 301 code points each, every leaf
of every program a character of that one radical. Here the character is
built the way those kanji are — `⿰ 木 ⿶ (⿺⿾木⿾木) (⿼⿾木 T)` — the radical
standing as the 偏 on the left (木, 火, 土, and the side forms 釒 and 氵,
each its window's first code point), the copied program as the body, and
the eval, which has no reason to be the root, in the strip beneath: ⿶
evaluates its divisor last, so the copy is made before it is run, and the
cell that holds the copy's address is the radical itself, which is why 木
recurs at the right edge and along the bottom. The shifts between phases
are not products but sums — 2371, the distance from 木 to 火, is prime, so
it is written 1 + 10·237.

Each of the nine characters is drawn in its script (`relay_*.svg`,
`wuxing_*.svg`). Within a relay the machine is the same in every face, and
so is the picture — the four scripts share an enclosure, a lid, a
right-hand band, a ground line and a colophon; the five phases share a
radical, a body and a strip — but no two faces share a leaf.

<img src="relay_kanji.svg" width="24%" alt="radicals"> <img src="relay_khitan.svg" width="24%" alt="Khitan"> <img src="relay_nushu.svg" width="24%" alt="Nüshu"> <img src="relay_tangut.svg" width="24%" alt="Tangut">

<img src="wuxing_wood.svg" width="19%" alt="木"> <img src="wuxing_fire.svg" width="19%" alt="火"> <img src="wuxing_earth.svg" width="19%" alt="土"> <img src="wuxing_metal.svg" width="19%" alt="金"> <img src="wuxing_water.svg" width="19%" alt="水">

## Limitations

- Cells hold unbounded integers, and ±, ×, truncated ÷ and a sign test
  are enough to carry a two-counter machine: the language is
  Turing-complete in its values. Its output is not unbounded — the dump
  covers the code space only, so no run prints more than 0x110000
  characters, one per address. No formal construction is included. Output
  occurs once, at halt; there is no streaming.
- eval re-parses live memory and can be fed a value sequence that exhausts
  the host's recursion limit; that behavior is undefined.
- Division truncates toward zero and B ÷ 0 = 0. The quine only divides to
  make a zero; the relays lean on the rule — 0 ÷ 0 = 0 is how a flag is made.
- `interp.py` is Python 3 standard library; `render.py` also needs Pillow,
  and fontTools to embed outlines.
- Every SVG embeds each glyph's outline, so it displays the same
  anywhere, 湺, 鷡 and 桽 included, and no leaf is too small to be drawn.
  The fonts themselves are SIL OFL, not MIT, and so are not part of this
  entry: `sh fonts.sh` fetches the exact versions the SVGs were drawn
  with and checks each by SHA-256, and with them `render.py` reproduces
  every included SVG byte for byte. Without them it still runs, but
  draws a different picture.
  - Noto Serif CJK JP 2.003: https://raw.githubusercontent.com/notofonts/noto-cjk/9b0f1436e455d902de067a2501422e5dc71ad16b/Serif/OTF/Japanese/NotoSerifCJKjp-Regular.otf
  - Noto Sans Nushu 1.002: https://raw.githubusercontent.com/notofonts/noto-fonts/ffebf8c1ee449e544955a7e813c54f9b73848eac/unhinted/ttf/NotoSansNushu/NotoSansNushu-Regular.ttf
  - Noto Serif Tangut 2.168: https://raw.githubusercontent.com/notofonts/noto-fonts/ffebf8c1ee449e544955a7e813c54f9b73848eac/unhinted/ttf/NotoSerifTangut/NotoSerifTangut-Regular.ttf
  - Noto Serif Khitan Small Script 1.000: https://raw.githubusercontent.com/google/fonts/f1b788b19b10136fabdf5ca4e0fc6afd375bceef/ofl/notoserifkhitansmallscript/NotoSerifKhitanSmallScript-Regular.ttf

## Acknowledgements

Unicode: the Ideographic Description Characters, the Unihan numeric values,
and version 15.1 for ⿼, ⿾, ⿿. The Noto fonts (SIL OFL) for the scripts the
relay passes through, BabelStone's IDS data and EDRDG's KANJIDIC for the
dictionary of stacked radicals. And 𰻞, for the noodles.
