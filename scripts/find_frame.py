"""截图找原帧：菜菜发来视频截图 + 大概秒数，在原片前后 1.5 秒里逐帧比对，找出最像的那一帧。
用法：python find_frame.py 原片.mp4 截图.png 大概秒数   → 打印精确秒数和相似度（>0.85 基本就是它）"""
import numpy as np, subprocess, sys
from PIL import Image
D=8  # 下采样
def frames(t0,t1):
    w,h=SW//D,SH//D
    raw=subprocess.run(["ffmpeg","-v","error","-ss",str(t0),"-t",str(t1-t0),"-i",V,"-vf",f"scale={w}:{h},format=gray","-f","rawvideo","-"],capture_output=True).stdout
    n=len(raw)//(w*h); return [np.frombuffer(raw,np.uint8,w*h,i*w*h).reshape(h,w).astype(float) for i in range(n)]
def ncc(a,b):
    a=a-a.mean(); b=b-b.mean(); return (a*b).sum()/np.sqrt((a*a).sum()*(b*b).sum()+1e-9)
V, shot, tc = sys.argv[1], sys.argv[2], float(sys.argv[3])
SW, SH = map(int, subprocess.run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=width,height","-of","csv=p=0",V],capture_output=True,text=True).stdout.strip().split(","))
t0, t1 = max(0, tc - 1.5), tc + 1.5
ref = Image.open(shot).convert("L")
fs = frames(t0, t1); f0 = fs[len(fs)//2]; best = None
for k in np.arange(0.30, 1.00, 0.02):
    rw, rh = int(ref.width/(k*D)), int(ref.height/(k*D))
    if rw > f0.shape[1] or rh > f0.shape[0]: continue
    r = np.asarray(ref.resize((rw, rh))).astype(float)
    for y in range(0, f0.shape[0]-rh+1, 2):
        for x in range(0, f0.shape[1]-rw+1, 2):
            c = ncc(r, f0[y:y+rh, x:x+rw])
            if best is None or c > best[0]: best = (c, k, x, y, rw, rh)
c, k, x, y, rw, rh = best
r = np.asarray(ref.resize((rw, rh))).astype(float)
sc = [ncc(r, f[y:y+rh, x:x+rw]) for f in fs]
i = int(np.argmax(sc))
print(f"精确秒数 {t0 + i*(t1-t0)/len(fs):.3f}  相似度 {sc[i]:.3f}  截图对应原片区域 {(x*D, y*D, (x+rw)*D, (y+rh)*D)}")
