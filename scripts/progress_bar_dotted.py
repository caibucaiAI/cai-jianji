#!/usr/bin/env python3
"""
Reusable Hand-Drawn Dotted Route Progress Bar (手绘圆点路线进度条 · 通用模板)
for cai-jianji 3:4 (1080x1440) pure-white / cream-pink screen-recording videos.

Features:
- Frameless pure-white top bar (1080x150, ~10.4% of 1440px height, no big top title)
- Hand-drawn soft-pink chalk brush stroke (#EE8AAE) for completed route + gray chalk dots for upcoming + warm-gold finish star
- fenbi.ttf chapter labels (30pt inactive, 35pt active in matching #EE8AAE soft pink, supports any 3-6 chapters)
- Built-in head presets + custom avatar support:
  * head_style="xmas" (default): dual-state xmas heads (walking -> caicai_head_xmas_side_C.png + 1.8px bob;
    arriving at chapter station -> caicai_head_xmas_front_B.png; head_h=70, head_bottom_y=134)
  * head_style="daily": everyday Caicai hand-drawn avatar (caicai_head_avatar.png; head_h=54, head_bottom_y=122)
  * Or pass custom head_front_path / head_side_path for any future theme
- Pre-rendered caching (<0.3ms/frame) for fast 30fps video compositing.

Usage (Python):
    from progress_bar_dotted import DottedProgressBar
    # Everyday video:
    bar = DottedProgressBar(["开场", "痛点", "实操演示", "总结"], head_style="daily")
    # Christmas / dual-state video:
    bar = DottedProgressBar(["开场", "单猫唱歌", "多猫跳舞", "带货Vlog", "收尾"], head_style="xmas")
    # At chapter station:
    bar_img = bar.render(active_idx=2, progress_x=bar.xs[2], at_station=True)
    # Walking between chapters:
    bar_img = bar.render(active_idx=1, progress_x=420, at_station=False, bob_y=1.2)

Usage (CLI quick preview):
    uv run --offline --quiet --python 3.12 --with pillow --with numpy \\
      python scripts/progress_bar_dotted.py --chapters "开场,痛点,实操,总结" --head-style daily --out preview.png
"""

import argparse
import os
import math
import random
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_FENBI = os.path.join(SKILL_DIR, "assets", "fonts", "fenbi.ttf")
DEFAULT_HEAD_FRONT = os.path.join(SKILL_DIR, "assets", "caicai_poses", "caicai_head_xmas_front_B.png")
DEFAULT_HEAD_SIDE = os.path.join(SKILL_DIR, "assets", "caicai_poses", "caicai_head_xmas_side_C.png")
DEFAULT_HEAD_DAILY = os.path.join(SKILL_DIR, "assets", "caicai_poses", "caicai_head_avatar.png")

SOFT_PINK = (238, 138, 174)  # #EE8AAE unified active title & chalk stroke


def _load_font(path, size):
    return ImageFont.truetype(path, size)


def _draw_centered(draw, text, cx, cy, font, fill):
    bb = draw.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text((cx - tw / 2 - bb[0], cy - th / 2 - bb[1]), text, font=font, fill=fill)


def _add_soft_backing(im, bg_rgb):
    """For transparent-interior line-art avatars, place a crisp bg-colored oval behind the face so track lines never bleed through."""
    w, h = im.size
    backing = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(backing)
    bd.ellipse([int(w * 0.14), int(h * 0.14), int(w * 0.86), int(h * 0.90)], fill=bg_rgb + (255,))
    backing.alpha_composite(im)
    return backing


