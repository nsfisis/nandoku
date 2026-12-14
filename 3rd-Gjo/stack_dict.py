"""Build stack_dict.json (教育・常用・人名用): kanji that are one radical stacked on another (IDS ⿱X Y with X, Y both in
the Kangxi Radicals / CJK Radicals Supplement blocks), with the value ⿵X Y = Y − X the machine reads.
Sources (not shipped): BabelStone IDS.TXT (https://www.babelstone.co.uk/CJK/IDS.TXT) and
KANJIDIC2 (http://www.edrdg.org/kanjidic/kanjidic2.xml.gz) for the school grade.  Usage: stack_dict.py DIR"""
import re, unicodedata, sys, json
d = sys.argv[1] if len(sys.argv) > 1 else '.'
rad = {}
for lo, hi in ((0x2E80, 0x2E99), (0x2E9B, 0x2EF3), (0x2F00, 0x2FD5)):
    for cp in range(lo, hi + 1):
        u = unicodedata.normalize('NFKC', chr(cp))
        if len(u) == 1 and u != chr(cp):
            rad.setdefault(u, []).append(cp)
grade = {}
xml = open(f'{d}/kanjidic2.xml', encoding='utf-8').read()
for m in re.finditer(r'<literal>(.)</literal>(.*?)</character>', xml, re.S):
    g = re.search(r'<grade>(\d+)</grade>', m.group(2))
    if g: grade[m.group(1)] = int(g.group(1))
rows, seen = [], set()
for line in open(f'{d}/IDS.TXT', encoding='utf-8'):
    if line.startswith('#'): continue
    p = line.rstrip('\n').split('\t')
    if len(p) < 3: continue
    ch = p[1]
    for ids in p[2:]:
        m = re.match(r'^\^⿱(.)(.)\$', ids)
        if not m or m.group(1) not in rad or m.group(2) not in rad: continue
        for ca in rad[m.group(1)]:
            for cb in rad[m.group(2)]:
                g = grade.get(ch, 0)
                if ca != cb and 1 <= g <= 10 and (ch, ca, cb) not in seen:
                    seen.add((ch, ca, cb))
                    rows.append({'value': cb - ca, 'char': ch, 'top': ca, 'bottom': cb, 'grade': g})
rows.sort(key=lambda r: (r['value'], r['grade']))
json.dump(rows, open('stack_dict.json', 'w'), ensure_ascii=False, indent=0)
print(len(rows), 'entries; values:', sorted({r['value'] for r in rows}))
