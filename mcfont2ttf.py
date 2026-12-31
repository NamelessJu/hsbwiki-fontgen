#!/usr/bin/env python3
"""Build the regular Minecraft font as a TTF from a client .jar or a resource pack.

pip install fonttools pillow (brotli)
python mcfont2ttf.py 26.4.1.jar -o Minecraft.ttf (--woff2)
Jars are in .minecraft/versions/<version>/. Needs 1.13 or newer (font JSON files).
"""
import argparse, io, json, re, zipfile
from pathlib import Path
from PIL import Image
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import newTable

EM = 2048
PX = EM // 8  # units per Minecraft font pixel

# Font metadata
FAMILY = "Minecraft"
STYLE = "Regular"
FULL_NAME = "Minecraft Regular"
POSTSCRIPT_NAME = "Minecraft"
VERSION = "3.0"
COPYRIGHT = "Copyright Hypixel SkyBlock Wiki 2026"
DESCRIPTION = ("\u201cMinecraft\u201d was built by contributors of the Hypixel SkyBlock Wiki. "
               "This font consists of every possible glyphs in the Minecraft font when "
               "Minecraft version 26.4.1 was released, each created according to what it "
               "looks in Minecraft under said version.")
DESIGNER = "Hypixel SkyBlock Wiki Team"
DESIGNER_URL = "https://hypixelskyblock.minecraft.wiki/"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
LICENSE_FILE = Path(__file__).with_name("LICENSE-MINECRAFT")  # next to this script

def opener(pack):
    """Return (list of file names, function that reads one file)."""
    p = Path(pack)
    if p.is_dir():
        names = [f.relative_to(p).as_posix() for f in p.rglob("*") if f.is_file()]
        return names, lambda n: (p / n).read_bytes()
    z = zipfile.ZipFile(p)
    return z.namelist(), z.read


def resource(ident, folder, ext=""):
    ns, path = ident.split(":", 1) if ":" in ident else ("minecraft", ident)
    return f"assets/{ns}/{folder}/{path}{ext}"


def trace(pixels, bold):
    """Outline a set of (x, y) pixels (y up). Outer edges clockwise, holes reversed."""

    if bold:
        pixels = {(x + dx, y) for x, y in pixels for dx in (0, 1)}

    edges = {}
    for x, y in pixels:
        # Keep only the pixel sides that face an empty neighbour (filled side on the right).
        for empty, a, b in (((x - 1, y), (x, y), (x, y + 1)),
                            ((x, y + 1), (x, y + 1), (x + 1, y + 1)),
                            ((x + 1, y), (x + 1, y + 1), (x + 1, y)),
                            ((x, y - 1), (x + 1, y), (x, y))):
            if empty not in pixels:
                edges.setdefault(a, []).append(b)
    while edges:
        start = min(edges)
        path, prev, cur = [start], None, start
        while True:
            options = edges[cur]
            nxt = options[0]
            if len(options) > 1 and prev:
                # Pixels touching diagonally: turn right so they stay separate shapes.
                dx, dy = cur[0] - prev[0], cur[1] - prev[1]
                nxt = (cur[0] + dy, cur[1] - dx)
            options.remove(nxt)
            if not options:
                del edges[cur]
            prev, cur = cur, nxt
            if cur == start:
                break
            path.append(cur)
        # Drop points in the middle of straight runs.
        n = len(path)
        yield [p for i, p in enumerate(path)
               if not (path[i - 1][0] == p[0] == path[(i + 1) % n][0]
                       or path[i - 1][1] == p[1] == path[(i + 1) % n][1])]


def read_glyphs(names, read, font_id):
    """Return ({codepoint: sprite}, {codepoint: width of blank characters})."""
    glyphs, spaces, seen, have = {}, {}, set(), set(names)

    def load(ident):
        path = resource(ident, "font", ".json")
        if path in seen:
            return
        seen.add(path)
        if path not in have:
            print("missing font file:", path)
            return
        for p in json.loads(read(path).decode("utf-8-sig"))["providers"]:
            if p.get("filter", {}).get("uniform"):
                continue  # only used with "Force Unicode Font"
            if p["type"] == "space":
                for ch, advance in p["advances"].items():
                    spaces.setdefault(ord(ch), advance)
            elif p["type"] == "reference":
                load(p["id"])
            elif p["type"] == "bitmap":
                tex = resource(p["file"], "textures")
                if tex not in have:
                    print("missing texture (not in this pack):", tex)
                    continue
                img = Image.open(io.BytesIO(read(tex))).convert("RGBA")
                rows = p["chars"]
                w, h = img.width // len(rows[0]), img.height // len(rows)
                for r, row in enumerate(rows):
                    for c, ch in enumerate(row):
                        if ch == "\0" or ord(ch) in glyphs:
                            continue
                        alpha = img.crop((c * w, r * h, (c + 1) * w, (r + 1) * h)).getchannel("A")
                        px = {(x, h - 1 - y) for y in range(h) for x in range(w)
                              if alpha.getpixel((x, y)) >= 128}
                        if px:
                            glyphs[ord(ch)] = (px, w, h, p.get("ascent", 7), p.get("height", 8))
            else:
                print("skipped provider type:", p["type"])

    load(font_id)
    return glyphs, spaces