class DottedProgressBar:
    def __init__(
        self,
        chapters,
        width=1080,
        bar_h=150,
        track_y=94,
        text_cy=32,
        head_bottom_y=None,
        head_h=None,
        accent_rgb=SOFT_PINK,
        bg_rgb=(255, 255, 255),
        show_star=True,
        head_style="xmas",
        font_path=DEFAULT_FENBI,
        head_front_path=None,
        head_side_path=None,
    ):
        self.chapters = list(chapters)
        self.W = width
        self.bar_h = bar_h
        self.track_y = track_y
        self.text_cy = text_cy
        self.accent_rgb = accent_rgb
        self.bg_rgb = bg_rgb
        self.head_style = head_style

        is_daily = (head_style == "daily" and head_front_path is None and head_side_path is None)
        if head_h is None:
            head_h = 54 if is_daily else 70
        if head_bottom_y is None:
            head_bottom_y = 122 if is_daily else 134
        self.head_bottom_y = head_bottom_y

        if head_front_path is None:
            head_front_path = DEFAULT_HEAD_DAILY if is_daily else DEFAULT_HEAD_FRONT
        if head_side_path is None:
            head_side_path = head_front_path if is_daily else DEFAULT_HEAD_SIDE

        n = len(self.chapters)
        if n == 5 and width == 1080:
            self.xs = [124, 314, 536, 756, 944]
        elif n == 4 and width == 1080:
            self.xs = [148, 412, 686, 932]
        else:
            margin_l, margin_r = 124, 136
            span = width - margin_l - margin_r
            self.xs = [int(round(margin_l + span * i / max(1, n - 1))) for i in range(n)]

        # 1. Pre-render full soft-pink chalk brush stroke
        pink_layer = Image.new("RGBA", (width, bar_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(pink_layer)
        rng = random.Random(55)
        x0, x1 = self.xs[0] - 28, self.xs[-1] + 20
        steps = max(2, int((x1 - x0) * 1.4))
        r, g, b = accent_rgb
        for i in range(steps + 1):
            t = i / steps
            x = x0 + (x1 - x0) * t
            yw = track_y + math.sin(x * 0.024 + 0.7) * 1.5 + math.cos(x * 0.024 * 2.1) * 0.52
            lh = 3.4 * (0.72 + 0.28 * min(1.0, min(t * 28.0, (1.0 - t) * 28.0)))
            for _ in range(14):
                dx = rng.uniform(-2.2, 2.2)
                dy = max(-lh * 1.08, min(lh * 1.08, rng.gauss(0, lh * 0.48)))
                rad = rng.uniform(1.1, 2.8)
                a = int(rng.uniform(145, 238) * max(0.25, 1.0 - 0.55 * abs(dy) / max(1.0, lh)))
                d.ellipse(
                    [x + dx - rad, yw + dy - rad, x + dx + rad, yw + dy + rad],
                    fill=(
                        max(0, min(255, r + rng.randint(-6, 8))),
                        max(0, min(255, g + rng.randint(-6, 8))),
                        max(0, min(255, b + rng.randint(-6, 8))),
                        a,
                    ),
                )
        arr = np.array(pink_layer)
        arr[:, :, 3] = np.clip(
            arr[:, :, 3] * np.random.default_rng(155).uniform(0.76, 1.08, size=arr[:, :, 3].shape), 0, 255
        ).astype(np.uint8)
        self.pink_layer = Image.fromarray(arr)

        # 2. Pre-render gray chalk upcoming dots
        gray_layer = Image.new("RGBA", (width, bar_h), (0, 0, 0, 0))
        dg = ImageDraw.Draw(gray_layer)
        rng2 = random.Random(66)
        x = self.xs[0]
        while x <= self.xs[-1] + 24:
            yw = track_y + math.sin(x * 0.025) * 1.3 + rng2.uniform(-0.8, 0.8)
            for _ in range(9):
                dx, dy, rr = rng2.gauss(0, 1.12), rng2.gauss(0, 1.12), rng2.uniform(1.1, 2.3)
                dg.ellipse(
                    [x + dx - rr, yw + dy - rr, x + dx + rr, yw + dy + rr],
                    fill=(208, 198, 202, int(rng2.uniform(145, 225))),
                )
            x += 19 + rng2.uniform(-1.5, 1.5)
        self.gray_layer = gray_layer

        # 3. Pre-render chapter title plates + warm-gold finish star
        f_ch = _load_font(font_path, 30 if n >= 5 else 31)
        f_ch_act = _load_font(font_path, 35 if n >= 5 else 36)
        self.plates = []
        for act_idx in range(n):
            plate = Image.new("RGBA", (width, bar_h), bg_rgb + (255,))
            pd = ImageDraw.Draw(plate)
            for idx, (label, cx) in enumerate(zip(self.chapters, self.xs)):
                is_act, is_done = idx == act_idx, idx < act_idx
                col = accent_rgb + (255,) if is_act else ((108, 98, 102, 255) if is_done else (178, 170, 174, 255))
                _draw_centered(pd, label, cx, text_cy, f_ch_act if is_act else f_ch, col)
            if show_star:
                cx_s, cy_s, outer_r = self.xs[-1] + 44, track_y - 1, 10
                pts = [
                    (
                        cx_s + math.cos(-math.pi / 2 + i * math.pi / 5) * (outer_r if i % 2 == 0 else outer_r * 0.44),
                        cy_s + math.sin(-math.pi / 2 + i * math.pi / 5) * (outer_r if i % 2 == 0 else outer_r * 0.44),
                    )
                    for i in range(10)
                ]
                pd.polygon(pts, fill=(248, 204, 96, 255))
                pd.line(pts + [pts[0]], fill=(96, 84, 72, 235), width=2, joint="curve")
            self.plates.append(plate)

        # 4. Load & resize Caicai heads
        hb = Image.open(head_front_path).convert("RGBA")
        hc = Image.open(head_side_path).convert("RGBA")
        if is_daily:
            hb = _add_soft_backing(hb, bg_rgb)
            hc = _add_soft_backing(hc, bg_rgb)
        self.head_front = hb.resize((int(round(hb.width * head_h / hb.height)), head_h), Image.Resampling.LANCZOS)
        self.head_side = hc.resize((int(round(hc.width * head_h / hc.height)), head_h), Image.Resampling.LANCZOS)

    def state_at_time(self, t, chapter_ranges, dwell_sec=1.8):
        """Compute (active_idx, progress_x, at_station, bob_y) for timestamp t given [(t0, t1), ...]."""
        last = len(chapter_ranges) - 1
        for idx, (s, e) in enumerate(chapter_ranges):
            if t < e or idx == last:
                if idx == last:
                    return (last, float(self.xs[last]), True, 0.0)
                if t - s < dwell_sec:
                    return (idx, float(self.xs[idx]), True, 0.0)
                frac = min(1.0, max(0.0, (t - (s + dwell_sec)) / max(0.1, e - s - dwell_sec)))
                px = self.xs[idx] + frac * (self.xs[idx + 1] - 20 - self.xs[idx])
                return (idx, px, False, math.sin(t * 7.0) * 1.8)
        return (last, float(self.xs[last]), True, 0.0)

    def render(self, active_idx, progress_x, at_station=False, bob_y=0.0):
        """Return crisp 1080x150 RGB PIL Image of the progress bar."""
        bar = self.plates[active_idx].copy()
        px_end = max(0, min(self.W, int(round(progress_x - 10))))
        if px_end > self.xs[0] - 28:
            bar.alpha_composite(self.pink_layer.crop((0, 0, px_end, self.bar_h)), (0, 0))
        gx_start = max(0, min(self.W, int(round(progress_x + 28))))
        if gx_start < self.W:
            bar.alpha_composite(self.gray_layer.crop((gx_start, 0, self.W, self.bar_h)), (gx_start, 0))

        ov = Image.new("RGBA", (self.W, self.bar_h), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for cx in self.xs:
            if abs(cx - progress_x) < 28:
                continue
            yw = self.track_y + math.sin(cx * 0.024) * 1.4
            if cx < progress_x:
                od.ellipse([cx - 6, yw - 6, cx + 6, yw + 6], fill=self.accent_rgb + (255,), outline=self.bg_rgb + (255,), width=2)
            else:
                od.ellipse([cx - 5.5, yw - 5.5, cx + 5.5, yw + 5.5], fill=self.bg_rgb + (255,), outline=(198, 188, 194, 255), width=2)
        bar.alpha_composite(ov)

        head = self.head_front if at_station else self.head_side
        bar.alpha_composite(head, (int(round(progress_x - head.width / 2)), int(round(self.head_bottom_y + bob_y - head.height))))
        return bar.convert("RGB")


def _cli():
    p = argparse.ArgumentParser(description="Quick preview for cai-jianji DottedProgressBar")
    p.add_argument("--chapters", default="开场,单猫唱歌,多猫跳舞,带货Vlog,收尾", help="Comma-separated chapter titles (3-6)")
    p.add_argument("--head-style", choices=["xmas", "daily"], default="xmas", help="Avatar preset: xmas (dual-state) or daily")
    p.add_argument("--active", type=int, default=2, help="Active chapter index (0-based)")
    p.add_argument("--walking", action="store_true", help="Render mid-segment walking state instead of at-station")
    p.add_argument("--out", default="", help="Optional output PNG path")
    args = p.parse_args()

    chapters = [c.strip() for c in args.chapters.split(",") if c.strip()]
    bar = DottedProgressBar(chapters, head_style=args.head_style)
    act = max(0, min(len(chapters) - 1, args.active))
    if args.walking and act < len(chapters) - 1:
        px = (bar.xs[act] + bar.xs[act + 1]) / 2.0
        im = bar.render(act, px, at_station=False, bob_y=1.2)
    else:
        im = bar.render(act, bar.xs[act], at_station=True)

    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        im.save(args.out)
        print(f"Saved preview ({args.head_style}): {args.out} {im.size}")
    else:
        print(f"Smoke test OK ({args.head_style}): {im.size}")


if __name__ == "__main__":
    _cli()
