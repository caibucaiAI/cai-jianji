#!/usr/bin/env python3
"""
菜菜手绘定格动画引擎（doodle_engine v2 — 全黑线绘本风 + 动作素材库 + 真实 Foley 音效 + AI 概念图示原语）
- 极速渲染：10fps 手绘定格帧 -> ffmpeg 封装 30fps（1拍3 定格质感，4秒成片仅需 3-5 秒！）
- 3 帧循环手绘重描微差（Line Boil 沸腾线，5Hz 呼吸感）
- 内置：方案②全身填白动作库加载器、绘本填白/柔粉地影、AI 概念图示原语（箭头/气泡/概念卡）、情景真实 Foley 混音器
- 适用于 Antigravity 与 Codex 直接复用
"""

import math
import os
import subprocess
import wave
from collections import deque

import numpy as np
from PIL import Image, ImageDraw, ImageOps

# ---------- 核心视觉规范常量 ----------
W, H = 1080, 1440
SS = 2  # 2x supersampling for crisp antialiased strokes
SW, SH = W * SS, H * SS

BG_PINK = (253, 229, 242)      # #FDE5F2 菜菜粉底
INK_BLACK = (34, 31, 32)       # #221F20 暖炭黑马克笔主线（默认统一黑线绘本风）
ACCENT_PINK = (244, 132, 168)  # #F484A8 柔粉点缀（呼应菜菜腮红）
FILL_WHITE = (255, 255, 255)   # #FFFFFF 绘本纯白填色
FILL_WARM = (255, 252, 253)    # #FFFCFD 极淡暖白（手机/卡片底）
SHADOW_PINK = (244, 214, 228)  # #F4D6E4 极柔粉地影（不画硬地平线）
WHITE = FILL_WHITE             # 向后兼容旧脚本

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE_ROOT = os.path.abspath(os.path.join(TOOLS_DIR, ".."))
POSE_LIB_DIR = os.path.join(WORKSPACE_ROOT, "素材", "caicai_poses")
SFX_LIB_DIR = os.path.join(WORKSPACE_ROOT, "素材", "sfx")
FFMPEG_BIN = "/Users/caitlyn/.local/bin/ffmpeg" if os.path.exists("/Users/caitlyn/.local/bin/ffmpeg") else "ffmpeg"


# ---------- 基础缓动与手绘曲线 ----------
def clamp01(x):
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def ease_out(t):
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 2.4


def ease_in_out(t):
    t = clamp01(t)
    return 3 * t * t - 2 * t * t * t


def prog(t, start, dur):
    if t <= start:
        return 0.0
    if dur <= 0:
        return 1.0
    return clamp01((t - start) / dur)


def _hash_noise(seed, idx):
    v = math.sin(seed * 127.1 + idx * 311.7) * 43758.5453123
    return (v - math.floor(v)) * 2.0 - 1.0


def perturb_control_pts(pts, jitter=3.2, seed=1, boil_slot=0):
    if jitter <= 0:
        return [tuple(p) for p in pts]
    out = []
    for i, (x, y) in enumerate(pts):
        bx = _hash_noise(seed * 13 + 1, i * 2) * (jitter * 0.75)
        by = _hash_noise(seed * 13 + 7, i * 2 + 1) * (jitter * 0.75)
        fx = _hash_noise(seed * 37 + boil_slot * 101 + 3, i * 2) * (jitter * 0.55)
        fy = _hash_noise(seed * 37 + boil_slot * 101 + 9, i * 2 + 1) * (jitter * 0.55)
        out.append((x + bx + fx, y + by + fy))
    return out


def catmull_rom(pts, samples_per_seg=10):
    pts = [tuple(p) for p in pts]
    if len(pts) < 2:
        return pts
    if len(pts) == 2:
        p0, p1 = pts
        return [
            (p0[0] + (p1[0] - p0[0]) * i / samples_per_seg,
             p0[1] + (p1[1] - p0[1]) * i / samples_per_seg)
            for i in range(samples_per_seg + 1)
        ]
    p_start = (2 * pts[0][0] - pts[1][0], 2 * pts[0][1] - pts[1][1])
    p_end = (2 * pts[-1][0] - pts[-2][0], 2 * pts[-1][1] - pts[-2][1])
    ext = [p_start] + pts + [p_end]
    out = []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        for j in range(samples_per_seg):
            u = j / samples_per_seg
            u2, u3 = u * u, u * u * u
            x = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * u + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * u2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * u3)
            y = 0.5 * (2 * p1[1] + (-p0[1] + p2[1]) * u + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * u2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * u3)
            out.append((x, y))
    out.append(pts[-1])
    return out


