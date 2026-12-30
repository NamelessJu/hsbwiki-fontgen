#!/usr/bin/env python3
"""Turn a Minecraft resource pack's bitmap font glyphs into a TTF.

pip install fonttools pillow
python pack2ttf.py pack.zip -o Hypixel-SkyBlock.ttf      (a folder works too)
Add --woff2 (needs: pip install brotli) to also write a WOFF2.
"""
import argparse, io, json, zipfile
from pathlib import Path
from PIL import Image
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import newTable

EM = 2048
PX = EM // 8  # units per Minecraft font pixel

# Font metadata
FAMILY = "Hypixel SkyBlock"
STYLE = "Regular"
FULL_NAME = "Hypixel SkyBlock Regular"
POSTSCRIPT_NAME = "Hypixel-SkyBlock"
VERSION = "1.4"
COPYRIGHT = "Copyright Hypixel 2026"
DESIGNER = "Hypixel"
DESCRIPTION = ("A font for custom icons in Hypixel SkyBlock. Glyphs were created by Hypixel "
               "and converted to a font by contributors of the Hypixel SkyBlock Wiki.")
LICENSE_FILE = Path(__file__).with_name("LICENSE-SKYBLOCK")  # next to this script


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


def trace(pixels):
    """Outline a set of (x, y) pixels (y up). Outer edges clockwise, holes reversed."""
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
    glyphs, seen, have = {}, set(), set(names)

    def load(ident):
        path = resource(ident, "font", ".json")
        if path in seen:
            return
        seen.add(path)
        if path not in have:
            print("missing font file:", path)
            return
        for p in json.loads(read(path).decode("utf-8-sig"))["providers"]:
            if p["type"] == "reference":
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
    return glyphs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("-o", "--out", default="pack.ttf")
    ap.add_argument("--font", default="minecraft:default")
    ap.add_argument("--woff2", action="store_true")
    args = ap.parse_args()

    if not LICENSE_FILE.is_file():
        raise SystemExit(f"License file not found: {LICENSE_FILE}")
    license_text = LICENSE_FILE.read_text(encoding="utf-8-sig")

    names, read = opener(args.pack)
    glyphs = read_glyphs(names, read, args.font)
    if not glyphs:
        raise SystemExit("No glyphs found. Check the pack path and --font.")

    order, cmap = [".notdef"], {}
    shapes, metrics = {".notdef": TTGlyphPen(None).glyph()}, {".notdef": (EM, 0)}
    for cp, (px, w, h, ascent, height) in sorted(glyphs.items()):
        name = f"u{cp:04X}"
        scale = PX * height / h  # units per texture pixel
        base = (ascent - height) * PX  # bottom of the sprite cell
        pen = TTGlyphPen(None)
        for contour in trace(px):
            pts = [(round(x * scale), round(y * scale + base)) for x, y in contour]
            pen.moveTo(pts[0])
            for pt in pts[1:]:
                pen.lineTo(pt)
            pen.closePath()
        order.append(name)
        cmap[cp] = name
        shapes[name] = pen.glyph()
        # Minecraft advance: rightmost used pixel column, plus a 1px gap.
        right = max(x for x, _ in px) + 1
        metrics[name] = ((int(right * height / h + 0.5) + 1) * PX, round(min(x for x, _ in px) * scale))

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
        "designer": DESIGNER,
        "description": DESCRIPTION,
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

    if args.woff2:
        fb.font.flavor = "woff2"
        out = str(Path(args.out).with_suffix(".woff2"))
        fb.font.save(out)
        print("wrote", out)


if __name__ == "__main__":
    main()