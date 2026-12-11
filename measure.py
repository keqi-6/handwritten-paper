# -*- coding: utf-8 -*-
"""从一张信纸参考页（扫描或导出的 PNG）量出版式参数，输出可直接粘进配置的 JSON。

用法：
    python measure.py assets/reference_page.png --json
"""
import argparse
import json

import numpy as np
from PIL import Image


def measure(path, red_frac=0.4, ink_thr=330):
    img = np.asarray(Image.open(path).convert("RGB")).astype(int)
    h, w, _ = img.shape
    r, g, b = img[:, :, 0], img[:, :, 1], img[:, :, 2]
    red = (r > 110) & (r - g > 35) & (r - b > 35)
    dark = img.sum(axis=2) < ink_thr

    rows = red.mean(axis=1)
    ys = [i for i, v in enumerate(rows) if v > red_frac]
    groups = []
    for y in ys:
        if groups and y - groups[-1][-1] <= 3:
            groups[-1].append(y)
        else:
            groups.append([y])
    # 抬头那根粗线高度明显大于普通横线，按高度过滤
    centers = [int(np.mean(g)) for g in groups if len(g) <= 8]

    ink_rows = dark.sum(axis=1)
    ink_ys = [i for i, v in enumerate(ink_rows) if v > 3]
    ink_ys = [y for y in ink_ys if centers and centers[0] < y < centers[-1] + 60]

    # 在几条横线上取红色像素的左右端点作为版心
    band_rows = []
    for c in centers[1:6] or centers[:1]:
        band_rows.append(red[max(c - 1, 0):c + 2])
    band = np.concatenate(band_rows, axis=0) if band_rows else red
    cols = band.mean(axis=0)
    xs = [i for i, v in enumerate(cols) if v > 0.5]
    return {
        "page": {"width": int(w), "height": int(h)},
        "layout": {
            "line_y": centers,
            "lines_per_page": len(centers),
            "margin_left": int(xs[0]) if xs else 0,
            "margin_right": int(xs[-1]) if xs else int(w),
        },
        "observed": {
            "ink_top": int(min(ink_ys)) if ink_ys else None,
            "ink_bottom": int(max(ink_ys)) if ink_ys else None,
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--red-frac", type=float, default=0.4)
    args = ap.parse_args()
    out = measure(args.image, args.red_frac)
    print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else out)


if __name__ == "__main__":
    main()
