"""
2-second Storyboard Preview Sheet Generator for cai-jianji Skill.
Extracts 6-8 key frames from a video (or list of source clips) and composites a clean
editorial contact sheet so Caicai can visually review shots BEFORE recording or editing.

Usage:
  uv run --offline --python 3.12 --with pillow python scripts/storyboard_preview.py \
      --title "EP02 分镜预览" --out storyboard.jpg \
      --shot "01 · 0:00-0:03|开场镜头|clip1.mp4@1.5" \
      --shot "02 · 0:03-0:06|对比镜头|clip2.mp4@2.0"
"""
import argparse, os, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_FONT = os.path.join(SKILL_DIR, "assets", "fonts", "pingfang.ttc")
HDR2SDR = (
    "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
    "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p"
)

def extract_frame(src, ts, out_png, hdr=False):
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", str(ts), "-i", src]
    if hdr:
        cmd += ["-vf", HDR2SDR]
    cmd += ["-frames:v", "1", out_png]
    subprocess.run(cmd, check=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", default="关键帧分镜预览图")
    ap.add_argument("--out", required=True)
    ap.add_argument("--shot", action="append", required=True, help="CODE|DESC|PATH@SECONDS")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--hdr", action="store_true", help="Apply HLG->Rec.709 hable:desat=0 tone mapping")
    args = ap.parse_args()

    shots = []
    for s in args.shot:
        code, desc, loc = s.split("|", 2)
        path, ts = loc.rsplit("@", 1)
        shots.append((code.strip(), desc.strip(), path.strip(), ts.strip()))

    cols = min(args.cols, max(1, len(shots)))
    rows = (len(shots) + cols - 1) // cols
    cw, ch = 360, 640
    pad, hdr_h, lbl_h = 24, 88, 68
    W = cols * cw + (cols + 1) * pad
    H = hdr_h + rows * (ch + lbl_h + pad) + pad

    canvas = Image.new("RGB", (W, H), (250, 245, 247))
    dr = ImageDraw.Draw(canvas)
    f_h1 = ImageFont.truetype(DEFAULT_FONT, 32, index=7)
    f_t1 = ImageFont.truetype(DEFAULT_FONT, 20, index=7)
    f_t2 = ImageFont.truetype(DEFAULT_FONT, 17, index=4)

    dr.text((pad, 22), args.title, fill=(36, 31, 34), font=f_h1)

    with tempfile.TemporaryDirectory() as td:
        for idx, (code, desc, path, ts) in enumerate(shots):
            tmp = os.path.join(td, f"f_{idx}.png")
            extract_frame(path, ts, tmp, hdr=args.hdr)
            im = Image.open(tmp)
            # Fit cleanly into 9:16 card (cover crop)
            scale = max(cw / im.width, ch / im.height)
            im = im.resize((int(im.width * scale), int(im.height * scale)), Image.Resampling.LANCZOS)
            x0 = (im.width - cw) // 2
            y0 = (im.height - ch) // 2
            im = im.crop((x0, y0, x0 + cw, y0 + ch))

            r, c = divmod(idx, cols)
            x = pad + c * (cw + pad)
            y = hdr_h + r * (ch + lbl_h + pad)
            canvas.paste(im, (x, y))
            dr.rectangle([x, y, x + cw, y + ch], outline=(228, 206, 216), width=2)
            dr.rectangle([x, y + ch, x + cw, y + ch + lbl_h], fill=(255, 255, 255), outline=(228, 206, 216), width=2)
            dr.text((x + 12, y + ch + 10), code, fill=(204, 102, 138), font=f_t1)
            dr.text((x + 12, y + ch + 38), desc, fill=(56, 48, 52), font=f_t2)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    canvas.save(args.out, quality=92)
    print(f"Saved storyboard preview ({len(shots)} shots): {args.out}")

if __name__ == "__main__":
    main()