def resample_uniform(pts, step=5.0):
    if len(pts) < 2:
        return pts
    arr = np.asarray(pts, dtype=np.float64)
    diffs = np.diff(arr, axis=0)
    lens = np.hypot(diffs[:, 0], diffs[:, 1])
    cum = np.concatenate([[0.0], np.cumsum(lens)])
    total = cum[-1]
    if total < 1e-6:
        return [tuple(arr[0])]
    n = max(2, int(math.ceil(total / step)) + 1)
    s = np.linspace(0.0, total, n)
    return list(zip(np.interp(s, cum, arr[:, 0]).tolist(), np.interp(s, cum, arr[:, 1]).tolist()))


def wobble_polyline(pts, amp=2.6, seed=1, boil_slot=0):
    if len(pts) < 3 or amp <= 0:
        return pts
    arr = np.asarray(pts, dtype=np.float64)
    n = len(arr)
    tang = np.zeros_like(arr)
    tang[1:-1] = arr[2:] - arr[:-2]
    tang[0] = arr[1] - arr[0]
    tang[-1] = arr[-1] - arr[-2]
    norms = np.hypot(tang[:, 0], tang[:, 1])
    norms = np.where(norms < 1e-6, 1.0, norms)
    nx, ny = -tang[:, 1] / norms, tang[:, 0] / norms

    u = np.linspace(0.0, 1.0, n)
    env = 0.35 + 0.65 * np.sin(np.pi * u)
    p1 = seed * 2.13 + boil_slot * 1.15
    p2 = seed * 4.71 + boil_slot * 2.05
    w = (0.65 * np.sin(2 * np.pi * (1.6 + (seed % 3) * 0.4) * u + p1) + 0.35 * np.sin(2 * np.pi * (3.7 + (seed % 4) * 0.3) * u + p2)) * amp * env
    arr[:, 0] += nx * w
    arr[:, 1] += ny * w
    return list(zip(arr[:, 0].tolist(), arr[:, 1].tolist()))


def sketch_curve(pts, seed=1, boil_slot=0, jitter=3.2, wobble=2.4, step=5.0):
    p = perturb_control_pts(pts, jitter=jitter, seed=seed, boil_slot=boil_slot)
    smooth = catmull_rom(p, samples_per_seg=10)
    res = resample_uniform(smooth, step=step)
    return wobble_polyline(res, amp=wobble, seed=seed, boil_slot=boil_slot)


def transform_pts(pts, tx=0.0, ty=0.0, rot_deg=0.0, scale=1.0, pivot=(0.0, 0.0)):
    if tx == 0 and ty == 0 and rot_deg == 0 and scale == 1.0:
        return pts
    px, py = pivot
    rad = math.radians(rot_deg)
    c, s = math.cos(rad), math.sin(rad)
    return [
        ((x - px) * scale * c - (y - py) * scale * s + px + tx,
         (x - px) * scale * s + (y - py) * scale * c + py + ty)
        for x, y in pts
    ]


# ---------- 绘制原语（含绘本局部填白、柔粉地影与 AI 概念图示） ----------
def fill_poly(draw, pts, fill_color=FILL_WHITE, clip=None):
    if len(pts) < 3:
        return
    if clip is not None:
        cx0, cy0, cx1, cy1 = clip
        spts = [(max(cx0, min(cx1, x)) * SS, max(cy0, min(cy1, y)) * SS) for (x, y) in pts]
    else:
        spts = [(x * SS, y * SS) for (x, y) in pts]
    draw.polygon(spts, fill=fill_color)


