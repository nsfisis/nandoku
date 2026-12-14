"""穴の空いた METADATA を規則として読む index サーバ。
   使い方:  python3 server.py PORT RULES.metadata [REQ.log]
   - stanza(空行区切り)が一つの規則。Name: にマッチした stanza がその名前の metadata になる
   - 穴 {x} は文字列(空でもよい)にマッチ。{} の中に演算は書けない
   - 複数の stanza がマッチしたら、リテラル文字が多いほう(より特定的なほう)が勝つ
   - Version: が無ければ 1.0.0。Version: {v:a..b} は候補の列挙(演算ではない)
   - 名前は PEP 503 で正規化して比べる(`_` `.` `-` は同じ、大文字小文字も同じ)
   デフォルトパッケージ(表。計算はここにしか無い):
   - add_eq_{a}_{b}_{c}     a+b==c のときだけ存在する。版 1.0.0、依存なし。sub_eq も同様
   - add_{a}_{b}            版は a+b 一つ。sub_{a}_{b} は a-b(負なら存在しない)
   - add_{a}_{b}_then_{k}   結果 r を {k}_{r} として要求する(継続)。sub も同様
   - Script: NAME           コマンド NAME を作る(sh の 3 行。Print: を名前順に印字する)
"""
import base64, hashlib, http.server, io, os, re, sys, zipfile
PORT = int(sys.argv[1]); RULES = open(sys.argv[2]).read()
LOG = open(sys.argv[3], "w") if len(sys.argv) > 3 else None
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = """#!/bin/sh
# 出力: インストール済みパッケージの METADATA から Print: を名前順に拾う。それだけ。
for d in $(ls -d "$(dirname "$0")"/../lib/python*/site-packages/*.dist-info | sort); do
  sed -n 's/^Print: //p' "$d/METADATA"
done
"""   # Script: が作るコマンド。Python ではなく sh

def norm(n): return re.sub(r"[-_.]+", "-", n).lower()

def parse(text):
    text = "\n".join(l for l in text.splitlines() if not l.startswith("#"))
    for stanza in re.split(r"\n\s*\n", text.strip()):
        fields = [l.split(":", 1) for l in stanza.splitlines() if l.strip()]
        yield [(k.strip(), v.strip()) for k, v in fields]
STANZAS = list(parse(RULES))

HOLE = r"(\{\w+(?::[\d.]+)?\})"
def pattern(p, name=True):
    parts = re.split(HOLE, p)
    return re.compile("".join(r"(?P<%s>.*?)" % s[1:-1].split(":")[0] if s.startswith("{")
                              else re.escape(norm(s) if name else s) for s in parts) + r"\Z")
def fill(t, env):
    return re.sub(r"\{([^}]*)\}", lambda m: env[m[1].split(":")[0]], t)
def versions(vpat):
    """Version: の範囲つきの穴を全部展開する(複数あれば直積)"""
    m = re.search(r"\{(\w+):(\d+)\.\.(\d+)\}", vpat)
    if not m: return [vpat]
    return [w for i in range(int(m[2]), int(m[3]) + 1) for w in versions(vpat.replace(m[0], str(i)))]

def builtin(name):
    m = re.fullmatch(r"(add|sub)-eq-(\d+)-(\d+)-(\d+)", name)
    if m:
        a, b, c = map(int, m.groups()[1:])
        return [("Name", name)] if (a + b if m[1] == "add" else a - b) == c else None
    m = re.fullmatch(r"(add|sub)-(\d+)-(\d+)(?:-then-(.+))?", name)
    if not m: return None
    r = int(m[2]) + int(m[3]) if m[1] == "add" else int(m[2]) - int(m[3])
    if r < 0: return None
    st = [("Name", name), ("Version", str(r))]
    if m[4]: st.append(("Requires-Dist", "%s_%d" % (m[4], r)))
    return st

def lookup(name, ver=None):
    """name は正規化済み。ver=None なら一覧用(版の列挙に使う stanza を返す)、あれば穴を埋めた fields"""
    b = builtin(name)
    if b is not None: return b if ver is None or ver == dict(b).get("Version", "1.0.0") else None
    best = None
    for st in STANZAS:
        pat = dict(st)["Name"]; m = pattern(pat).match(name)
        if m:
            spec = len(re.sub(HOLE, "", pat))
            if best is None or spec > best[0]: best = (spec, st, m.groupdict())
    if best is None: return None
    _, st, env = best
    if ver is None: return st
    m = pattern(dict(st).get("Version", "1.0.0"), name=False).match(ver)
    if not m: return None
    env.update(m.groupdict())
    return [(k, fill(v, env)) for k, v in st]

def wheel(name, fields):
    ver = dict(fields).get("Version", "1.0.0")
    meta = ["Metadata-Version: 2.1", "Name: " + name, "Version: " + ver]
    meta += ["%s: %s" % (k, v) for k, v in fields if k not in ("Name", "Version", "Script")]
    scripts = [v for k, v in fields if k == "Script"]
    base = "%s-%s" % (name.replace("-", "_"), ver); d = base + ".dist-info"; buf = io.BytesIO()
    files = [("%s.data/scripts/%s" % (base, sc), SCRIPT) for sc in scripts]
    files += [(d + "/METADATA", "\n".join(meta) + "\n\n"),
              (d + "/WHEEL", "Wheel-Version: 1.0\nGenerator: x\nRoot-Is-Purelib: true\nTag: py3-none-any\n")]
    record = "".join("%s,sha256=%s,%d\n" % (p, base64.urlsafe_b64encode(hashlib.sha256(b.encode()).digest()).rstrip(b"=").decode(), len(b.encode()))
                     for p, b in files) + d + "/RECORD,,\n"
    with zipfile.ZipFile(buf, "w") as z:
        for p, b in files + [(d + "/RECORD", record)]:   # 時刻を固定する。同じ名前・同じ版は同じバイト列
            zi = zipfile.ZipInfo(p, (1980, 1, 1, 0, 0, 0))
            zi.external_attr = (0o100755 if "/scripts/" in p else 0o100600) << 16   # S_IFREG が無いと pip は実行可とみなさない
            z.writestr(zi, b)
    return buf.getvalue()

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_HEAD(self): self.do_GET(head=True)      # uv は wheel の前に HEAD を投げる。pip は投げない
    def do_GET(self, head=False):
        p = self.path.strip("/")
        m = re.fullmatch(r"simple/([^/]+)/?", p)
        if m:
            name = norm(m[1])
            if LOG: LOG.write(name + "\n"); LOG.flush()
            f = lookup(name)
            if f is None: self.send_response(404); self.end_headers(); return
            vers = versions(dict(f).get("Version", "1.0.0"))
            fn = name.replace("-", "_")
            links = "".join('<a href="/f/%s-%s-py3-none-any.whl">%s-%s-py3-none-any.whl</a>' % (fn, v, fn, v) for v in vers)
            body = ("<!DOCTYPE html><html><body>%s</body></html>" % links).encode(); ct = "text/html"
        elif p.startswith("f/"):
            fn, ver = p[2:-len("-py3-none-any.whl")].rsplit("-", 1); name = fn.replace("_", "-")
            f = lookup(name, ver)
            if f is None: self.send_response(404); self.end_headers(); return
            body = wheel(name, f); ct = "application/octet-stream"
        else:
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        if not head: self.wfile.write(body)

http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
