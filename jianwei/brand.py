"""Generate offline page artwork and desktop icons from the README's SVG."""
from base64 import b64encode
from functools import lru_cache
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET


SOURCE = Path(__file__).resolve().parents[1] / "docs/jianwei.svg"
PAPER = "#f7f4ea"


@lru_cache(maxsize=None)
def artwork(kind):
    svg = SOURCE.read_text(encoding="utf-8")
    # The reader has a paper background even when the OS uses dark mode.
    ink = re.search(r"svg\s*\{\s*color:\s*(#[0-9a-f]{6})", svg)[1]
    if kind == "logo":
        return re.sub(r"<style>.*?</style>", "", svg, flags=re.S).replace("currentColor", ink)

    root = ET.fromstring(svg)
    ET.register_namespace("", "http://www.w3.org/2000/svg")

    def fragment(selector):
        return ET.tostring(root.find(selector), encoding="unicode").replace("currentColor", ink)

    if kind == "tab":
        background = '<circle cx="80" cy="80" r="80"/>'
        scale = 1.24
    elif kind == "mac":
        background = '<rect x="15.5" y="15.5" width="129" height="129" rx="29"/>'
        scale = .84
    elif kind == "windows":
        background = '<rect x="2" y="2" width="156" height="156" rx="33"/>'
        scale = 1
    else:
        raise ValueError(kind)
    emblem = fragment(".//*[@id='emblem']")
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 160 160">'
            f'<g fill="{PAPER}">{background}</g>{fragment("{*}defs")}'
            f'<g fill="{ink}" transform="translate(80 80) scale({scale}) translate(-66 -68)">'
            f'{emblem}</g></svg>')


@lru_cache(maxsize=None)
def uri(kind):
    return "data:image/svg+xml;base64," + b64encode(artwork(kind).encode()).decode("ascii")


def page(html):
    icon = f'<link rel="icon" type="image/svg+xml" href="{uri("tab")}">'
    return html.replace('src="../docs/jianwei.svg"', f'src="{uri("logo")}"').replace(
        "<title>", icon + "\n<title>", 1)


def article(html):
    """Only normalize the home link in the masthead. Leave the author's prose intact."""
    head, main, rest = html.partition("<main")
    logo = (f'<img alt="见微" src="{uri("logo")}" '
            'style="width:clamp(80px,24vw,106px);height:auto;vertical-align:middle">')
    head = re.sub(r'(<a\b[^>]*\shref=["\']\.\./\.\./index\.html["\'][^>]*>)\s*'
                  r'(?:<svg\b[^>]*>.*?</svg>|<i></i>)?\s*见微(?=\s|<)',
                  lambda m: m[1] + logo, head, count=1, flags=re.S)
    return page(head) + main + rest


def _render(folder, kind, sizes):
    source = folder / "icon.svg"
    source.write_text(artwork(kind), encoding="utf-8")
    images = {}
    for size in sizes:
        target = folder / f"{size}.png"
        if sys.platform == "darwin":
            cmd = ["sips", "-s", "format", "png", "-z", str(size), str(size), source, "--out", target]
        else:
            cmd = ["rsvg-convert", "-w", str(size), "-h", str(size), "-o", target, source]
        subprocess.run(cmd, check=True, capture_output=True, timeout=15)
        images[size] = target
    return images


def mac_icon(output):
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        iconset = folder / "Jianwei.iconset"
        iconset.mkdir()
        images = _render(folder, "mac", (16, 32, 64, 128, 256, 512, 1024))
        for size in (16, 32, 128, 256, 512):
            shutil.copyfile(images[size], iconset / f"icon_{size}x{size}.png")
            shutil.copyfile(images[2*size], iconset / f"icon_{size}x{size}@2x.png")
        subprocess.run(["iconutil", "-c", "icns", "-o", output, iconset], check=True, timeout=15)


def windows_icon(output):
    with TemporaryDirectory() as tmp:
        images = _render(Path(tmp), "windows", (16, 24, 32, 48, 64, 128, 256))
        directory = bytearray(struct.pack("<HHH", 0, 1, len(images)))
        payload = bytearray()
        for size, path in images.items():
            png = path.read_bytes()
            offset = 6 + 16 * len(images) + len(payload)
            directory.extend(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0,
                                         1, 32, len(png), offset))
            payload.extend(png)
        output.write_bytes(directory + payload)
