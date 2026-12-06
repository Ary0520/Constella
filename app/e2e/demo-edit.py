#!/usr/bin/env python3
"""Cut the recorded demo into an MP4: python app/e2e/demo-edit.py VIDEO_DIR
Reads raw.webm + segments.json from e2e/demo-video.cjs. Playwright's recording runs slower than the wall clock,
so segment times are scaled by raw_duration / last_mark. Drops the new-basket cut (often caught mid-load) and trims
the landing cut's tail (page change). Needs imageio-ffmpeg (full ffmpeg) in the venv."""
import json, re, subprocess, sys
from pathlib import Path
import imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe(); d = Path(sys.argv[1])
raw = str(d / "raw.webm"); segs = json.loads((d / "segments.json").read_text())
info = subprocess.run([FF, "-hide_banner", "-i", raw], capture_output=True, text=True).stderr
h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info).groups(); dur = int(h) * 3600 + int(m) * 60 + float(s)
k = dur / (segs[-1][1] + 0.3)
keep = [[a * k + (0.5 if i == 2 else 0), z * k - (1.3 if i == 1 else 0)] for i, (a, z) in enumerate(segs) if i != 9]  # sign-in cut opens on a loading frame
(d / "edit.json").write_text(json.dumps({"scale": k, "dropped": [9], "trimmed_end": {"1": 1.3}, "segments_raw_seconds": keep}, indent=1))
parts = "".join(f"[0:v]trim=start={a:.2f}:end={z:.2f},setpts=PTS-STARTPTS[v{i}];" for i, (a, z) in enumerate(keep))
graph = parts + "".join(f"[v{i}]" for i in range(len(keep))) + f"concat=n={len(keep)}:v=1:a=0,fps=30,format=yuv420p[out]"
out = d / "constella-treasuries-demo.mp4"
subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", "-i", raw, "-filter_complex", graph, "-map", "[out]",
                "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-movflags", "+faststart", str(out)], check=True)
r = subprocess.run([FF, "-hide_banner", "-i", str(out), "-vf", "negate,blackdetect=d=0.15:pic_th=0.98", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
blank = [l.split("]")[-1].strip() for l in r.splitlines() if "black_start" in l]
print(f"{out} ({sum(z - a for a, z in keep):.1f}s); blank stretches: {blank or 'none'}")
