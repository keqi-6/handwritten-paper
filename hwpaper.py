# -*- coding: utf-8 -*-
"""hwpaper：把纯文本论文排版成信纸风格的手写体 PDF。

用法：
    python hwpaper.py --config config.json --text paper.txt --out paper.pdf
"""
import argparse
import json
import math
import os
import random
import re

from PIL import Image, ImageDraw, ImageFont, ImageFilter
from fontTools.ttLib import TTFont

NO_START = set("，。、；：？！）】》”』…,.;:?!)]}%")
NO_END = set("（【《“‘([{")


# ---------------------------------------------------------------- 文本
def load_text(path):
    tag = None
    blocks = {}
    for line in open(path, encoding="utf-8"):
        s = line.rstrip("\n").strip()
        m = re.match(r"^#(TITLE|ABSTRACT|KEYWORDS|BODY|REFS)\b\s*(.*)$", s)
        if m:
            tag = m.group(1)
            blocks.setdefault(tag, [])
            if m.group(2):
                blocks[tag].append(m.group(2))
        elif s and tag:
            blocks[tag].append(s)
    return blocks


def char_units(ch, cfg):
    lay = cfg.get("layout", cfg)
    if ch == " ":
        return lay["space_width"]
    return 1.0 if ord(ch) > 0x2E7F else lay["ascii_width"]


def _wrap_once(text, limit, indent, cfg):
    tokens = re.findall(r"[A-Za-z0-9\[\]\(\)\.\,\:\;\-\/]+|.", text)
    lines, cur, used = [], [], indent
    for tok in tokens:
        u = sum(char_units(c, cfg) for c in tok)
        if used + u > limit + 1e-6:
            if len(tok) == 1 and tok in NO_START and cur:
                cur.append(tok)
                lines.append("".join(cur))
                cur, used = [], 0.0
                continue
            if cur and cur[-1] in NO_END:
                last = cur.pop()
                lines.append("".join(cur))
                cur, used = [last], char_units(last, cfg) + u
            else:
                lines.append("".join(cur))
                cur, used = [], u
        cur.append(tok)
        used += u
    if cur:
        lines.append("".join(cur))
    return lines


def wrap(text, cap, indent, cfg):
    lim = cap
    lines = _wrap_once(text, lim, indent, cfg)
    while (lim > cap - 4 and len(lines) > 1
           and sum(char_units(c, cfg) for c in lines[-1]) < 4):
        lim -= 1
        lines = _wrap_once(text, lim, indent, cfg)
    return lines


# ---------------------------------------------------------------- 字体
class FontPool:
    def __init__(self, entries, fallback):
        self.items = []
        for e in entries:
            path = e["path"]
            self.items.append((path, _cmap(path), float(e.get("weight", 1.0))))
        self.fallback = fallback
        self.fb_set = _cmap(fallback) if fallback and os.path.exists(fallback) else set()
        self.cache = {}

    def pick(self, ch, size):
        cp = ord(ch)
        cands = [(p, w) for p, c, w in self.items if cp in c]
        if cands:
            total = sum(w for _, w in cands)
            r = random.random() * total
            acc = 0.0
            for p, w in cands:
                acc += w
                if r <= acc:
                    return self._font(p, size)
            return self._font(cands[-1][0], size)
        if cp in self.fb_set:
            return self._font(self.fallback, size)
        return self._font(self.items[0][0], size)

    def _font(self, path, size):
        key = (path, size)
        if key not in self.cache:
            self.cache[key] = ImageFont.truetype(path, size)
        return self.cache[key]


def _cmap(path):
    return set(TTFont(path, fontNumber=0, lazy=True).getBestCmap().keys())


