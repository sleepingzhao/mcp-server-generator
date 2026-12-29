"""Rebuild checked-in native icons: uv run --with resvg-py==0.6.0 --with Pillow==13.0.0 render.py.
Neither drawing dependency is included in the desktop apps.
"""
import io
import struct
from pathlib import Path

from PIL import Image
from resvg_py import svg_to_bytes

ROOT = Path(__file__).resolve().parent


def draw(name):
    svg = (ROOT / f"{name}.svg").read_text(encoding="utf-8")
    master = Image.open(io.BytesIO(svg_to_bytes(svg_string=svg, width=1024, height=1024))).convert("RGBA")
    def pixels(n):
        return master if n == 1024 else master.resize((n, n), Image.Resampling.LANCZOS)
    def png(n):
        buf = io.BytesIO()
        pixels(n).save(buf, "PNG", optimize=True)
        return buf.getvalue()
    parts = []
    for kind, n in [(b"icp4", 16), (b"icp5", 32), (b"icp6", 64), (b"ic07", 128),
                    (b"ic08", 256), (b"ic09", 512), (b"ic10", 1024), (b"ic11", 32),
                    (b"ic12", 64), (b"ic13", 256), (b"ic14", 512)]:
        data = png(n)
        parts.append(kind + struct.pack(">I", 8 + len(data)) + data)
    (ROOT / f"{name}.icns").write_bytes(b"icns" + struct.pack(">I", 8 + sum(map(len, parts))) + b"".join(parts))
    # Classic DIB frames for small Windows views, PNG at 256px.
    sizes = (16, 20, 24, 32, 40, 48, 64, 128, 256)
    images = []
    entries = []
    offset = 6 + 16 * len(sizes)
    for n in sizes:
        if n == 256:
            data = png(n)
        else:
            buf = io.BytesIO()
            pixels(n).save(buf, format="ICO", bitmap_format="bmp", sizes=[(n, n)])
            data = buf.getvalue()[22:]
        entries.append(struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(data), offset))
        images.append(data)
        offset += len(data)
    (ROOT / f"{name}.ico").write_bytes(struct.pack("<HHH", 0, 1, len(entries)) + b"".join(entries + images))


if __name__ == "__main__":
    for product in ("client", "studio"):
        draw(product)