def css_ranges(codepoints):
    runs = []
    for cp in sorted(codepoints):
        if runs and cp == runs[-1][1] + 1:
            runs[-1][1] = cp
        else:
            runs.append([cp, cp])
    return ",".join(f"U+{a:04X}" if a == b else f"U+{a:04X}-{b:04X}" for a, b in runs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("-o", "--out", default="Minecraft.ttf")
    ap.add_argument("--font", default="minecraft:default")
    ap.add_argument("--allFormats", action="store_true")
    ap.add_argument("--woff", action="store_true")
    ap.add_argument("--woff2", action="store_true")
    ap.add_argument("--bold", action="store_true")
    args = ap.parse_args()

    if not LICENSE_FILE.is_file():
        raise SystemExit(f"License file not found: {LICENSE_FILE}")
    # Strip the HTML tags from the Markdown license file.
    license_text = re.sub(r"<[^>]+>", "", LICENSE_FILE.read_text(encoding="utf-8-sig")).strip()

    names, read = opener(args.pack)
    glyphs, spaces = read_glyphs(names, read, args.font)
    if not glyphs:
        raise SystemExit("No glyphs found. Check the pack path and --font.")

    order, cmap = [".notdef"], {}
    shapes, metrics = {".notdef": TTGlyphPen(None).glyph()}, {".notdef": (EM, 0)}
    for cp, (px, w, h, ascent, height) in sorted(glyphs.items()):
        name = f"u{cp:04X}"
        scale = PX * height / h  # units per texture pixel
        base = (ascent - height) * PX  # bottom of the sprite cell
        pen = TTGlyphPen(None)
        for contour in trace(px, args.bold):
            pts = [(round(x * scale), round(y * scale + base)) for x, y in contour]
            pen.moveTo(pts[0])
            for pt in pts[1:]:
                pen.lineTo(pt)
            pen.closePath()
        order.append(name)
        cmap[cp] = name
        shapes[name] = pen.glyph()
        # Minecraft advance: rightmost used pixel column, plus a 1px gap (+ another 1px if bold).
        right = max(x for x, _ in px) + 1 + (1 if args.bold else 0)
        metrics[name] = ((int(right * height / h + 0.5) + 1) * PX, round(min(x for x, _ in px) * scale))

    if 0x20 in spaces:
        spaces.setdefault(0xA0, spaces[0x20])  # non-breaking space, as in the wiki font
    for cp, advance in sorted(spaces.items()):
        if cp not in cmap and advance >= 0:
            name = f"u{cp:04X}"
            order.append(name)
            cmap[cp] = name
            shapes[name] = TTGlyphPen(None).glyph()
            metrics[name] = (PX * (5 if args.bold else 4), 0) # exact width of spaces in-game

    fb = FontBuilder(EM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(shapes)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=EM, descent=0)
    fb.setupNameTable({
        "copyright": COPYRIGHT,
        "familyName": FAMILY,
        "styleName": STYLE,
        "uniqueFontIdentifier": f"{FULL_NAME} : {VERSION}",
        "fullName": FULL_NAME,
        "version": f"Version {VERSION}",
        "psName": POSTSCRIPT_NAME,
        "description": DESCRIPTION,
        "designer": DESIGNER,
        "designerURL": DESIGNER_URL,
        "licenseInfoURL": LICENSE_URL,
        "licenseDescription": license_text,
    }, mac=False)
    fb.font["head"].fontRevision = float(VERSION)
    # Rendering settings, matching the wiki font
    fb.font["head"].flags = 0b1011  # includes "use whole-pixel sizes when hinting"
    fb.font["head"].lowestRecPPEM = 8
    gasp = fb.font["gasp"] = newTable("gasp")
    gasp.version, gasp.gaspRange = 1, {0xFFFF: 2}  # smoothing on, at every size
    fb.setupOS2(sTypoAscender=EM, sTypoDescender=0, usWinAscent=EM, usWinDescent=0)
    fb.setupPost()
    fb.save(args.out)
    print(f"wrote {args.out} with {len(cmap)} glyphs")

    print("CSS unicode-range:", css_ranges(cmap))

    if args.woff or args.allFormats:
        fb.font.flavor = "woff"
        out = str(Path(args.out).with_suffix(".woff"))
        fb.font.save(out)
        print("wrote", out)
    if args.woff2 or args.allFormats:
        fb.font.flavor = "woff2"
        out = str(Path(args.out).with_suffix(".woff2"))
        fb.font.save(out)
        print("wrote", out)


if __name__ == "__main__":
    main()
