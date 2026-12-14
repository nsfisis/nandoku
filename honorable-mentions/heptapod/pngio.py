#!/usr/bin/env python3
import struct
import sys
import zlib
import numpy as np
SIGNATURE = b'\x89PNG\r\n\x1a\n'

def read_png(path):
    data = open(path, 'rb').read()
    if data[:8] != SIGNATURE:
        sys.exit(f'{path}: not a PNG file')
    pos = 8
    idat = []
    plte = None
    header = None
    while pos + 8 <= len(data):
        length, = struct.unpack('>I', data[pos:pos + 4])
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b'IHDR':
            header = struct.unpack('>IIBBBBB', chunk)
        elif ctype == b'PLTE':
            plte = np.frombuffer(chunk, np.uint8).reshape(-1, 3)
        elif ctype == b'IDAT':
            idat.append(chunk)
        elif ctype == b'IEND':
            break
    if header is None:
        sys.exit(f'{path}: missing IHDR')
    w, h, depth, color, _, _, interlace = header
    if depth != 8 or interlace != 0:
        sys.exit(f'{path}: only 8-bit non-interlaced PNG files are supported')
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color)
    if channels is None:
        sys.exit(f'{path}: unsupported color type {color}')
    stride = w * channels
    raw = zlib.decompress(b''.join(idat))
    if len(raw) < h * (stride + 1):
        sys.exit(f'{path}: truncated image data')
    rows = np.zeros((h, stride), np.int32)
    prev = np.zeros(stride, np.int32)
    for y in range(h):
        base = y * (stride + 1)
        f = raw[base]
        row = np.frombuffer(raw, np.uint8, stride, base + 1).astype(np.int32)
        if f == 0:
            cur = row
        elif f == 1:
            cur = (row.reshape(-1, channels).cumsum(0) % 256).reshape(-1)
        elif f == 2:
            cur = (row + prev) % 256
        elif f == 3:
            cur = row.copy()
            for i in range(stride):
                left = cur[i - channels] if i >= channels else 0
                cur[i] = (row[i] + (left + prev[i]) // 2) % 256
        elif f == 4:
            cur = row.copy()
            for i in range(stride):
                a = cur[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                p = a + b - c
                pa, pb, pc = (abs(p - a), abs(p - b), abs(p - c))
                pred = a if pa <= pb and pa <= pc else b if pb <= pc else c
                cur[i] = (row[i] + pred) % 256
        else:
            sys.exit(f'{path}: unknown PNG filter {f}')
        rows[y] = cur
        prev = cur
    px = rows.reshape(h, w, channels).astype(np.uint8)
    if color == 0:
        return np.repeat(px, 3, axis=2)
    if color == 2:
        return px
    if color == 3:
        return plte[px[:, :, 0]]
    if color == 4:
        return np.repeat(px[:, :, :1], 3, axis=2)
    return px[:, :, :3]

def png_bytes(rgb):
    rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w, _ = rgb.shape
    raw = b''.join((b'\x00' + rgb[y].tobytes() for y in range(h)))

    def chunk(ctype, body):
        return struct.pack('>I', len(body)) + ctype + body + struct.pack('>I', zlib.crc32(ctype + body) & 4294967295)
    return SIGNATURE + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b'')

def write_png(path, rgb):
    with open(path, 'wb') as f:
        f.write(png_bytes(rgb))
