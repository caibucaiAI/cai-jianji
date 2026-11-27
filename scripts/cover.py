"""菜菜封面：真人原帧做底（不美颜）+ 三种样式。
用法：python cover.py 原帧.png 输出.jpg --style A --title 红绿灯购物法 --tag 租房人必看 --sub 双十一不花冤枉钱 [--sub2 ...]
style：A 粉笔大字（默认） / B 白卡贴纸 / C 杂志宋体；样式说明见 OB 08-封面样式库。原帧可以是 9:16 或 3:4，自动裁成 3:4。"""
import sys, os, argparse
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

W, H = 1080, 1440
FD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "fonts")
PF, KWF, SONG, HEAVY = (os.path.join(FD, f) for f in ("pingfang.ttc", "fenbi.ttf", "Songti.ttc", "shs-heavy.ttf"))
INK = (71, 64, 74)
DROP = 0   # --face-down 设置
ZOOM = 1.0  # --zoom 设置
LIGHT = {"green": (134, 195, 154), "red": (238, 142, 142), "yellow": (242, 203, 107)}


def beauty(im):
    """轻美颜：只在皮肤区域磨一点皮、提亮一点、往粉调偏一点，五官不动。"""
    a = np.asarray(im).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cr = (r - y) * 0.713 + 128
    cb = (b - y) * 0.564 + 128
    skin = ((cr > 135) & (cr < 175) & (cb > 85) & (cb < 130) & (y > 80)).astype(np.float32)
    skin = np.asarray(Image.fromarray((skin * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(18))).astype(np.float32) / 255
    soft = np.asarray(im.filter(ImageFilter.GaussianBlur(5))).astype(np.float32)
    k = (skin * 0.45)[..., None]
    out = a * (1 - k) + soft * k                         # 磨皮
    out = out + (skin[..., None] * np.array([10, 6, 8]))  # 肤色提亮、微粉
    im2 = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    im2 = ImageEnhance.Brightness(im2).enhance(1.05)
    im2 = ImageEnhance.Contrast(im2).enhance(1.03)
    return im2


def base(path):
    im = Image.open(path).convert("RGB")
    if ZOOM > 1:   # 拉近：按宽度居中裁窄一点，脸更大
        w, h = im.size
        cw = int(w / ZOOM); ch_ = int(h / ZOOM)
        x0 = (w - cw) // 2; y0 = int((h - ch_) * 0.35)
        im = im.crop((x0, y0, x0 + cw, y0 + ch_))
    w, h = im.size
    ch = int(w * 4 / 3)
    if ch < h:   # 9:16 → 3:4，偏上裁，脸留在中下、头顶留给标题
        y0 = 0 if DROP else min(int(h * 0.05), h - ch)
        im = im.crop((0, y0, w, y0 + ch))
    im = im.resize((W, H), Image.LANCZOS)
    if DROP:   # 人脸往下挪：整张下移，顶部用原图最上一条拉伸补（顶部有暗色渐变压着，看不出来）
        top = im.crop((0, 0, W, 24)).resize((W, DROP), Image.BILINEAR).filter(ImageFilter.GaussianBlur(24))
        im2 = Image.new("RGB", (W, H)); im2.paste(top, (0, 0)); im2.paste(im.crop((0, 0, W, H - DROP)), (0, DROP))
        im = im2
    return im.convert("RGBA")   # 不加美颜（菜菜 2026-11-09：美颜很怪，保持原样）


def txt(text, font, size, fill, stroke=0, sf=None, idx=0, shadow=None, sp=0):
    f = ImageFont.truetype(font, size, index=idx)
    ws = [f.getlength(c) for c in text]
    tw = int(sum(ws) + sp * (len(text) - 1))
    asc, desc = f.getmetrics()
    pad = 30 + stroke
    im = Image.new("RGBA", (tw + pad * 2, asc + desc + pad * 2))
    def draw(d, dx, dy, col, sw, sfc):
        x = pad + dx
        for c, w in zip(text, ws):
            d.text((x, pad + dy), c, font=f, fill=col, stroke_width=sw, stroke_fill=sfc)
            x += w + sp
    if shadow:
        sh = Image.new("RGBA", im.size)
        draw(ImageDraw.Draw(sh), 0, shadow[1], shadow[0], stroke, shadow[0])
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(shadow[2])))
    draw(ImageDraw.Draw(im), 0, 0, fill, stroke, sf)
    return im