# ---------------------------------------------------------------- 绘制
class Renderer:
    def __init__(self, cfg, pool):
        self.cfg = cfg
        self.pool = pool
        self.w = cfg["page"]["width"]
        self.h = cfg["page"]["height"]
        self.shear = math.tan(math.radians(cfg["ink"]["shear_deg"]))

    def _tile(self, ch, font, size, angle):
        bold = self.cfg["ink"]["bold"]
        cw = int(size * 2.1) + 8
        tmp = Image.new("L", (cw, cw), 0)
        d = ImageDraw.Draw(tmp)
        ox, oy = cw // 2, int(size * 1.45)
        d.text((ox, oy), ch, font=font, fill=255, anchor="ls",
               stroke_width=bold, stroke_fill=255)
        if abs(angle) > 0.05:
            tmp = tmp.rotate(angle, resample=Image.BICUBIC, center=(ox, oy))
        return tmp, ox, oy

    def line(self, chars, indent):
        cfg = self.cfg
        lay = cfg["layout"]
        strip = Image.new("L", (self.w, 240), 0)
        span = lay["margin_right"] - lay["margin_left"]
        x_ideal = lay["margin_left"] + indent * lay["char_pitch"] + random.uniform(-5, 5)
        tilt = random.uniform(-3.6, 3.6)
        sway = random.uniform(-2.2, 2.2)
        base = 150
        for ch in chars:
            size = lay["font_size"] + random.choice([-4, -3, -2, -1, 0, 0, 1, 2, 3])
            if ord(ch) < 0x2E80:
                size -= 3
            font = self.pool.pick(ch, size)
            angle = random.uniform(-4.0, 4.0)
            fill = random.randint(175, 255)
            rel = (x_ideal - lay["margin_left"]) / span
            sway = max(-4.0, min(4.0, sway + random.uniform(-0.7, 0.7)))
            dy = int(sway + tilt * rel)
            xj = int(x_ideal + random.uniform(-2.4, 2.4))
            tmp, ox, oy = self._tile(ch, font, size, angle)
            strip.paste(fill, (xj - ox, base + dy - oy), tmp)
            if random.random() < 0.012:
                strip.paste(215, (xj - ox + random.choice([-2, 2]),
                                  base + dy - oy + random.choice([-1, 1])), tmp)
            x_ideal += char_units(ch, cfg) * lay["char_pitch"]
            if ch in NO_START and random.random() < 0.5:
                x_ideal += random.uniform(1.0, 3.0)
        return strip, base

    def paste(self, page, strip, base, y_line):
        sheared = strip.transform(strip.size, Image.AFFINE,
                                  (1, -self.shear, self.shear * base, 0, 1, 0),
                                  resample=Image.BICUBIC)
        layer = Image.new("RGBA", strip.size, tuple(self.cfg["ink"]["color"]) + (0,))
        layer.putalpha(sheared)
        page.alpha_composite(layer, (0, int(y_line) - base - 7 + int(random.uniform(-2.5, 2.5))))

    def centered(self, page, text, y_line, size):
        base = 150
        strip = Image.new("L", (self.w, 240), 0)
        widths = [char_units(c, self.cfg) * size for c in text]
        x = (self.w - sum(widths)) / 2
        for ch, w in zip(text, widths):
            font = self.pool.pick(ch, size)
            tmp, ox, oy = self._tile(ch, font, size, random.uniform(-2.0, 2.0))
            strip.paste(random.randint(200, 255), (int(x - ox), base - oy), tmp)
            x += w
        self.paste(page, strip, base, y_line)

    def ink_marks(self, page):
        cfg = self.cfg
        lay = cfg["layout"]
        for _ in range(random.choice([0, 1, 1, 1, 2])):
            x = random.randint(lay["margin_left"] + 40, lay["margin_right"] - 40)
            y = random.choice(lay["line_y"]) + random.randint(-32, -2)
            r = random.randint(3, 8)
            size = r * 4
            mask = Image.new("L", (size, size), 0)
            d = ImageDraw.Draw(mask)
            for _ in range(random.randint(2, 4)):
                cx = size // 2 + random.randint(-r // 2, r // 2)
                cy = size // 2 + random.randint(-r // 2, r // 2)
                rx = random.randint(max(2, r // 2), r)
                ry = random.randint(max(2, r // 3), r)
                d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=random.randint(90, 150))
            mask = mask.filter(ImageFilter.GaussianBlur(1.8)).point(lambda v: int(v * 0.35))
            layer = Image.new("RGBA", mask.size, tuple(cfg["ink"]["color"]) + (0,))
            layer.putalpha(mask)
            page.alpha_composite(layer, (x - size // 2, y - size // 2))


# ---------------------------------------------------------------- 版面
def build_background(cfg):
    lay = cfg["layout"]
    w, h = cfg["page"]["width"], cfg["page"]["height"]
    bg = Image.new("RGB", (w, h), tuple(cfg["letterhead"].get("background", [255, 255, 255])))
    lh = cfg["letterhead"]
    if lh.get("header_image") and os.path.exists(lh["header_image"]):
        img = Image.open(lh["header_image"]).convert("RGB")
        box = lh["header_box"]
        bg.paste(img.crop(box), (0, 0))
    d = ImageDraw.Draw(bg)
    color = tuple(lh.get("line_color", [205, 28, 34]))
    for y in lay["line_y"]:
        d.rectangle([lay["margin_left"] - 6, y, lay["margin_right"] + 6, y + 1], fill=color)
    if lh.get("footer_image") and os.path.exists(lh["footer_image"]):
        img = Image.open(lh["footer_image"]).convert("RGB")
        y = lh["footer_y"]
        bg.paste(img.crop((0, y, w, h)), (0, y))
    return bg


def body_pages(blocks, cfg):
    lay = cfg["layout"]
    cap = lay["chars_per_line"]
    items = []
    for p in blocks.get("BODY", []):
        if p.startswith("###"):
            items.append((p[3:].strip(), 0.0, "head2"))
        elif p.startswith("##"):
            items.append((p[2:].strip(), 0.0, "head1"))
        else:
            items.append((p, 2.0, "para"))
    lines = []
    for text, indent, kind in items:
        if kind != "para":
            lines.extend((ln, 0.0) for ln in wrap(text, cap, 0.0, cfg))
        else:
            first = True
            for ln in wrap(text, cap, indent, cfg):
                lines.append((ln, indent if first else 0.0))
                first = False
    per = lay["lines_per_page"]
    return [lines[i:i + per] for i in range(0, len(lines), per)]


def render(cfg, blocks):
    pool = FontPool(cfg["fonts"], cfg.get("fallback_font", ""))
    r = Renderer(cfg, pool)
    bg = build_background(cfg)
    lay = cfg["layout"]
    pages = []
    if cfg.get("cover", {}).get("enabled"):
        pages.append(make_cover(cfg, blocks))
    if blocks.get("TITLE") and blocks.get("ABSTRACT"):
        page = bg.convert("RGBA")
        r.centered(page, blocks["TITLE"][0], lay["line_y"][0], lay["font_size"] + 8)
        r.centered(page, "摘　要", lay["line_y"][1], lay["font_size"] + 6)
        row = 2
        for p in blocks["ABSTRACT"]:
            first = True
            for ln in wrap(p, lay["chars_per_line"], 2.0, cfg):
                strip, base = r.line(ln, 2.0 if first else 0.0)
                r.paste(page, strip, base, lay["line_y"][row])
                row += 1
                first = False
        row += 1
        kw = "关键词：" + "；".join(blocks.get("KEYWORDS", []))
        first = True
        for ln in wrap(kw, lay["chars_per_line"], 2.0, cfg):
            strip, base = r.line(ln, 2.0 if first else 0.0)
            r.paste(page, strip, base, lay["line_y"][row])
            row += 1
            first = False
        r.ink_marks(page)
        pages.append(page.convert("RGB"))
    for spec in body_pages(blocks, cfg):
        page = bg.convert("RGBA")
        for j, (text, indent) in enumerate(spec):
            strip, base = r.line(text, indent)
            r.paste(page, strip, base, lay["line_y"][j])
        r.ink_marks(page)
        pages.append(page.convert("RGB"))
    if blocks.get("REFS"):
        page = bg.convert("RGBA")
        r.centered(page, "参考文献", lay["line_y"][0], lay["font_size"] + 4)
        row = 1
        for ref in blocks["REFS"]:
            for ln in wrap(ref, lay["chars_per_line"], 0.0, cfg):
                strip, base = r.line(ln, 0.0)
                r.paste(page, strip, base, lay["line_y"][row])
                row += 1
        r.ink_marks(page)
        pages.append(page.convert("RGB"))
    return pages


def make_cover(cfg, blocks):
    cv = cfg["cover"]
    w, h = cfg["page"]["width"], cfg["page"]["height"]
    page = Image.new("RGB", (w, h), tuple(cv.get("background", [255, 255, 255])))
    if cv.get("template") and os.path.exists(cv["template"]):
        tpl = Image.open(cv["template"]).convert("RGB").resize((w, h), Image.LANCZOS)
        if cv.get("template_box"):
            x0, y0, x1, y1 = cv["template_box"]
            page.paste(tpl.crop((x0, y0, x1, y1)), (x0, y0))
    d = ImageDraw.Draw(page)
    if cv.get("course_title"):
        ct = cv["course_title"]
        font = ImageFont.truetype(cv["title_font"], cv.get("title_size", 96))
        tw = font.getlength(ct)
        d.text(((w - tw) / 2, cv.get("title_y", 870)), ct, font=font,
               fill=(20, 20, 20))
    if cv.get("title_rule"):
        d.line(cv["title_rule"], fill=(40, 40, 40), width=3)
    pool = FontPool(cfg["fonts"], cfg.get("fallback_font", ""))
    for f in cv.get("fields", []):
        lf = ImageFont.truetype(cv.get("title_font"), f.get("label_size", 60))
        d.text((f["label_x"], f["y"] - 8), f["label"], font=lf,
               fill=(25, 25, 25), anchor="ls")
        d.line([(f["line_x0"], f["y"] + 4), (f["line_x1"], f["y"] + 4)],
               fill=(60, 60, 60), width=2)
        val = f.get("value", "")
        if f.get("value_from") == "title":
            val = blocks.get("TITLE", [""])[0]
        base_size = f.get("size", 58)
        if len(val) * base_size > (f["line_x1"] - f["line_x0"] - 30):
            base_size = int((f["line_x1"] - f["line_x0"] - 30) / max(1, len(val)))
        x = f["line_x0"] + 10
        for ch in val:
            size = base_size + random.choice([-3, -2, -1, 0, 1, 2])
            font = pool.pick(ch, size)
            tmp = Image.new("L", (int(size * 2.1) + 8, int(size * 2.1) + 8), 0)
            dd = ImageDraw.Draw(tmp)
            ox, oy = tmp.size[0] // 2, int(size * 1.45)
            dd.text((ox, oy), ch, font=font, fill=255, anchor="ls",
                    stroke_width=cfg["ink"]["bold"], stroke_fill=255)
            tmp = tmp.rotate(random.uniform(-3, 3), resample=Image.BICUBIC, center=(ox, oy))
            page.paste((20, 20, 20), (int(x) - ox, int(f["y"] - 6) - oy), tmp)
            x += char_units(ch, cfg) * base_size
    if cv.get("date"):
        dt = cv["date"]
        base = 150
        strip = Image.new("L", (w, 240), 0)
        widths = [char_units(c, cfg) * cv.get("date_size", 56) for c in dt]
        x = (w - sum(widths)) / 2
        for ch_, wd in zip(dt, widths):
            font = pool.pick(ch_, cv.get("date_size", 56))
            tmp = Image.new("L", (int(cv.get("date_size", 56) * 2.1) + 8,) * 2, 0)
            dd = ImageDraw.Draw(tmp)
            ox, oy = tmp.size[0] // 2, int(cv.get("date_size", 56) * 1.45)
            dd.text((ox, oy), ch_, font=font, fill=255, anchor="ls",
                    stroke_width=cfg["ink"]["bold"], stroke_fill=255)
            strip.paste(230, (int(x - ox), base - oy), tmp)
            x += wd
        s = math.tan(math.radians(cfg["ink"]["shear_deg"]))
        sheared = strip.transform(strip.size, Image.AFFINE, (1, -s, s * base, 0, 1, 0),
                                  resample=Image.BICUBIC)
        page.paste((20, 20, 20), (0, cv.get("date_y", 3120) - base), sheared)
    return page.convert("L").convert("RGB")


def main():
    ap = argparse.ArgumentParser(description="把纯文本论文排版成手写体 PDF")
    ap.add_argument("--config", required=True)
    ap.add_argument("--text", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--png-dir", default=None, help="同时导出每页 PNG")
    args = ap.parse_args()
    if args.seed is not None:
        random.seed(args.seed)
    cfg = json.load(open(args.config, encoding="utf-8-sig"))
    blocks = load_text(args.text)
    pages = render(cfg, blocks)
    if args.png_dir:
        os.makedirs(args.png_dir, exist_ok=True)
        for i, p in enumerate(pages, 1):
            p.save(os.path.join(args.png_dir, f"page-{i:02d}.png"))
    pages[0].save(args.out, save_all=True, append_images=pages[1:],
                  resolution=float(cfg["page"].get("dpi", 300)))
    print(f"{len(pages)} pages -> {args.out}")


if __name__ == "__main__":
    main()
