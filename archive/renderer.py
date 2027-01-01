"""One request per process, no persistent unmarked preview files."""

import json
import math
import re
import sys
import zipfile
from pathlib import Path

from defusedxml import ElementTree as ET
from PIL import Image, ImageDraw, ImageFont, ImageOps

FONT = next(
    (
        s
        for s in [
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/System/Library/Fonts/STHeiti Light.ttc",
        ]
        if Path(s).exists()
    ),
    None,
)


def font(size):
    return ImageFont.truetype(FONT, size, index=2 if FONT and "Noto" in FONT else 0)


def readable(p, kind):
    if kind in ("txt", "md", "csv"):
        with p.open("rb") as h:
            buf = h.read(1500001)
        if len(buf) > 1500000:
            raise ValueError
        try:
            return buf.decode("utf-8-sig")
        except UnicodeError:
            return buf.decode("gb18030", errors="replace")
    with zipfile.ZipFile(p) as z:

        def xml(name):
            return ET.fromstring(z.read(name))

        def texts(x):
            return "".join(t.text or "" for t in x.iter() if t.tag.endswith("}t"))

        if sum(i.file_size for i in z.infolist()) > 32 * 1024**2:
            raise ValueError
        if kind == "docx":
            return "\n".join(
                texts(par) for par in xml("word/document.xml").iterfind(".//{*}p")
            )
        lines = []
        names = sorted(
            z.namelist(), key=lambda s: int((re.findall(r"\d+", s) or [0])[-1])
        )
        if kind == "pptx":
            for name in names:
                if re.fullmatch(r"ppt/slides/slide\d+.xml", name):
                    lines.extend(
                        [
                            name.split("/")[-1],
                            *(texts(i) for i in xml(name).iterfind(".//{*}p")),
                            "",
                        ]
                    )
        elif kind == "xlsx":
            strings = (
                [texts(v) for v in xml("xl/sharedStrings.xml")]
                if "xl/sharedStrings.xml" in names
                else []
            )
            for name in names:
                if re.fullmatch(r"xl/worksheets/sheet\d+.xml", name):
                    lines.append(name.split("/")[-1])
                    for row in xml(name).iterfind(".//{*}row"):
                        cells = []
                        for cell in row.findall("{*}c"):
                            v = cell.findtext("{*}v", default="")
                            if cell.get("t") == "s":
                                v = strings[int(v)]
                            formula = cell.findtext("{*}f", default="")
                            cells.append(
                                v or ("=" + formula if formula else texts(cell))
                            )
                        lines.append("  |  ".join(cells))
        return "\n".join(lines)


def render(p, kind, page):
    if kind == "pdf":
        import pypdfium2 as pdf

        doc = pdf.PdfDocument(p)
        obj = doc[page]
        img = obj.render(
            scale=min(1600 / obj.get_width(), 2300 / obj.get_height(), 4)
        ).to_pil()
        return img.convert("RGB"), len(doc)
    if kind in ("png", "jpg", "jpeg", "webp"):
        img = Image.open(p, formats=["PNG", "JPEG", "WEBP"])
        if img.width * img.height > 36000000:
            raise ValueError
        img.thumbnail((1800, 2400))
        img = ImageOps.exif_transpose(img).convert("RGBA")
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.getchannel("A"))
        return bg, 1
    content = readable(p, kind)
    if not content.strip() or len(content) > 1500000:
        raise ValueError
    lines = []
    for line in content.splitlines():
        lines.extend(line[i : i + 36] for i in range(0, max(1, len(line)), 36))
    im = Image.new("RGB", (1200, 1600), "white")
    draw = ImageDraw.Draw(im)
    face = font(28)
    for i, line in enumerate(lines[page * 32 : page * 32 + 32]):
        draw.text((65, 60 + i * 46), line, font=face, fill="#182439")
    return im, math.ceil(len(lines) / 32)


def mark(img, label):
    if min(img.size) < 400:
        canvas = Image.new("RGB", (max(img.width, 600), max(img.height, 400)), "white")
        canvas.paste(
            img, ((canvas.width - img.width) // 2, (canvas.height - img.height) // 2)
        )
        img = canvas
    tile = Image.new("RGBA", (390, 152))
    pen = ImageDraw.Draw(tile)
    pen.multiline_text(
        (18, 28), label, font=font(21), fill=(68, 81, 122, 76), spacing=5
    )
    tile = tile.rotate(24)
    for x in range(0, img.width, 380):
        for y in range(0, img.height, 164):
            img.paste(tile, (x, y), tile)
    return img


if __name__ == "__main__":
    filename, kind, page, label = json.load(sys.stdin)
    img, total = render(Path(filename), kind, page)
    if not 0 <= page < total:
        raise ValueError
    if label:
        img = mark(img, label)
    sys.stdout.buffer.write(f"{total}\n".encode())
    img.save(sys.stdout.buffer, "JPEG", quality=89)