def put(cv, sp, cx, cy):
    cv.alpha_composite(sp, (int(cx - sp.width / 2), int(cy - sp.height / 2)))


def pill(text, bg, fg, size=40, padx=30, pady=14, font=PF, idx=11):
    f = ImageFont.truetype(font, size, index=idx)
    tw = f.getlength(text); asc, desc = f.getmetrics()
    w, h = int(tw + padx * 2), asc + desc + pady * 2
    S = 3
    big = Image.new("RGBA", (w * S, h * S))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle((0, 0, w * S - 1, h * S - 1), radius=h * S // 2, fill=bg)
    big = big.resize((w, h), Image.LANCZOS)
    ImageDraw.Draw(big).text((w / 2, h / 2), text, font=f, fill=fg, anchor="mm")
    return big


def dots(d=46, gap=22):
    w = 3 * d + 2 * gap
    S = 3
    im = Image.new("RGBA", (w * S, d * S))
    dr = ImageDraw.Draw(im)
    for i, c in enumerate(["green", "red", "yellow"]):
        x = i * (d + gap) * S
        dr.ellipse((x, 0, x + d * S, d * S), fill=LIGHT[c] + (255,), outline=(255, 255, 255, 255), width=4 * S)
    return im.resize((w, d), Image.LANCZOS)


def top_shade(cv, h=620, alpha=150):
    g = Image.new("L", (1, h))
    for y in range(h):
        g.putpixel((0, y), int(alpha * (1 - y / h) ** 1.4))
    sh = Image.new("RGBA", (W, h), (30, 18, 26, 255))
    sh.putalpha(g.resize((W, h)))
    cv.alpha_composite(sh, (0, 0))


def bottom_shade(cv, h=360, alpha=150):
    g = Image.new("L", (1, h))
    for y in range(h):
        g.putpixel((0, y), int(alpha * (y / h) ** 1.4))
    sh = Image.new("RGBA", (W, h), (30, 18, 26, 255))
    sh.putalpha(g.resize((W, h)))
    cv.alpha_composite(sh, (0, H - h))


def underline(cv, x0, x1, y, col=(246, 128, 168, 235), w=12):
    d = ImageDraw.Draw(cv, "RGBA")
    pts = [(x0 + (x1 - x0) * u, y + np.sin(u * 7 + 1) * 4 + 8 * (u - 0.5) ** 2) for u in np.linspace(0, 1, 40)]
    d.line(pts, fill=col, width=w, joint="curve")


# ---------- A 粉笔大字：和视频里的粉色重点字一个语言 ----------
def style_a(path, a):
    cv = base(path); top_shade(cv)
    tp = pill(a.tag, (247, 166, 192, 240), "white", 42)
    tt = txt(a.title, KWF, 156 if len(a.title) <= 6 else int(156 * 6 / len(a.title)), "#F9CCD8", stroke=6, sf=(140, 70, 95, 235), shadow=((90, 30, 55, 150), 8, 10))
    td = dots()
    if a.stagger:  # 错开：胶囊靠标题右端，圆点靠标题左端，斜着排开不堵在头顶
        L, R = W / 2 - tt.width / 2 + 40, W / 2 + tt.width / 2 - 40
        put(cv, tp, R - tp.width / 2, 118)
        put(cv, tt, W / 2, 280)
        put(cv, td, L + td.width / 2, 412)
    else:
        put(cv, tp, W / 2, 118)
        put(cv, tt, W / 2, 280)
        put(cv, td, W / 2, 412)
    if a.sub_pos == "bottom":  # 副标题放画面底部（下巴/手下方），上面只留标签+标题+圆点
        bottom_shade(cv)
        put(cv, txt(a.sub, PF, 68, "white", idx=11, shadow=((0, 0, 0, 190), 3, 7)), W / 2, 1335)
    else:
        put(cv, txt(a.sub, PF, 60, "white", idx=11, shadow=((0, 0, 0, 170), 3, 6)), W / 2, 500)
    return cv


# ---------- B 白底贴纸卡：标题放在一张斜贴的白卡上，最干净 ----------
def style_b(path, a):
    cv = base(path)
    S = 2
    cw, ch = 860, 330
    card = Image.new("RGBA", (cw * S, ch * S))
    ImageDraw.Draw(card).rounded_rectangle((0, 0, cw * S - 1, ch * S - 1), radius=36 * S, fill=(255, 250, 251, 245))
    card = card.resize((cw, ch), Image.LANCZOS)
    t1 = txt(a.sub2 or a.sub, PF, 62, INK, idx=11)
    t2 = txt(a.title, HEAVY, 118 if len(a.title) <= 6 else int(118 * 6 / len(a.title)), (232, 108, 150), stroke=0)
    card.alpha_composite(t1, (int(cw / 2 - t1.width / 2), 18))
    card.alpha_composite(t2, (int(cw / 2 - t2.width / 2), 108))
    d = dots(38, 16); card.alpha_composite(d, (cw - d.width - 44, 30))
    card = card.rotate(-3, resample=Image.BICUBIC, expand=True)
    sh = Image.new("RGBA", card.size, (120, 50, 80, 0)); sh.putalpha(card.getchannel("A").point(lambda v: int(v * 0.3)))
    cv.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16)), (int(W / 2 - card.width / 2), 92))
    cv.alpha_composite(card, (int(W / 2 - card.width / 2), 80))
    put(cv, pill(a.tag, (232, 108, 150, 255), "white", 40).rotate(4, expand=True, resample=Image.BICUBIC), 230, 70)
    put(cv, txt(a.corner or a.sub, KWF, 96, "#F9CCD8", stroke=4, sf=(140, 70, 95, 230), shadow=((90, 30, 55, 140), 6, 8)), 800, 1330)
    return cv


