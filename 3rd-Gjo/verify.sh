#!/bin/sh
# Every program prints the next one; the relays close their cycles.
set -e
python3 interp.py quine.txt | cmp - quine.txt
python3 interp.py word.txt | cmp - word.txt
for pair in relay_kanji:relay_khitan relay_khitan:relay_nushu relay_nushu:relay_tangut relay_tangut:relay_kanji \
            wuxing_wood:wuxing_fire wuxing_fire:wuxing_earth wuxing_earth:wuxing_metal wuxing_metal:wuxing_water wuxing_water:wuxing_wood; do
    python3 interp.py "${pair%%:*}.txt" | cmp - "${pair##*:}.txt"
done
echo ALL OK
