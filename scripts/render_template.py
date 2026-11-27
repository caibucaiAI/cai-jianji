"""点点AI 口播 v1：仙贝式白字幕 + 粉色重点字 + 红绿灯章节卡 + 剪映常用音效。
用法：python render.py [preview秒数...]  不带参数出整片 out.mp4。"""
import json, subprocess, sys
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import edl

W, H = 1080, 1440   # 3:4 竖屏；口播画面从 9:16 上下各裁 180
FPS = 30000 / 1001
PF = "fonts/pingfang.ttc"
KWF = "fonts/fenbi.ttf"
INK = (71, 64, 74)
PINK = "#F7A6C0"
LIGHT = {"red": "#EE8E8E", "yellow": "#F2CB6B", "green": "#86C39A"}

SPEED = 1.1  # 整体加速；base.mov 已按这个倍速导出，所有时间点同步除以它
_m = edl.build()
m = lambda t: _m(t) / SPEED
cut = json.load(open("cut.json"))
cut["subs"] = [(a / SPEED, b / SPEED, txt) for a, b, txt in cut["subs"]]
DUR = cut["dur"] / SPEED


# ---------- 画字工具 ----------
EMOJI_FONT = "/System/Library/Fonts/Apple Color Emoji.ttc"
EMOJIS = "💰"


def emoji_sprite(ch, size, h, pad=24):
    f = ImageFont.truetype(EMOJI_FONT, 160)
    big = Image.new("RGBA", (220, 220))
    ImageDraw.Draw(big).text((20, 20), ch, font=f, embedded_color=True)
    big = big.crop(big.getbbox())
    e = int(size * 1.05)
    em = big.resize((int(big.width * e / big.height), e), Image.LANCZOS)
    im = Image.new("RGBA", (em.width + pad * 2, h))
    sh = Image.new("RGBA", im.size)
    a = Image.new("RGBA", em.size, (0, 0, 0, 0)); a.putalpha(em.getchannel("A").point(lambda v: v * 0.45))
    y = (h - e) // 2 + 2
    sh.alpha_composite(a, (pad, y + 3)); im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4)))
    im.alpha_composite(em, (pad, y))
    return im


