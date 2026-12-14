#!/bin/sh
# The four Noto fonts render.py draws with (SIL OFL, so not part of this MIT entry),
# pinned to the versions the included SVGs were drawn with; each is checked by SHA-256.
set -e
cd "$(dirname "$0")"
fetch() {   # file sha256 url
    [ -f "$1" ] || { curl -fL -o "$1.part" "$3" && mv "$1.part" "$1"; }
    python3 -c 'import hashlib, sys
if hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest() != sys.argv[2]:
    sys.exit(sys.argv[1] + ": SHA-256 mismatch")' "$1" "$2"
}
fetch NotoSerifCJKjp-Regular.otf d9854c7a8ef170b5a7932558856fd64eb8de0b007cd823fed6f9f514ad2803d3 \
    https://raw.githubusercontent.com/notofonts/noto-cjk/9b0f1436e455d902de067a2501422e5dc71ad16b/Serif/OTF/Japanese/NotoSerifCJKjp-Regular.otf
fetch NotoSansNushu-Regular.ttf d715b4b912af3be7ba78415a05c25bd3aea376f2d1dd01f9985e785f3dd523a3 \
    https://raw.githubusercontent.com/notofonts/noto-fonts/ffebf8c1ee449e544955a7e813c54f9b73848eac/unhinted/ttf/NotoSansNushu/NotoSansNushu-Regular.ttf
fetch NotoSerifTangut-Regular.ttf 788a67394f60f7cf1bd6f08aa3ac5d933e2612e82816a6ba718050724e32659e \
    https://raw.githubusercontent.com/notofonts/noto-fonts/ffebf8c1ee449e544955a7e813c54f9b73848eac/unhinted/ttf/NotoSerifTangut/NotoSerifTangut-Regular.ttf
fetch NotoSerifKhitanSmallScript-Regular.ttf 3e164843a3f04b9f89b533a8cb87141b0ee72661b035a4229cb6f58934d44eba \
    https://raw.githubusercontent.com/google/fonts/f1b788b19b10136fabdf5ca4e0fc6afd375bceef/ofl/notoserifkhitansmallscript/NotoSerifKhitanSmallScript-Regular.ttf
echo FONTS OK
