#!/usr/bin/env python3
"""実行の様子を見るための記録と再生。

コマは 1 枚ずつ画像ファイルにしない。端末再生は文字列を組み立てるだけ、
HTML は全コマを 1 枚のスプライトシート PNG に敷き詰めて data URI で埋める。
PNG の展開はブラウザに任せられるので、JS 側に伸長コードが要らない。
"""
import base64
import shutil
import sys
import time

import numpy as np

from medium import disc_sum

# 表示コード。大きいほど手前に描く
OPEN, WALL, RED, BLUE, AMBER, DEPOSIT = range(6)
PALETTE = (
    (232, 235, 228),   # 開いた場所
    (31, 40, 52),      # 壁
    (231, 72, 79),     # 赤
    (43, 155, 214),    # 青
    (245, 184, 65),    # 琥珀
    (28, 30, 38),      # 沈殿
)
PLAIN = " #RBA@"
MAX_SHEET_PIXELS = 8_000_000       # 携帯端末の canvas 面積制限に余裕を持たせる


def pool_max(codes, factor):
    """優先度つき縮小。1 セル幅の波や沈殿を潰さないため最大値で畳む。"""
    if factor <= 1:
        return codes
    height = codes.shape[0] // factor * factor
    width = codes.shape[1] // factor * factor
    if height == 0 or width == 0:
        return codes
    block = codes[:height, :width].reshape(
        height // factor, factor, width // factor, factor)
    return block.max(axis=(1, 3))


def active_box(wall, margin=6):
    """流路のまわりを囲む矩形。キャンバスの大半は何も起きないので、そこを映しても
    仕方がない。表示だけの話で、計算には影響しない。

    **開いた場所で測ってはいけない。** 中空の壁（`freeze_geometry` は輪郭 1 層しか
    置かない）では壁の内側も「開いた場所」なので、それで囲むと必ず盤面全体になる
    （実測: `majority` で盤面の 1.1% から 100% へ。そのぶん縮小率が上がり、
    回路が数升に潰れる）。

    見たいのは壁と流路の境目である。境目は中空でも中実でも流路に沿っているので、
    そこで囲めばどちらでも同じ枠が取れる。壁がまったくないプログラム（`sayhello`
    など）には境目がないので、そのときだけ開いた場所へ戻す。
    """
    face = wall & (disc_sum(~wall, 1) > 0)
    if not face.any():
        face = ~wall
    rows = face.any(axis=1)
    cols = face.any(axis=0)
    if not rows.any():
        return (slice(0, wall.shape[0]), slice(0, wall.shape[1]))
    height, width = wall.shape
    y0 = max(0, int(np.argmax(rows)) - margin)
    y1 = min(height, height - int(np.argmax(rows[::-1])) + margin)
    x0 = max(0, int(np.argmax(cols)) - margin)
    x1 = min(width, width - int(np.argmax(cols[::-1])) + margin)
    return (slice(y0, y1), slice(x0, x1))


class Recorder:
    """実行中に呼ばれ、縮小済みのコマを溜める。"""

    def __init__(self, wall, factor=1, crop=None):
        self.factor = max(1, int(factor))
        self.shape = wall.shape
        self.crop = crop if crop is not None else active_box(wall)
        cropped = wall[self.crop]
        # 壁は「その升に壁の画素が 1 つでもあれば壁」として畳む。
        #
        # 逆（どこかが開いていれば開き）にすると、**中空の壁で何も描けない**。
        # `freeze_geometry` は流路の輪郭に沿った 1 層しか置かないので、壁の内側は
        # 開いた画素になる。厚み 17 の帯は縮小率 26 の升を埋められず、fizzbuzz では
        # 壁の升が 58.0% から 0.0% へ落ちて皿が白紙になった（実測）。
        #
        # 縮尺の下で回路の形を伝えるのは、壁と流路の境目である。境目を壁として
        # 畳めば、中空の壁は輪郭のまま描かれ、中実の壁でも流路は残る
        # （`putchar_A` は壁 99.8% でも流路が見えている）。表示だけの話で、
        # 計算には影響しない。
        self.base = np.where(
            pool_max(cropped.astype(np.uint8), self.factor) > 0,
            WALL, OPEN).astype(np.uint8)
        self.frames = []
        self.times = []

    def on_frame(self, t, excited, deposit):
        layer = np.zeros(self.shape, dtype=np.uint8)
        layer[excited[0]] = RED
        layer[excited[1]] = BLUE
        layer[excited[2]] = AMBER
        layer[deposit] = DEPOSIT
        small = pool_max(layer[self.crop], self.factor)
        frame = np.where(small > 0, small, self.base).astype(np.uint8)
        self.frames.append(frame)
        self.times.append(t)

    def size(self):
        return (self.frames[0].shape if self.frames else (0, 0))


def fit_factor(shape, rows, cols, half_block=True):
    """端末の升目に収まる縮小率。

    半角ブロック ▀ を使う既定では、1 文字に上下 2 画素を詰められるので
    縦は 2 倍に使える。--plain は 1 画素 = 1 文字なので詰められない。
    ここを取り違えるとコマが端末の高さを超え、毎コマスクロールして揺れる。
    """
    height, width = shape
    if half_block:
        # ▀ は 1 文字に上下 2 画素。文字升が縦長なので、これで画素が正方になる
        return max(1, -(-height // max(1, rows * 2)),
                   -(-width // max(1, cols)))
    # --plain は 1 画素を 2 文字幅で描く。1 文字幅だと縦に 2 倍伸びて見える
    return max(1, -(-height // max(1, rows)),
               -(-(width * 2) // max(1, cols)))


# --- 端末での再生 ---------------------------------------------------------

def _colour_table():
    """上下 2 画素を 1 文字にするエスケープ列。組み合わせは 36 通りしかない。"""
    table = []
    for top in PALETTE:
        row = []
        for bottom in PALETTE:
            row.append(f"\x1b[38;2;{top[0]};{top[1]};{top[2]}m"
                       f"\x1b[48;2;{bottom[0]};{bottom[1]};{bottom[2]}m▀")
            row[-1] = row[-1]
        table.append(row)
    return table


def frame_text(frame, plain=False, table=None):
    if plain:
        # 1 画素を 2 文字幅にして、文字升の縦長を打ち消す
        return "\n".join("".join(PLAIN[v] * 2 for v in row) for row in frame)
    table = table or _colour_table()
    lines = []
    height = frame.shape[0]
    for y in range(0, height - 1, 2):
        top, bottom = frame[y], frame[y + 1]
        lines.append("".join(table[int(a)][int(b)]
                             for a, b in zip(top, bottom)) + "\x1b[0m")
    if height % 2:
        row = frame[-1]
        lines.append("".join(table[int(a)][OPEN] for a in row) + "\x1b[0m")
    return "\n".join(lines)


def play(recorder, fps=24, plain=False, title="", loop=1, stream=None):
    """端末でそのまま再生する。ファイルは一切作らない。

    行数が端末の高さを 1 行でも超えると、毎コマ画面がスクロールして揺れる。
    だから縮小率を信用せず、**描く直前に行数を端末に合わせて切る**。
    """
    stream = stream or sys.stdout
    if not recorder.frames:
        print("コマがない", file=sys.stderr)
        return
    table = None if plain else _colour_table()
    delay = 1.0 / max(1, fps)
    columns, rows = shutil.get_terminal_size((100, 30))
    budget = max(1, rows - 3)          # 見出し 1 行 + 状態 1 行 + 余白 1 行
    stream.write("\x1b[?25l\x1b[2J")
    try:
        for _ in range(loop):
            for frame, t in zip(recorder.frames, recorder.times):
                lines = frame_text(frame, plain, table).split("\n")[:budget]
                body = "\x1b[K\n".join(lines)
                stream.write(f"\x1b[H{title}\x1b[K\n{body}\x1b[K\n"
                             f"\x1b[0m t={t:<6} "
                             f"{len(recorder.frames)} コマ  Ctrl-C で中断"
                             f"\x1b[K\x1b[J")
                stream.flush()
                time.sleep(delay)
    except KeyboardInterrupt:
        pass
    finally:
        stream.write("\x1b[?25h\x1b[0m\n")
        stream.flush()


# --- 自己完結 HTML -------------------------------------------------------

def _sheet(recorder, columns):
    from render_progress import png_bytes
    frame_h, frame_w = recorder.frames[0].shape
    rows = -(-len(recorder.frames) // columns)
    lut = np.array(PALETTE, dtype=np.uint8)
    sheet = np.zeros((rows * frame_h, columns * frame_w, 3), dtype=np.uint8)
    sheet[:] = lut[OPEN]
    for index, frame in enumerate(recorder.frames):
        row, column = divmod(index, columns)
        sheet[row * frame_h:(row + 1) * frame_h,
              column * frame_w:(column + 1) * frame_w] = lut[frame]
    pixels = sheet.shape[0] * sheet.shape[1]
    if pixels > MAX_SHEET_PIXELS:
        raise ValueError(
            f"スプライトシートが大きすぎる（{pixels / 1e6:.1f}M px）。"
            "--every を大きくするか --scale を上げる")
    return png_bytes(sheet), frame_w, frame_h, rows


HTML = """<title>Pollock —— TITLE</title>
<style>
:root { --ground:#edeee8; --ink:#151b22; --line:#d2d7cd; --surface:#f8f9f4;
        --muted:#5b6570; --accent:#a8730c; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --ground:#0f141a; --ink:#e9ece4; --line:#26303c; --surface:#161d26;
  --muted:#8e99a5; --accent:#f5b841; } }
:root[data-theme="dark"] { --ground:#0f141a; --ink:#e9ece4; --line:#26303c;
  --surface:#161d26; --muted:#8e99a5; --accent:#f5b841; }
* { box-sizing:border-box; }
body { margin:0; background:var(--ground); color:var(--ink);
       font-family:Georgia,"Times New Roman",serif; line-height:1.6; }
.wrap { max-width:900px; margin:0 auto; padding:40px 22px 60px;
        display:flex; flex-direction:column; gap:18px; }
h1 { font-family:system-ui,"Helvetica Neue",Arial,sans-serif; font-weight:700;
     font-size:clamp(22px,3.4vw,30px); letter-spacing:-.02em; margin:0;
     text-wrap:balance; }
.meta { font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
        font-size:12px; color:var(--muted); }
.stage { background:var(--surface); border:1px solid var(--line);
         border-radius:3px; padding:16px; }
canvas { width:100%; height:auto; display:block; image-rendering:pixelated; }
.bar { display:flex; align-items:center; gap:12px; }
button { font-family:system-ui,sans-serif; font-size:13px; font-weight:600;
         color:var(--ground); background:var(--ink); border:0; border-radius:2px;
         padding:8px 15px; cursor:pointer; min-width:72px; }
button:focus-visible, input:focus-visible { outline:2px solid var(--accent);
                                            outline-offset:2px; }
input[type=range] { flex:1; accent-color:var(--accent); background:transparent; }
.step { font-family:ui-monospace,Menlo,monospace; font-size:12px;
        font-variant-numeric:tabular-nums; color:var(--muted); white-space:nowrap; }
</style>
<div class="wrap">
  <h1>TITLE</h1>
  <div class="meta">META</div>
  <div class="stage"><canvas id="c" width="FW" height="FH"></canvas></div>
  <div class="bar">
    <button id="b" type="button">一時停止</button>
    <input id="s" type="range" min="0" max="NMAX" value="0" aria-label="ステップ">
    <span class="step" id="t">t=0</span>
  </div>
</div>
<script>
const S={cols:COLS,w:FW,h:FH,n:NFRAMES,times:TIMES,fps:FPS};
const cv=document.getElementById('c'),cx=cv.getContext('2d');
const sl=document.getElementById('s'),bt=document.getElementById('b'),lb=document.getElementById('t');
const img=new Image(); let i=0,playing=!window.matchMedia('(prefers-reduced-motion: reduce)').matches,last=0;
function draw(k){const c=k%S.cols,r=(k/S.cols)|0;
  cx.clearRect(0,0,S.w,S.h);
  cx.drawImage(img,c*S.w,r*S.h,S.w,S.h,0,0,S.w,S.h);
  lb.textContent='t='+S.times[k]; sl.value=k;}
function tick(now){ if(playing&&now-last>1000/S.fps){last=now;i=(i+1)%S.n;draw(i);} requestAnimationFrame(tick); }
img.onload=()=>{draw(0);requestAnimationFrame(tick);};
img.src='data:image/png;base64,PNGDATA';
sl.addEventListener('input',()=>{playing=false;bt.textContent='再生';i=+sl.value;draw(i);});
bt.addEventListener('click',()=>{playing=!playing;bt.textContent=playing?'一時停止':'再生';});
bt.textContent=playing?'一時停止':'再生';
</script>
"""


def to_html(path, recorder, title="", meta="", fps=24, columns=None):
    if not recorder.frames:
        raise ValueError("コマがない")
    count = len(recorder.frames)
    columns = columns or max(1, int(np.ceil(np.sqrt(count))))
    png, frame_w, frame_h, _ = _sheet(recorder, columns)
    data = base64.b64encode(png).decode("ascii")
    html = (HTML.replace("TITLE", title or "実行の様子")
            .replace("META", meta)
            .replace("PNGDATA", data)
            .replace("NFRAMES", str(count))
            .replace("NMAX", str(count - 1))
            .replace("COLS", str(columns))
            .replace("TIMES", "[" + ",".join(str(t) for t in recorder.times) + "]")
            .replace("FPS", str(fps))
            .replace("FW", str(frame_w))
            .replace("FH", str(frame_h)))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(html)
    return len(html)