# ---------- C 杂志宋体：安静、高级，粉色只做点缀 ----------
def style_c(path, a):
    cv = base(path); top_shade(cv, 700, 165)
    put(cv, txt(a.tag, SONG, 36, (255, 255, 255, 230), idx=0, sp=4), W / 2, 92)
    t = txt(a.title, SONG, 140 if len(a.title) <= 6 else int(140 * 6 / len(a.title)), "white", idx=1 if False else 0, shadow=((0, 0, 0, 120), 4, 10), sp=6)
    put(cv, t, W / 2, 245)
    underline(cv, W / 2 - 330, W / 2 + 330, 352)
    put(cv, txt(a.sub2 or a.sub, PF, 38, (255, 255, 255, 235), idx=7, shadow=((0, 0, 0, 150), 2, 5)), W / 2, 420)
    put(cv, dots(34, 14), W / 2, 486)
    return cv


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("frame"); ap.add_argument("out")
    ap.add_argument("--style", default="A", choices=["A", "B", "C"])
    ap.add_argument("--title", required=True, help="主标题，6 字以内最好")
    ap.add_argument("--tag", default="", help="顶部小胶囊，比如 受众「租房人必看」")
    ap.add_argument("--sub", default="", help="副标题一句话")
    ap.add_argument("--sub2", default="", help="B 卡片上方小字 / C 第二行说明，不填用 sub")
    ap.add_argument("--corner", default="", help="B 右下角粉笔字，不填用 sub")
    ap.add_argument("--no-dots", action="store_true", help="不要红绿黄三个圆点（内容不是三分类时）")
    ap.add_argument("--zoom", type=float, default=1.0, help="人脸拉近倍数，原片人小时用 1.2~1.4")
    ap.add_argument("--face-down", type=int, default=0, help="人脸往下挪多少像素（1440 高里），字压到脸时用，常用 20~60，眼睛落在画面一半高度")
    ap.add_argument("--sub-pos", default="top", choices=["top", "bottom"], help="A 副标题位置：top 圆点下方 / bottom 画面底部")
    ap.add_argument("--stagger", action="store_true", help="A 错开排版：胶囊放右上、圆点放左下，避开头顶")
    a = ap.parse_args()
    DROP = a.face_down
    ZOOM = a.zoom
    if a.no_dots:
        dots = lambda *x, **k: Image.new("RGBA", (1, 1))
    {"A": style_a, "B": style_b, "C": style_c}[a.style](a.frame, a).convert("RGB").save(a.out, quality=93)
    print("ok", a.out)