def text_sprite(text, font, size, fill, shadow=(0, 0, 0, 150), blur=4, dy=2, stroke=0, stroke_fill=None, index=0, spacing=0):
    """字里带 💰 这类 emoji 时：文字分段渲，emoji 用系统彩色字体，拼成一行。"""
    if spacing or not any(c in text for c in EMOJIS):
        return _text_sprite(text, font, size, fill, shadow, blur, dy, stroke, stroke_fill, index, spacing)
    parts, cur = [], ""
    for c in text:
        if c in EMOJIS:
            if cur.strip(): parts.append(cur)
            cur = ""; parts.append(c)
        else:
            cur += c
    if cur.strip(): parts.append(cur)
    f = ImageFont.truetype(font, size, index=index)
    asc, desc = f.getmetrics(); h = asc + desc + 48
    sps = [emoji_sprite(p, size, h) if p in EMOJIS else _text_sprite(p, font, size, fill, shadow, blur, dy, stroke, stroke_fill, index, 0) for p in parts]
    pad = 24
    w = sum(x.width for x in sps) - pad * 2 * (len(sps) - 1) + 4 * (len(sps) - 1)
    out = Image.new("RGBA", (w, max(x.height for x in sps)))
    x = 0
    for sp in sps:
        out.alpha_composite(sp, (x, (out.height - sp.height) // 2))
        x += sp.width - pad * 2 + 4
    return out


def _text_sprite(text, font, size, fill, shadow=(0, 0, 0, 150), blur=4, dy=2, stroke=0, stroke_fill=None, index=0, spacing=0):
    f = ImageFont.truetype(font, size, index=index)
    if spacing:
        widths = [f.getlength(c) for c in text]
        tw = int(sum(widths) + spacing * (len(text) - 1))
    else:
        tw = int(f.getlength(text))
    asc, desc = f.getmetrics()
    pad = 24
    w, h = tw + pad * 2, asc + desc + pad * 2
    def draw(d, xy, col, sw=0, sf=None):
        x, y = xy
        if spacing:
            for c, cw in zip(text, widths):
                d.text((x, y), c, font=f, fill=col, stroke_width=sw, stroke_fill=sf)
                x += cw + spacing
        else:
            d.text((x, y), text, font=f, fill=col, stroke_width=sw, stroke_fill=sf)
    im = Image.new("RGBA", (w, h))
    if shadow:
        sh = Image.new("RGBA", (w, h))
        draw(ImageDraw.Draw(sh), (pad, pad + dy), shadow, stroke, shadow)
        im = sh.filter(ImageFilter.GaussianBlur(blur))
    draw(ImageDraw.Draw(im), (pad, pad), fill, stroke, stroke_fill)
    return im


def stack(sprites, gap=0, align="center"):
    w = max(s.width for s in sprites)
    h = sum(s.height for s in sprites) + gap * (len(sprites) - 1)
    im = Image.new("RGBA", (w, h))
    y = 0
    for s in sprites:
        x = (w - s.width) // 2 if align == "center" else 0
        im.alpha_composite(s, (x, y))
        y += s.height + gap
    return im


def hrow(sprites, gap=0):
    w = sum(s.width for s in sprites) + gap * (len(sprites) - 1)
    h = max(s.height for s in sprites)
    im = Image.new("RGBA", (w, h))
    x = 0
    for s in sprites:
        im.alpha_composite(s, (x, (h - s.height) // 2))
        x += s.width + gap
    return im


def dot(color, d, ring=0):
    s = 4
    im = Image.new("RGBA", (d * s + 40, d * s + 40))
    dr = ImageDraw.Draw(im)
    if ring:
        dr.ellipse((20, 20, 20 + d * s, 20 + d * s), fill="white")
        dr.ellipse((20 + ring * s, 20 + ring * s, 20 + (d - ring) * s, 20 + (d - ring) * s), fill=color)
    else:
        dr.ellipse((20, 20, 20 + d * s, 20 + d * s), fill=color)
    im = im.resize((im.width // s, im.height // s), Image.LANCZOS)
    sh = Image.new("RGBA", im.size)
    sh.putalpha(im.getchannel("A").point(lambda a: a * 0.35))
    sh = sh.filter(ImageFilter.GaussianBlur(3))
    out = Image.new("RGBA", im.size)
    out.alpha_composite(sh, (0, 2))
    out.alpha_composite(im)
    return out


def pill(sprite_row, bg=(255, 255, 255, 228), padx=26, pady=12):
    w, h = sprite_row.width + padx * 2, sprite_row.height + pady * 2
    s = 3
    big = Image.new("RGBA", (w * s, h * s))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=h * s // 2, fill=bg)
    im = big.resize((w, h), Image.LANCZOS)
    sh = Image.new("RGBA", (w + 30, h + 30))
    sh.putalpha(Image.new("L", (w + 30, h + 30), 0))
    m_ = Image.new("L", (w + 30, h + 30), 0)
    m_.paste(im.getchannel("A").point(lambda a: a * 0.18), (15, 18))
    sh.putalpha(m_.filter(ImageFilter.GaussianBlur(8)))
    out = Image.new("RGBA", sh.size)
    out.alpha_composite(sh)
    out.alpha_composite(im, (15, 15))
    out.alpha_composite(sprite_row, (15 + padx, 15 + pady))
    return out


# ---------- 元素 ----------
def subtitle(text, dark=False):
    text = text.replace("，", " ").replace("、", " ").rstrip("。")
    size = 52
    while True:
        f = ImageFont.truetype(PF, size, index=7)
        if f.getlength(text) <= 940 or size <= 40:
            break
        size -= 2
    if dark:   # 样机段是浅粉底，换深色字 + 白色柔光
        im = text_sprite(text, PF, size, INK, shadow=(255, 255, 255, 235), blur=6, dy=0, index=7)
        glow = text_sprite(text, PF, size, (255, 255, 255, 0), shadow=(255, 255, 255, 200), blur=12, dy=0, index=7)
        out = Image.new("RGBA", im.size)
        out.alpha_composite(glow)
        out.alpha_composite(im)
        return out
    im = text_sprite(text, PF, size, "white", shadow=(0, 0, 0, 200), blur=5, dy=2, index=7)
    # 再叠一层很淡的硬描边，浅色衣服上也能看清
    edge = text_sprite(text, PF, size, (0, 0, 0, 70), shadow=None, stroke=2, stroke_fill=(0, 0, 0, 70), index=7)
    out = Image.new("RGBA", im.size)
    out.alpha_composite(edge)
    out.alpha_composite(im)
    return out


def keyword(text, size=80):
    return text_sprite(text, KWF, int(size * 1.1), "#F9CCD8", shadow=(120, 40, 70, 120), blur=6, dy=6, stroke=3, stroke_fill=(140, 70, 95, 210))


def chapter_card(n, color, name, desc):
    top = text_sprite(f"红绿灯购物法 · 0{n}", PF, 32, (255, 255, 255, 235), shadow=(0, 0, 0, 150), blur=4, index=7, spacing=4)
    big = text_sprite(name, PF, 118, "white", shadow=(0, 0, 0, 150), blur=8, dy=3, index=11)
    row = hrow([dot(color, 64, ring=7), big], gap=6)
    sub = text_sprite(desc, PF, 46, "white", shadow=(0, 0, 0, 170), blur=5, index=7)
    return stack([top, row, sub], gap=-22)


def tag(color, name, desc):
    S = 3
    f1 = ImageFont.truetype(PF, 31 * S, index=11)
    f2 = ImageFont.truetype(PF, 28 * S, index=7)
    w1, w2 = f1.getlength(name), f2.getlength(desc)
    h, pad, d, g = 60 * S, 24 * S, 16 * S, 12 * S
    w = int(pad + d + g + w1 + g + 2 * S + g + w2 + pad)
    big = Image.new("RGBA", (w + 40 * S, h + 40 * S))
    dr = ImageDraw.Draw(big)
    ox, oy = 20 * S, 16 * S
    dr.rounded_rectangle((ox, oy, ox + w, oy + h), radius=h // 2, fill=(255, 255, 255, 232))
    x = ox + pad
    dr.ellipse((x, oy + (h - d) // 2, x + d, oy + (h + d) // 2), fill=color)
    x += d + g
    asc1 = f1.getmetrics()[0]
    dr.text((x, oy + h // 2), name, font=f1, fill=INK, anchor="lm")
    x += w1 + g
    dr.line((x, oy + h * 0.32, x, oy + h * 0.68), fill=(71, 64, 74, 70), width=2 * S)
    x += 2 * S + g
    dr.text((x, oy + h // 2), desc, font=f2, fill=(71, 64, 74, 175), anchor="lm")
    im = big.resize((big.width // S, big.height // S), Image.LANCZOS)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    a = im.getchannel("A").point(lambda v: int(v * 0.16))
    sh.putalpha(a)
    sh = sh.filter(ImageFilter.GaussianBlur(7))
    out = Image.new("RGBA", im.size)
    out.alpha_composite(sh, (0, 3))
    out.alpha_composite(im)
    return out


def opening_title():
    l1 = text_sprite("租房人双十一", PF, 92, "white", shadow=(0, 0, 0, 150), blur=8, dy=3, index=11)
    a = text_sprite("怎么买不花", PF, 92, "white", shadow=(0, 0, 0, 150), blur=8, dy=3, index=11)
    b = text_sprite("冤枉钱？", PF, 92, PINK, shadow=(150, 50, 90, 140), blur=8, dy=3, index=11)
    return stack([l1, hrow([a, b], gap=-48)], gap=-40)


def method_title():
    dots = hrow([dot(LIGHT["red"], 46, 5), dot(LIGHT["yellow"], 46, 5), dot(LIGHT["green"], 46, 5)], gap=-4)
    t = text_sprite("红绿灯购物法", PF, 76, "white", shadow=(0, 0, 0, 150), blur=8, dy=3, index=11, spacing=6)
    return dots, t


# ---------- 时间线 ----------
# 每个 item: (t0, t1, sprite, x, y, anim)；x,y 是中心点
items = []
sfx = []  # (t, name, gain)


def add(t0, t1, sp, x, y, anim="pop", cx=True):
    items.append(dict(t0=t0, t1=t1, sp=sp, x=x, y=y, anim=anim))


# 字幕
for a, b, txt in cut["subs"]:
    add(a, b, subtitle(txt), W // 2, 1310, anim="cut")
# 让相邻字幕首尾相接，避免闪空
subs_items = [it for it in items if it["anim"] == "cut"]
for p, q in zip(subs_items, subs_items[1:]):
    if q["t0"] - p["t1"] < 0.35:
        p["t1"] = q["t0"]

# 开场标题
add(0.0, m(51.58) + 0.1, opening_title(), W // 2, 190, anim="soft")
sfx.append((0.05, "dong", 0.55))
dots, mt = method_title()
t_m = m(54.66)
add(t_m, m(61.3), mt, W // 2, 220, anim="pop")
add(t_m - 0.25, m(61.3), dots, W // 2, 120, anim="pop")
sfx += [(t_m - 0.25, "ding", 0.45)]

# 四座城市
for i, (t, city) in enumerate([(49.38, "香港"), (49.70, "英国"), (50.02, "北京"), (50.36, "杭州")]):
    x = 210 if i % 2 == 0 else W - 210
    y = 760 if i < 2 else 880
    add(m(t), m(51.58) + 0.25, keyword(city, 74), x, y)
    sfx.append((m(t), "bo", 0.35))

# ---------- 录屏 B-roll：叠在人脸位置，讲到哪就出现哪 ----------
REC = "/Users/caitlyn/Downloads/dji_export_20261109_165305_0.f_compose_0.MOV"
REC2 = "/Users/caitlyn/Downloads/点点AI口播剪辑/工程/rec2_blur.mp4"  # v14：别人笔记封面已打码，原件 ScreenRecording_11-09-2026 18-54-52_1.MP4   # 手机直录：租房合集那段
CW, CH_, CX, CY = 620, 880, 230, 200   # 卡片尺寸和左上角（菜菜画的框）
KW_Y = 1170                              # 录屏期间重点字放卡片下方
# (口播起, 口播止, 录屏起, 录屏止, 放大焦点, 选项)
# 默认：正常显示、跟住手机屏幕防抖，不推不拉。录屏起止相同 = 定格。
# 放大只给真正要强调的句子；其余要点用 line=粉色手绘下划线(源画面坐标)。img=直接放图片。
BROLL_SRC = [
    (78.50, 81.28, 76.0, 79.0, None, {}),               # 红绿灯分类表：原视频动态（开头三句在样机里）
    (82.96, 86.02, 40.0, 40.0, None, dict(box=(600, 800, 1350), circle=(439, 979, 278, 60, 5.5))),  # 已过滤疑似广告：粉色圈
    (91.14, 92.24, 0, 0, None, dict(img="imgs/notes_shot.png", nopush=True, line=[(552, 1098, 763, 1098), (178, 1163, 452, 1163)])),   # 真实经验笔记：菜菜给的截图，裁到有用部分
    (124.90, 128.40, 214.0, 215.8, None, {}),           # 床垫提问
    (133.28, 143.26, 220.5, 226.8, None, {}),           # 首推：海绵 + 3D 空气纤维
    (181.44, 184.60, 230.45, 230.45, None, dict(line=(70, 1143, 1075, 1369))),   # 缺点：空气纤维表面粗糙
    (214.66, 218.30, 250.6, 250.6, None, dict(line=(639, 1194, 756, 1206))),   # 我和点点的对话：关掉顶灯
    (235.16, 238.74, 253.2, 253.2, None, dict(line=(318, 853, 690, 893), box=(640, 900, 1250))),       # 5000-6500K
    (240.84, 243.62, 254.0, 257.0, None, {}),           # 按价位的表：正常滑
    (245.82, 248.88, 260.5, 260.5, None, dict(line=(330, 770, 712, 802), box=(660, 960, 1250))),       # 最推荐智云 M20
    (268.80, 271.14, 0, 0, None, dict(img="imgs/rod.jpg")),     # 免打孔伸缩杆
    (273.88, 275.90, 0, 0, None, dict(img="imgs/hook.jpg")),    # 真空吸盘挂钩
    (337.42, 339.34, 316.2, 318.2, None, {}),           # 发官网价问是不是好价
    (339.34, 342.86, 319.5, 319.5, None, dict(line=(212, 1086, 812, 1188), box=(590, 880, 1350))),     # 4299 是原价
    (348.94, 351.12, 323.0, 326.0, None, {}),           # 历史价格一览
]
BROLL = []
for n0, n1, r0, r1, focus, opt in BROLL_SRC:
    t0, t1 = m(n0) - 0.08, m(n1) + 0.12
    if BROLL and t0 - BROLL[-1]["t1"] < 1.0:   # 间隔太短就接上，避免人脸闪一下
        BROLL[-1]["t1"] = t0
        BROLL[-1]["chain"] = True
    BROLL.append(dict(t0=t0, t1=t1, r0=r0, r1=r1, focus=focus, **opt))
for b in BROLL:
    D = b["t1"] - b["t0"]
    b["freeze"] = ("img" in b) or b["r1"] - b["r0"] < 0.05
    b["sp"] = 1.0 if b["freeze"] else min(1.6, max(0.6, (b["r1"] - b["r0"]) / D))
    if "line" in b or "circle" in b:
        sfx.append((b["t0"] + 0.3, "shua", 0.22))

# 手机样机段：粉色柔光底 + 手机直录（只用不抖的部分）
# (口播起, 录屏起, 录屏止, 选项)，每段放到下一段开头
REC3 = "/Users/caitlyn/Downloads/ScreenRecording_11-09-2026 20-16-30_1.MP4"   # 开头：打开点点、选截图、发出去
MOCK_OPEN = [
    (64.54, 9.9, 10.9, {}),       # 打开了点点AI：首页
    (72.86, 23.0, 25.0, {}),      # 把购物车截图：截图已贴进输入框（相册那几秒有私人照片，不用）
    (74.10, 26.2, 28.0, {}),      # 一股脑丢给它：附好截图，发出去
]
MOCK_OPEN_END = m(75.18) + 0.12
MOCK_SRC = [
    (285.64, 10.7, 10.7, {}),   # 丢给点点 + 问它哪些值得买（录屏前 10 秒顶上在播笔记视频里的本人，不用）
    (289.92, 10.7, 12.4, {}),     # 一个一个筛：答案出来
    (296.98, 14.0, 14.0, dict(line=(90, 1586, 1095, 1586), zoom=1.32)),   # 最想买水槽滤网（唯一重点拉近）
    (302.18, 30.2, 33.8, {}),     # 几块钱一包：搜水槽滤网
]
MOCK_END = m(308.42) + 0.15
MOCK = []
for src_file, segs, end in [(REC3, MOCK_OPEN, MOCK_OPEN_END), (REC2, MOCK_SRC, MOCK_END)]:
    blk = []
    for i, (n0, r0, r1, opt) in enumerate(segs):
        t0 = m(n0) - 0.08
        t1 = (m(segs[i + 1][0]) - 0.08) if i + 1 < len(segs) else end
        D = t1 - t0
        fr = r1 - r0 < 0.05
        blk.append(dict(t0=t0, t1=t1, r0=r0, r1=r1, freeze=fr, sp=1.0 if fr else (r1 - r0) / D, src=src_file, **opt))
        if "line" in opt:
            sfx.append((t0 + 0.3, "shua", 0.22))
    for b in blk:
        b["bt0"], b["bt1"] = blk[0]["t0"], blk[-1]["t1"]
    sfx.append((blk[0]["t0"] - 0.05, "shua", 0.35))
    MOCK += blk
MOCK_T0, MOCK_T1 = MOCK[-1]["bt0"], MOCK[-1]["bt1"]   # 红灯段样机（章节小标签要让开）


def in_mock(t):
    return any(s["t0"] <= t < s["t1"] for s in MOCK)


def in_broll(t):
    return in_mock(t) or any(b["t0"] - 0.05 <= t <= b["t1"] for b in BROLL)


# 粉色重点字：(源时间, 文字, 左右, 收起的源时间, 音效)
KW = [
    (62.74, "租房笔记", "R", 63.9, "bo"),
    (65.72, "点点AI", "L", 66.5, "bo"),
    (84.46, "过滤软广", "R", 86.3, "bo"),
    (120.16, "床垫偏硬", "L", 123.6, "bo"),
    (125.94, "💰", "R", 128.6, "ding"),
    (131.80, "DIY组合", "L", 132.9, "bo"),
    (159.02, "腰突博主实测", "R", 164.4, "bo"),
    (217.36, "关掉顶灯", "L", 218.4, "bo"),
    (236.50, "5000-6500K", "R", 238.8, "ding"),
    (247.28, "巴掌大", "L", 249.0, "bo"),
    (298.72, "水槽滤网", "R", 299.8, "bo"),
    (302.18, "几块钱一包", "L", 303.3, "ding"),
    (335.44, "Pocket 4 Pro", "R", 336.3, "bo"),
    (340.02, "别着急", "L", 341.3, "bo"),
    (349.74, "先蹲住", "R", 351.2, "bo"),
    (367.46, "省钱💰", "L", 368.6, "cash"),
    (409.60, "提示词在评论区", "R", 411.2, "bo"),
]
for t, txt, side, tend, s in KW:
    sp = keyword(txt)
    x = 46 + sp.width // 2 - 24 if side == "L" else W - 46 - sp.width // 2 + 24
    t0 = m(t)
    if in_broll(t0):   # 录屏盖住人脸时，重点字挪到卡片下方居中
        add(t0, max(t0 + 1.1, m(tend) + 0.2), sp, W // 2, KW_Y)
    else:
        add(t0, max(t0 + 1.1, m(tend) + 0.2), sp, x, 900)
    sfx.append((t0, s, 0.4 if s == "bo" else 0.38))

# 床垫两层：海绵在下，空气纤维叠上去
sp1, sp2 = keyword("高密度海绵", 74), keyword("3D空气纤维", 74)
t1, t2, tend = m(134.62), m(142.48), m(143.3) + 0.3
if in_broll(t1):
    add(t1, tend, sp1, W // 2 - 190, KW_Y)
    add(t2, tend, sp2, W // 2 + 190, KW_Y)
else:
    add(t1, tend, sp1, W - 46 - sp1.width // 2 + 24, 945)
    add(t2, tend, sp2, W - 46 - sp2.width // 2 + 24, 835)
sfx += [(t1, "bo", 0.4), (t2, "bo", 0.4)]

# 章节卡 + 常驻小标签
CH = [
    (1, "green", "绿灯", "天天用 · 搬家能带走", 113.92, 265.0),
    (2, "red", "红灯", "住完就扔 · 便宜够用", 265.12, 316.2),
    (3, "yellow", "黄灯", "想要但不急 · 等好价", 316.32, 392.0),
]
for n, c, name, desc, s0, s1 in CH:
    t0, t1 = m(s0), m(s1)
    add(t0, t0 + 2.6, chapter_card(n, LIGHT[c], name, desc), W // 2, 210, anim="pop")
    sp = tag(LIGHT[c], name, desc.split(" · ")[0])
    add(t0 + 2.45, t1, sp, 60 + sp.width // 2, 70, anim="soft")
    sfx.append((t0 - 0.12, "shua", 0.5))

# 结尾三盏灯回顾
t_end = m(400.96)
dots2, mt2 = method_title()
add(t_end, m(402.92) + 0.6, dots2, W // 2, 140, anim="pop")
add(t_end, m(402.92) + 0.6, mt2, W // 2, 245, anim="pop")
sfx.append((t_end, "ding", 0.4))


for (a, b, txt), it in zip(cut["subs"], subs_items):
    pass   # 样机段也用白字幕（粉色渐变底）
for it in items:
    if it["anim"] == "soft" and it["y"] == 70:
        it["hide"] = (MOCK_T0, MOCK_T1)


# ---------- 动画 ----------
def ease_back(p):
    c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2


cache = {}


def state(it, t):
    if not (it["t0"] <= t < it["t1"]):
        return None
    if "hide" in it:
        h0, h1 = it["hide"]
        if h0 - 0.05 <= t < h1 + 0.05:
            return None
    a = it["anim"]
    if a == "cut":
        return (1.0, 1.0)
    pin, pout = 0.24 if a == "pop" else 0.3, 0.16
    k = (t - it["t0"]) / pin
    o = (it["t1"] - t) / pout
    alpha = min(1.0, k, o)
    if a == "pop" and k < 1:
        sc = 0.72 + 0.28 * ease_back(max(0.0, k))
    else:
        sc = 1.0
    return (round(sc, 2), round(max(0.0, alpha), 2))


def sprite_at(i, sc, al):
    key = (i, sc, al)
    if key not in cache:
        sp = items[i]["sp"]
        if sc != 1.0:
            sp = sp.resize((max(1, int(sp.width * sc)), max(1, int(sp.height * sc))), Image.BICUBIC)
        if al < 1.0:
            sp = sp.copy()
            sp.putalpha(sp.getchannel("A").point(lambda v: int(v * al)))
        cache[key] = sp
        if len(cache) > 4000:
            cache.clear()
    return cache[key]


def frame(t, last=None):
    sig = tuple((i, st) for i, it in enumerate(items) if (st := state(it, t)))
    if sig == last:
        return None, sig
    canvas = Image.new("RGBA", (W, H))
    for i, st in sig:
        it = items[i]
        sp = sprite_at(i, *st)
        canvas.alpha_composite(sp, (int(it["x"] - sp.width / 2), int(it["y"] - sp.height / 2)))
    return canvas, sig



# ---------- 录屏卡片合成 ----------
_S = 3
_mask_big = Image.new("L", (CW * _S, CH_ * _S), 0)
ImageDraw.Draw(_mask_big).rounded_rectangle((0, 0, CW * _S - 1, CH_ * _S - 1), radius=40 * _S, fill=255)
CARD_MASK = _mask_big.resize((CW, CH_), Image.LANCZOS)
_sh = Image.new("RGBA", (CW + 120, CH_ + 120), (0, 0, 0, 0))
_shm = Image.new("L", _sh.size, 0)
_shm.paste(CARD_MASK.point(lambda v: v * 0.30), (60, 72))
_sh.putalpha(_shm.filter(ImageFilter.GaussianBlur(22)))
CARD_SHADOW = _sh

RW, RH = 1080, 1920
EQ = "eq=contrast=1.12:brightness=-0.035:saturation=1.08"
LINE_RGBA = (246, 128, 168, 225)


def detect(a):
    """a: 480x270x3 小图。找手机屏幕（亮的浅粉白区域），返回原尺寸 (x0, y0, x1, y1) 或 None。"""
    msk = (a.min(2) > 200) & (a[..., 0] >= a[..., 1])
    cols, rows = np.where(msk.mean(0) > 0.35)[0], np.where(msk.mean(1) > 0.35)[0]
    if len(cols) < 20 or len(rows) < 40 or (rows[-1] - rows[0]) < 240:   # 近景时屏幕铺满
        return None
    return (cols[0] * 4, rows[0] * 4, (cols[-1] + 1) * 4, (rows[-1] + 1) * 4)


def grab(r, size="270:480", eq=False):
    vf = f"scale={size}" + (f",{EQ}" if eq else "")
    return subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{r:.3f}", "-i", REC, "-frames:v", "1", "-vf", vf,
                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout


def fit_box(cx, cy, h):
    """以 (cx, cy) 为中心、高 h、比例同卡片的裁切框，限制在画面内。"""
    w = h * CW / CH_
    if w > RW:
        w, h = RW, RW * CH_ / CW
    if h > RH:
        h, w = RH, RH * CW / CH_
    x0 = min(max(cx - w / 2, 0), RW - w)
    y0 = min(max(cy - h / 2, 0), RH - h)
    return (x0, y0, x0 + w, y0 + h)


def boxes_for(scr, b):
    x0, y0, x1, y1 = scr
    sh = y1 - y0
    b0 = fit_box((x0 + x1) / 2, (y0 + y1) / 2, max(sh * 0.92, (x1 - x0) * CH_ / CW * 0.92))
    if b["focus"]:
        fy, fh = b["focus"]
        return b0, fit_box((x0 + x1) / 2, y0 + sh * fy, sh * fh)
    return b0, b0


def smooth_track(raw, fallback):
    """逐帧屏幕框 → 中位数去跳点 + 滑动平均，尺寸取整段中位数（只跟位置，不跟缩放）。"""
    arr = np.array([r if r else (np.nan,) * 4 for r in raw], float)
    if np.isnan(arr).all():
        return [fallback] * len(raw)
    for j in range(4):   # 缺的帧用前后补
        col = arr[:, j]
        idx = np.where(~np.isnan(col))[0]
        arr[:, j] = np.interp(np.arange(len(col)), idx, col[idx])
    cx, cy = (arr[:, 0] + arr[:, 2]) / 2, (arr[:, 1] + arr[:, 3]) / 2
    w, h = np.median(arr[:, 2] - arr[:, 0]), np.median(arr[:, 3] - arr[:, 1])
    def filt(v):
        pad = np.pad(v, 3, mode="edge")
        med = np.array([np.median(pad[i:i + 7]) for i in range(len(v))])
        pad = np.pad(med, 4, mode="edge")
        return np.convolve(pad, np.ones(9) / 9, mode="valid")
    cx, cy = filt(cx), filt(cy)
    return [(x - w / 2, y - h / 2, x + w / 2, y + h / 2) for x, y in zip(cx, cy)]


def draw_line(img, line, p, scale=1.0):
    """在源画面上画手绘感粉色下划线，p=0~1 为画到哪；line 可以是多条，依次画。"""
    if isinstance(line, list):
        n = len(line)
        for j, ln in enumerate(line):
            img = draw_line(img, ln, p * n - j, scale)
        return img
    if p <= 0:
        return img
    x0, y0, x1, y1 = line
    img = img.copy()
    d = ImageDraw.Draw(img, "RGBA")
    n = 40
    pts = []
    for i in range(int(n * min(1.0, p)) + 1):
        u = i / n
        wob = np.sin(u * 7.5 + 1.3) * 3.2 * scale + np.sin(u * 19) * 1.2 * scale
        pts.append((x0 + (x1 - x0) * u, y0 + (y1 - y0) * u + wob + 6 * scale * (u - 0.5) ** 2 * 2))
    if len(pts) >= 2:
        wd = int(11 * scale)
        d.line(pts, fill=LINE_RGBA, width=wd, joint="curve")
        for q in (pts[0], pts[-1]):
            d.ellipse((q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2), fill=LINE_RGBA)
    return img


def draw_circle(img, c, p, scale=1.0):
    """手绘感粉色椭圆圈，起笔收笔错开一点，p=0~1。"""
    if p <= 0:
        return img
    cx, cy, rx, ry = c[:4]
    ang = np.radians(c[4] if len(c) > 4 else 0)
    img = img.copy()
    d = ImageDraw.Draw(img, "RGBA")
    span = 2 * np.pi * 1.08
    n = 90
    pts = []
    for i in range(int(n * min(1.0, p)) + 1):
        a = -2.6 + span * i / n
        k = 1 + 0.06 * i / n
        ex, ey = rx * k * np.cos(a), ry * k * np.sin(a) - 6 * scale * i / n
        pts.append((cx + ex * np.cos(ang) - ey * np.sin(ang), cy + ex * np.sin(ang) + ey * np.cos(ang)))
    if len(pts) >= 2:
        wd = int(11 * scale)
        d.line(pts, fill=LINE_RGBA, width=wd, joint="curve")
        for q in (pts[0], pts[-1]):
            d.ellipse((q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2), fill=LINE_RGBA)
    return img


class BrollReader:
    """卡片画面：定格 / 图片 / 跟住屏幕的录屏。skip 帧数用于从段中间开始预览。"""
    def __init__(self, b, skip=0):
        self.b, self.last, self.i = b, None, 0
        D = b["t1"] - b["t0"]
        self.n = int(D * FPS) + 3
        if "img" in b:
            im = Image.open(b["img"]).convert("RGB")
            s = RW / im.width if im.width / im.height < RW / RH else RH / im.height
            im = im.resize((int(im.width * s + 0.5), int(im.height * s + 0.5)), Image.LANCZOS)
            self.still = im.crop(((im.width - RW) // 2, (im.height - RH) // 2, (im.width - RW) // 2 + RW, (im.height - RH) // 2 + RH))
            bx = fit_box(RW / 2, RH / 2, RH)
            self.boxes = [(bx, bx)]
            self.p = None
        elif b["freeze"]:
            self.still = Image.frombytes("RGB", (RW, RH), grab(b["r0"], f"{RW}:{RH}", eq=True))
            a = np.frombuffer(grab(b["r0"]), np.uint8).reshape(480, 270, 3).astype(int)
            scr = detect(a) or (0, 0, RW, RH)
            self.boxes = [boxes_for(scr, b)]
            if "box" in b:   # 手动指定裁切（自动识别不准时）
                bx = fit_box(*b["box"])
                self.boxes = [(bx, bx)]
            self.p = None
        else:
            self.still = None
            vf = f"setpts=PTS/{b['sp']:.4f},fps=30000/1001"
            args = ["ffmpeg", "-v", "error", "-ss", f"{b['r0']:.3f}", "-i", REC, "-t", f"{D * b['sp'] + 0.5:.3f}", "-an"]
            low = subprocess.run(args + ["-vf", vf + ",scale=270:480", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                 capture_output=True).stdout
            k = len(low) // (270 * 480 * 3)
            raw = [detect(np.frombuffer(low, np.uint8, 270 * 480 * 3, j * 270 * 480 * 3).reshape(480, 270, 3).astype(int)) for j in range(k)]
            tr = smooth_track(raw, (0, 0, RW, RH))
            self.boxes = [boxes_for(s, b) for s in tr] or [boxes_for((0, 0, RW, RH), b)]
            self.p = subprocess.Popen(args + ["-vf", vf + "," + EQ, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        for _ in range(skip):
            self.next()

    def next(self):
        if self.p is None:
            self.last = self.still
        else:
            buf = self.p.stdout.read(RW * RH * 3)
            if len(buf) == RW * RH * 3:
                self.last = Image.frombytes("RGB", (RW, RH), buf)
        self.i += 1
        return self.last

    def box(self):
        return self.boxes[min(self.i - 1, len(self.boxes) - 1)]

    def close(self):
        if self.p:
            self.p.kill()


def smooth(p):
    p = min(1.0, max(0.0, p))
    return p * p * (3 - 2 * p)


def card_layer(img, t, b, boxes):
    """录屏卡片：圆角柔阴影；只有指定了焦点的段才慢推；进出场淡入淡出。"""
    p = smooth((t - b["t0"]) / max(0.5, b["t1"] - b["t0"]))
    b0, b1 = boxes
    box = tuple(a + (c - a) * p for a, c in zip(b0, b1))
    if "img" in b and not b.get("nopush"):   # 图片给一点点慢推，不死板
        cx, cy, hh = RW / 2, RH / 2, (box[3] - box[1]) * (1 - 0.05 * p)
        box = fit_box(cx, cy, hh)
    if "line" in b:
        img = draw_line(img, b["line"], ((t - b["t0"] - 0.2) / (0.3 * len(b["line"]))) if isinstance(b["line"], list) else (t - b["t0"] - 0.3) / 0.45, scale=(box[3] - box[1]) / CH_ * 0.62)
    if "circle" in b:
        img = draw_circle(img, b["circle"], (t - b["t0"] - 0.3) / 0.5, scale=(box[3] - box[1]) / CH_ * 0.62)
    card = img.crop(tuple(int(v) for v in box)).resize((CW, CH_), Image.BICUBIC).convert("RGBA")
    card.putalpha(CARD_MASK)
    first = not any(o is not b and abs(o["t1"] - b["t0"]) < 0.01 for o in BROLL)
    a_in = min(1.0, (t - b["t0"]) / 0.2) if first else 1.0
    a_out = 1.0 if b.get("chain") else min(1.0, (b["t1"] - t) / 0.18)
    al = max(0.0, min(a_in, a_out))
    layer = Image.new("RGBA", (W, H))
    layer.alpha_composite(CARD_SHADOW, (CX - 60, CY - 60))
    layer.alpha_composite(card, (CX, CY))
    if al < 1.0:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * al)))
    return layer


# ---------- 手机样机 ----------
MW, MH = 1206, 2622                 # 手机直录尺寸
SW, SH = 546, round(546 * MH / MW)  # 样机里屏幕尺寸
BZ = 15                             # 边框
PW, PH = SW + BZ * 2, SH + BZ * 2
PX, PY = (W - PW) // 2, 44
_bg = Image.open("imgs/pinkgrad.png").convert("RGB")
MOCK_BG = _bg.crop((0, 240, 1080, 1680)).convert("RGBA")


def _rr(size, r, S=3):
    big = Image.new("L", (size[0] * S, size[1] * S), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, size[0] * S - 1, size[1] * S - 1), radius=r * S, fill=255)
    return big.resize(size, Image.LANCZOS)


SCREEN_MASK = _rr((SW, SH), 56)
PHONE = Image.new("RGBA", (PW, PH))
_body = Image.new("RGBA", (PW, PH), (32, 29, 34, 255))
_body.putalpha(_rr((PW, PH), 70))
PHONE.alpha_composite(_body)
_ring = Image.new("RGBA", (PW, PH), (120, 112, 122, 255))   # 金属边一圈细高光
_rm = _rr((PW, PH), 70)
_inner = Image.new("L", (PW, PH), 0)
_inner.paste(_rr((PW - 4, PH - 4), 68), (2, 2))
_ring.putalpha(Image.fromarray(np.clip(np.array(_rm, int) - np.array(_inner, int), 0, 255).astype(np.uint8)))
PHONE.alpha_composite(_ring)
_psh = Image.new("RGBA", (PW + 160, PH + 160))
_pm = Image.new("L", _psh.size, 0)
_pm.paste(_rr((PW, PH), 70).point(lambda v: int(v * 0.32)), (80, 104))
_psh = Image.new("RGBA", _psh.size, (150, 60, 95, 255))
_psh.putalpha(_pm.filter(ImageFilter.GaussianBlur(30)))
PHONE_SHADOW = _psh
BTN = [(-4, 250, 4, 330), (-4, 360, 4, 440), (PW, 300, PW + 4, 420)]   # 侧边按键


class MockReader:
    def __init__(self, s, skip=0):
        self.s, self.last = s, None
        D = s["t1"] - s["t0"]
        if s["freeze"]:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{s['r0']:.3f}", "-i", s["src"], "-frames:v", "1",
                                  "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
            self.still, self.p = Image.frombytes("RGB", (MW, MH), raw), None
        else:
            self.still = None
            self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{s['r0']:.3f}", "-i", s["src"], "-t", f"{D * s['sp'] + 0.5:.3f}",
                                       "-an", "-vf", f"setpts=PTS/{s['sp']:.4f},fps=30000/1001", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                      stdout=subprocess.PIPE)
        for _ in range(skip):
            self.next()

    def next(self):
        if self.p is None:
            self.last = self.still
        else:
            buf = self.p.stdout.read(MW * MH * 3)
            if len(buf) == MW * MH * 3:
                self.last = Image.frombytes("RGB", (MW, MH), buf)
        return self.last

    def close(self):
        if self.p:
            self.p.kill()


def mock_layer(img, t, s):
    if "line" in s:
        img = draw_line(img, s["line"], (t - s["t0"] - 0.3) / 0.45, scale=2.0)
    scr = img.resize((SW, SH), Image.LANCZOS).convert("RGBA")
    scr.putalpha(SCREEN_MASK)
    ph = PHONE.copy()
    ph.alpha_composite(scr, (BZ, BZ))
    z = 1.0
    if s.get("zoom"):   # 讲到重点才拉近，讲完退回
        D = s["t1"] - s["t0"]
        z = 1 + (s["zoom"] - 1) * min(smooth((t - s["t0"] - 0.35) / 0.55), smooth((s["t1"] - t) / 0.4))
    rise = 36 * (1 - smooth((t - s["bt0"]) / 0.35))
    al = min(1.0, (t - s["bt0"]) / 0.25, (s["bt1"] - t) / 0.25)
    layer = MOCK_BG.copy()
    if z == 1.0:
        layer.alpha_composite(PHONE_SHADOW, (PX - 80, int(PY - 80 + rise)))
        d = ImageDraw.Draw(layer)
        for bx in BTN:
            d.rounded_rectangle((PX + bx[0], PY + bx[1] + rise, PX + bx[2], PY + bx[3] + rise), radius=2, fill=(32, 29, 34, 255))
        layer.alpha_composite(ph, (PX, int(PY + rise)))
    else:
        fx, fy = s["line"][0] / 2 + s["line"][2] / 2, s["line"][1]
        Fx, Fy = PX + BZ + fx * SW / MW, PY + BZ + fy * SH / MH   # 以下划线为中心放大
        Fy_t = Fy + (H * 0.42 - Fy) * (z - 1) / (s["zoom"] - 1)    # 顺便挪到画面偏中
        big = ph.resize((int(PW * z), int(PH * z)), Image.BICUBIC)
        ox, oy = Fx - (Fx - PX) * z, Fy_t - (Fy - PY) * z
        shb = PHONE_SHADOW.resize((int(PHONE_SHADOW.width * z), int(PHONE_SHADOW.height * z)), Image.BILINEAR)
        comp(layer, shb, ox - 80 * z, oy - 80 * z)
        comp(layer, big, ox, oy)
    if al < 1.0:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * max(0.0, al))))
    return layer


# ---------- 音频 ----------
def mix_audio(path_out):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "base.mov", "-vn", "-af",
                    "highpass=f=70,loudnorm=I=-15:TP=-1.5:LRA=9", "-ar", "48000", "-ac", "2", "voice10.wav"], check=True)
    v, sr = sf.read("voice10.wav")
    out = v.copy()
    for t, name, g in sfx:
        s, _ = sf.read(f"sfx/{name}.wav")
        if s.ndim == 1:
            s = np.stack([s, s], 1)
        i = int(max(0, t) * sr)
        n = min(len(s), len(out) - i)
        if n > 0:
            out[i:i + n] += s[:n] * g
    out = np.clip(out, -0.98, 0.98)
    sf.write(path_out, out, sr)


def comp(dst, src, x, y):
    """alpha_composite，允许负坐标/超出边界。"""
    x, y = int(x), int(y)
    sx, sy = max(0, -x), max(0, -y)
    if sx >= src.width or sy >= src.height:
        return
    dst.alpha_composite(src.crop((sx, sy, src.width, src.height)) if (sx or sy) else src, (max(0, x), max(0, y)))


def main():
    rng = None
    if len(sys.argv) > 1 and sys.argv[1] == "--range":
        rng = (float(sys.argv[2]), float(sys.argv[3]), sys.argv[4])
    elif len(sys.argv) > 1:
        for ts in sys.argv[1:]:
            t = float(ts)
            ov, _ = frame(t)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", "base.mov", "-frames:v", "1", "bg.png"], check=True)
            bg = Image.open("bg.png").convert("RGBA")
            bg.alpha_composite(ov)
            bg.convert("RGB").save(f"pv_{ts}.jpg", quality=88)
        return
    k0, k1 = 0, int(DUR * FPS)
    out, pre, aud = "out10.mp4", [], ["-i", "mix10.wav"]
    if rng:
        k0, k1, out = int(rng[0] * FPS), int(rng[1] * FPS), rng[2]
        pre, aud = ["-ss", f"{k0 / FPS:.4f}"], []
    else:
        mix_audio("mix10.wav")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y"] + pre + ["-i", "base.mov",
                          "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", "30000/1001", "-i", "-"] + aud +
                         ["-filter_complex", "[0:v]crop=1080:1440:0:180,eq=brightness=0.02:contrast=1.04:saturation=1.05[b];[b][1:v]overlay=0:0:format=auto,format=yuv420p[v]",
                          "-map", "[v]"] + (["-map", "2:a", "-c:a", "aac", "-b:a", "192k"] if not rng else []) +
                         ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-frames:v", str(k1 - k0), "-movflags", "+faststart", out],
                         stdin=subprocess.PIPE)
    last_sig, last_bytes, last_canvas = None, None, None
    reader, rkey = None, None
    for k in range(k0, k1):
        t = k / FPS
        canvas, sig = frame(t, last_sig)
        if canvas is not None:
            last_canvas, last_bytes, last_sig = canvas, canvas.tobytes(), sig
        if in_mock(t):
            si = next(i for i, s in enumerate(MOCK) if s["t0"] <= t < s["t1"])
            key, src = ("m", si), MOCK[si]
        else:
            ai = next((i for i, b in enumerate(BROLL) if b["t0"] <= t < b["t1"]), None)
            key, src = (("b", ai), BROLL[ai]) if ai is not None else (None, None)
        if key is None:
            p.stdin.write(last_bytes)
            continue
        if key != rkey:
            if reader:
                reader.close()
            skip = max(0, int((t - src["t0"]) * FPS))
            reader = (MockReader if key[0] == "m" else BrollReader)(src, skip)
            rkey = key
        img = reader.next()
        if img is None:
            p.stdin.write(last_bytes)
            continue
        layer = mock_layer(img, t, src) if key[0] == "m" else card_layer(img, t, src, reader.box())
        layer.alpha_composite(last_canvas)
        p.stdin.write(layer.tobytes())
        if k % 900 == 0:
            print(f"{t:.0f}s", flush=True)
    p.stdin.close()
    p.wait()
    print("done")


if __name__ == "__main__":
    main()
