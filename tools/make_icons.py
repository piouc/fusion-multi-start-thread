import math
import os
import struct
import sys
import zlib


def png(width, height, pixels):
    raw = b''.join(b'\x00' + bytes(sum(row, ())) for row in pixels)

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9))
            + chunk(b'IEND', b''))


def thread_icon(size, dark):
    body = (60, 60, 60, 255) if not dark else (220, 220, 220, 255)
    ridge = (20, 120, 200, 255)
    pixels = []
    cx = size / 2.0
    half_w = size * 0.28
    for y in range(size):
        row = []
        for x in range(size):
            dx = x + 0.5 - cx
            inside = abs(dx) <= half_w and size * 0.08 <= y + 0.5 <= size * 0.92
            if not inside:
                row.append((0, 0, 0, 0))
                continue
            phase = (y + 0.5 + dx * 0.35) / (size * 0.17)
            frac = phase - math.floor(phase)
            edge = abs(dx) > half_w - size * 0.08
            if frac < 0.45 and edge:
                row.append(ridge)
            else:
                row.append(body)
        pixels.append(row)
    return png(size, size, pixels)


def main(root):
    for folder in ('command', 'feature'):
        out = os.path.join(root, 'MultiStartThread', 'resources', folder)
        os.makedirs(out, exist_ok=True)
        for size in (16, 32, 64):
            with open(os.path.join(out, '%dx%d.png' % (size, size)), 'wb') as f:
                f.write(thread_icon(size, False))
            with open(os.path.join(out, '%dx%d-dark.png' % (size, size)), 'wb') as f:
                f.write(thread_icon(size, True))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..'))
