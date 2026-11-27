#!/bin/zsh
# 封面挑帧：取口播里每个停顿（>0.6s）的中间帧，拼成带编号的对比图。
# 停顿时嘴是闭着的、表情最「准备好」；说话中间抽的帧容易张嘴、没准备好。
# 用法：pick_frames.sh 口播原片.mp4 输出目录
set -e
V="$1"; O="$2"; mkdir -p "$O/frames"
ffmpeg -hide_banner -nostats -i "$V" -vn -af silencedetect=noise=-35dB:d=0.6 -f null - 2>&1 | grep -o "silence_\(start\|end\): [0-9.]*" > "$O/sil.txt"
python3 - "$O" <<'PY'
import sys; o=sys.argv[1]; s=None; pts=[]
for l in open(f"{o}/sil.txt"):
    k,v=l.split(": "); v=float(v)
    if k=="silence_start": s=v
    elif s is not None: pts.append(round((s+v)/2,2)); s=None
open(f"{o}/pts.txt","w").write(" ".join(map(str,pts)))
PY
i=0
for t in $(cat "$O/pts.txt"); do
  ffmpeg -v error -y -ss $t -i "$V" -frames:v 1 -vf "scale=240:-1" "$O/frames/$(printf %03d $i)_$t.jpg"; i=$((i+1))
done
ffmpeg -v error -y -pattern_type glob -i "$O/frames/*.jpg" -vf "scale=120:-1,tile=12x8" "$O/挑帧总览.jpg"
echo "共 $i 帧；总览 $O/挑帧总览.jpg，文件名里是秒数"