def draw_ground_shadow(draw, cx, cy, rx, ry, color=SHADOW_PINK):
    draw.ellipse([(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS], fill=color)


def draw_doodle(draw, pts, progress=1.0, width=9.0, color=INK_BLACK, clip=None):
    if progress <= 0.002 or len(pts) < 2:
        return
    max_idx = progress * (len(pts) - 1)
    idx = int(max_idx)
    frac = max_idx - idx
    sub = pts[: idx + 1]
    if idx < len(pts) - 1 and frac > 1e-4:
        p0, p1 = pts[idx], pts[idx + 1]
        sub.append((p0[0] + (p1[0] - p0[0]) * frac, p0[1] + (p1[1] - p0[1]) * frac))
    if len(sub) < 2:
        return

    w_ss = max(2, int(round(width * SS)))
    r = w_ss * 0.5
    if clip is not None:
        cx0, cy0, cx1, cy1 = clip
        runs, cur = [], []
        for x, y in sub:
            if cx0 <= x <= cx1 and cy0 <= y <= cy1:
                cur.append((x * SS, y * SS))
            else:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
        if len(cur) >= 2:
            runs.append(cur)
    else:
        runs = [[(x * SS, y * SS) for x, y in sub]]

    for run in runs:
        draw.line(run, fill=color, width=w_ss, joint="curve")
        x0, y0 = run[0]
        x1, y1 = run[-1]
        draw.ellipse((x0 - r, y0 - r, x0 + r, y0 + r), fill=color)
        draw.ellipse((x1 - r, y1 - r, x1 + r, y1 + r), fill=color)


def draw_dot(draw, x, y, radius, progress=1.0, color=INK_BLACK, clip=None, seed=1, boil_slot=0):
    if progress <= 0.002:
        return
    if clip is not None:
        cx0, cy0, cx1, cy1 = clip
        if not (cx0 <= x <= cx1 and cy0 <= y <= cy1):
            return
    jx = _hash_noise(seed * 19 + boil_slot * 71, 0) * 1.4
    jy = _hash_noise(seed * 19 + boil_slot * 71, 1) * 1.4
    r = radius * min(1.15, progress * 1.15) * SS
    if r <= 0.5:
        return
    sx, sy = (x + jx) * SS, (y + jy) * SS
    draw.ellipse((sx - r, sy - r, sx + r, sy + r), fill=color)


def sketchy_box(x0, y0, x1, y1, r=36, seed=1, boil_slot=0, jitter=3.5, wobble=2.6):
    r = min(r, (x1 - x0) * 0.35, (y1 - y0) * 0.35)
    pts = [
        (x0 + r, y0), ((x0 + x1) * 0.5, y0 - 2), (x1 - r, y0 + 1),
        (x1 - r * 0.25, y0 + r * 0.28), (x1 + 2, y0 + r), (x1 - 1, (y0 + y1) * 0.5),
        (x1 + 1, y1 - r), (x1 - r * 0.28, y1 - r * 0.25), (x1 - r, y1 + 2),
        ((x0 + x1) * 0.5, y1 - 1), (x0 + r, y1 + 1), (x0 + r * 0.25, y1 - r * 0.28),
        (x0 - 2, y1 - r), (x0 + 1, (y0 + y1) * 0.5), (x0 - 1, y0 + r),
        (x0 + r * 0.28, y0 + r * 0.25), (x0 + r + 4, y0 + 2),
    ]
    return sketch_curve(pts, seed=seed, boil_slot=boil_slot, jitter=jitter, wobble=wobble)


def sketchy_arrow(p0, p1, bend=0.0, head_size=24.0, seed=50, boil_slot=0):
    """自然手绘曲线箭头（适合 AI 概念流转、因果连线）"""
    mx = (p0[0] + p1[0]) * 0.5
    my = (p0[1] + p1[1]) * 0.5
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    dist = math.hypot(dx, dy) + 1e-6
    nx, ny = -dy / dist, dx / dist
    mid = (mx + nx * bend, my + ny * bend)
    shaft = sketch_curve([p0, mid, p1], seed=seed, boil_slot=boil_slot, jitter=2.2, wobble=1.8)
    ang = math.atan2(p1[1] - mid[1], p1[0] - mid[0])
    h1 = (p1[0] - head_size * math.cos(ang - 0.55), p1[1] - head_size * math.sin(ang - 0.55))
    h2 = (p1[0] - head_size * math.cos(ang + 0.55), p1[1] - head_size * math.sin(ang + 0.55))
    head = sketch_curve([h1, p1, h2], seed=seed + 1, boil_slot=boil_slot, jitter=1.6, wobble=1.0)
    return shaft, head


def sketchy_heart(cx, cy, size=26, tilt_deg=-8, seed=10, boil_slot=0):
    pts = [
        (cx, cy + size * 0.88), (cx - size * 0.78, cy + size * 0.20), (cx - size * 0.96, cy - size * 0.36),
        (cx - size * 0.42, cy - size * 0.82), (cx + size * 0.04, cy - size * 0.30), (cx + size * 0.50, cy - size * 0.76),
        (cx + size * 0.94, cy - size * 0.30), (cx + size * 0.70, cy + size * 0.26), (cx + size * 0.04, cy + size * 0.86),
    ]
    c = sketch_curve(pts, seed=seed, boil_slot=boil_slot, jitter=2.2, wobble=1.5, step=3.5)
    return transform_pts(c, rot_deg=tilt_deg, pivot=(cx, cy))


def sketchy_star(cx, cy, r_out=26, r_in=11, tilt_deg=8, seed=20, boil_slot=0):
    pts = []
    for i in range(11):
        ang = math.radians(-90 + i * 36)
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    c = sketch_curve(pts, seed=seed, boil_slot=boil_slot, jitter=2.0, wobble=1.2, step=3.5)
    return transform_pts(c, rot_deg=tilt_deg, pivot=(cx, cy))


def sketchy_sparkle(cx, cy, r=20, seed=30, boil_slot=0):
    s1 = sketch_curve([(cx - 1, cy - r), (cx + 2, cy), (cx - 1, cy + r)], seed=seed, boil_slot=boil_slot, jitter=1.8, wobble=1.2, step=3.5)
    s2 = sketch_curve([(cx - r * 0.85, cy + 1), (cx, cy - 2), (cx + r * 0.88, cy - 1)], seed=seed + 1, boil_slot=boil_slot, jitter=1.8, wobble=1.2, step=3.5)
    return s1, s2


# ---------- 菜菜动作素材库（方案②全身统一填白） ----------
def _dilate(mask, radius=2):
    out = mask.copy()
    for _ in range(radius):
        p = np.pad(out, 1, mode="constant", constant_values=False)
        out = (
            p[:-2, :-2] | p[:-2, 1:-1] | p[:-2, 2:] |
            p[1:-1, :-2] | p[1:-1, 1:-1] | p[1:-1, 2:] |
            p[2:, :-2] | p[2:, 1:-1] | p[2:, 2:]
        )
    return out


def _flood_outside(barrier_bool):
    h, w = barrier_bool.shape
    outside = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(w):
        if not barrier_bool[0, x]:
            outside[0, x] = True; q.append((0, x))
        if not barrier_bool[h - 1, x]:
            outside[h - 1, x] = True; q.append((h - 1, x))
    for y in range(h):
        if not barrier_bool[y, 0] and not outside[y, 0]:
            outside[y, 0] = True; q.append((y, 0))
        if not barrier_bool[y, w - 1] and not outside[y, w - 1]:
            outside[y, w - 1] = True; q.append((y, w - 1))
    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not outside[ny, nx] and not barrier_bool[ny, nx]:
                outside[ny, nx] = True
                q.append((ny, nx))
    return outside


def slice_pose_white_filled(cell_rgb, flip_h=False, close_radius=16):
    """方案②全身统一填白抠图：自动闭合头发微缺口与发梢底口，保留纯白填充"""
    cell = ImageOps.mirror(cell_rgb) if flip_h else cell_rgb
    arr = np.asarray(cell.convert("RGB"), dtype=np.uint8)
    h, w, _ = arr.shape
    lum = arr.mean(axis=2)
    ink = lum < 215
    outside_shrunk = _flood_outside(_dilate(ink, radius=close_radius))
    outside_tight = _dilate(outside_shrunk, radius=close_radius)
    fg = ~_flood_outside((~outside_tight) | ink)
    edge_ring = _dilate(fg, radius=1) & ~fg
    alpha = np.where(fg, 255.0, 0.0)
    alpha = np.where(edge_ring, np.clip((248.0 - lum) / 140.0 * 255.0, 0.0, 255.0), alpha)
    fys, fxs = np.where(alpha > 10)
    pad = 8
    y0, y1 = max(0, int(fys.min()) - pad), min(h, int(fys.max()) + pad)
    x0, x1 = max(0, int(fxs.min()) - pad), min(w, int(fxs.max()) + pad)
    rgba = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.uint8)
    rgba[:, :, :3] = arr[y0:y1, x0:x1]
    rgba[:, :, 3] = np.clip(alpha[y0:y1, x0:x1], 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def load_caicai_poses():
    """极速加载 `素材/caicai_poses/` 中所有已切好的方案②全身填白动作 PNG"""
    poses = {}
    if not os.path.isdir(POSE_LIB_DIR):
        return poses
    for fn in sorted(os.listdir(POSE_LIB_DIR)):
        if fn.lower().endswith(".png"):
            poses[os.path.splitext(fn)[0]] = Image.open(os.path.join(POSE_LIB_DIR, fn)).convert("RGBA")
    return poses


def paste_baseline_sprite(canvas_rgb, sprite_rgba, foot_cx, foot_y, target_h, sx=1.0, sy=1.0, rot_deg=0.0, boil_slot=0):
    if boil_slot != 0:
        arr = np.asarray(sprite_rgba)
        h, w, _ = arr.shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        phase = boil_slot * 2.1
        dx = 1.5 * np.sin(2 * np.pi * yy / 130.0 + phase)
        dy = 1.5 * np.cos(2 * np.pi * xx / 140.0 + phase * 1.3)
        sp = Image.fromarray(arr[np.clip(np.round(yy + dy).astype(np.int32), 0, h - 1), np.clip(np.round(xx + dx).astype(np.int32), 0, w - 1)], "RGBA")
    else:
        sp = sprite_rgba
    sw, sh = sp.size
    base_h = target_h * SS
    base_w = sw * (base_h / sh)
    sp = sp.resize((max(4, int(round(base_w * sx))), max(4, int(round(base_h * sy)))), Image.Resampling.LANCZOS)
    if abs(rot_deg) > 0.1:
        sp = sp.rotate(rot_deg, resample=Image.Resampling.BICUBIC, expand=True)
    pw, ph = sp.size
    canvas_rgb.paste(sp, (int(round(foot_cx * SS - pw / 2)), int(round(foot_y * SS - ph))), sp)


# ---------- 情景化真实 Foley 音效混音器 ----------
class SfxMixer:
    """极速情景音效混音器：优先调用 素材/sfx/ 真实录音（严禁白噪假沙沙声）"""
    def __init__(self, duration, sr=48000):
        self.sr = sr
        self.n = int(round(duration * sr))
        self.l = np.zeros(self.n, dtype=np.float64)
        self.r = np.zeros(self.n, dtype=np.float64)

    def add_mono(self, sig, start_sec, pan=0.0):
        idx = int(round(start_sec * self.sr))
        if idx >= self.n or len(sig) == 0:
            return
        end = min(self.n, idx + len(sig))
        seg = sig[: end - idx]
        self.l[idx:end] += seg * math.cos((pan + 1.0) * math.pi / 4.0)
        self.r[idx:end] += seg * math.sin((pan + 1.0) * math.pi / 4.0)

    def add_wav(self, filename, start_sec, amp=0.25, pan=0.0, offset_s=0.0, dur_s=None, speed=1.0):
        fp = filename if os.path.isabs(filename) else os.path.join(SFX_LIB_DIR, filename)
        if not os.path.exists(fp):
            return
        with wave.open(fp, "rb") as wf:
            fsr, n_fr = wf.getframerate(), wf.getnframes()
            ch = wf.getnchannels()
            arr = np.frombuffer(wf.readframes(n_fr), dtype=np.int16).astype(np.float64) / 32768.0
        if ch > 1:
            arr = arr.reshape(-1, ch).mean(axis=1)
        i0 = int(round(offset_s * fsr))
        i1 = len(arr) if dur_s is None else min(len(arr), int(round((offset_s + dur_s * speed) * fsr)))
        seg = arr[i0:i1]
        if len(seg) < 10:
            return
        target_n = int(round((len(seg) / fsr / speed) * self.sr))
        seg = np.interp(np.linspace(0, 1, target_n), np.linspace(0, 1, len(seg)), seg)
        # Soft 20ms fade-in/out
        fi = min(target_n // 3, int(0.02 * self.sr))
        fo = min(target_n // 2, int(0.04 * self.sr))
        seg[:fi] *= np.linspace(0.0, 1.0, fi)
        seg[-fo:] *= np.linspace(1.0, 0.0, fo)
        seg = (seg / (np.max(np.abs(seg)) + 1e-8)) * amp
        self.add_mono(seg, start_sec, pan=pan)

    def add_kalimba(self, freq, start_sec, dur=0.42, amp=0.18, pan=0.0):
        t = np.linspace(0, dur, int(dur * self.sr), endpoint=False)
        sig = (
            1.00 * np.sin(2 * np.pi * freq * t) * np.exp(-t * 7.2) +
            0.22 * np.sin(2 * np.pi * freq * 2.0 * t) * np.exp(-t * 15.0) +
            0.05 * np.sin(2 * np.pi * freq * 3.0 * t) * np.exp(-t * 26.0)
        ) * (1.0 - np.exp(-t / 0.0025))
        self.add_mono((sig / (np.max(np.abs(sig)) + 1e-8)) * amp, start_sec, pan=pan)

    def add_pop(self, f0, f1, start_sec, dur=0.07, amp=0.15, pan=0.0):
        t = np.linspace(0, dur, int(dur * self.sr), endpoint=False)
        freqs = f0 * ((f1 / f0) ** (t / dur))
        sig = np.sin(2 * np.pi * np.cumsum(freqs) / self.sr) * (1.0 - np.exp(-t / 0.003)) * np.exp(-t / (dur * 0.30))
        self.add_mono((sig / (np.max(np.abs(sig)) + 1e-8)) * amp, start_sec, pan=pan)

    def save_wav(self, wav_path, target_peak=0.30):
        stereo = np.stack([self.l, self.r], axis=1)
        peak = np.max(np.abs(stereo)) + 1e-8
        stereo = np.tanh(stereo / peak * 1.15) * (target_peak / math.tanh(1.15))
        fade_n = min(self.n, int(0.05 * self.sr))
        stereo[-fade_n:, :] *= np.linspace(1.0, 0.0, fade_n)[:, None]
        pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
        with wave.open(wav_path, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(self.sr)
            wf.writeframes(pcm.tobytes())


# ---------- 极速定格视频封装（支持一步混入 SFX 音轨） ----------
def render_stopmotion_mp4(out_path, duration, render_fn, draw_fps=10, out_fps=30, bg=BG_PINK, audio_wav=None):
    """
    10fps 手绘定格渲染 -> ffmpeg 一步封装为 30fps（可选混入立体声 SFX WAV）。
    render_fn(img, draw, t, frame_idx, boil_slot) 或兼容旧签名 render_fn(draw, t, frame_idx, boil_slot)
    """
    import inspect
    n_params = len(inspect.signature(render_fn).parameters)
    n_draw_frames = int(round(duration * draw_fps))

    cmd = [
        FFMPEG_BIN, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24",
        "-r", str(draw_fps), "-i", "-",
    ]
    if audio_wav and os.path.exists(audio_wav):
        cmd += ["-i", audio_wav]
    cmd += [
        "-vf", f"fps={out_fps}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "fast",
    ]
    if audio_wav and os.path.exists(audio_wav):
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += ["-movflags", "+faststart", out_path]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    for idx in range(n_draw_frames):
        t = idx / draw_fps
        boil_slot = (idx // 2) % 3
        img = Image.new("RGB", (SW, SH), bg)
        draw = ImageDraw.Draw(img)
        if n_params >= 5:
            render_fn(img, draw, t, idx, boil_slot)
        else:
            render_fn(draw, t, idx, boil_slot)
        proc.stdin.write(img.resize((W, H), Image.Resampling.LANCZOS).tobytes())
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="ignore")
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg failed ({ret}): {err}")
    return n_draw_frames
