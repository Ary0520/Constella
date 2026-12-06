"""Track the laptop's blank white screen in the desk plate, frame by frame -> src/v3/deskTrack.json
Each entry: [x, y, w, h] in 1920x1080 px (the screen is near-frontal, so an axis-aligned rect is enough)."""
import json, sys
import numpy as np
import imageio_ffmpeg
from scipy import ndimage

src = sys.argv[1] if len(sys.argv) > 1 else "public/plates/desk.mp4"
gen = imageio_ffmpeg.read_frames(src)
meta = next(gen)
W, H = meta["size"]
out = []
for raw in gen:
    a = np.frombuffer(raw, np.uint8).reshape(H, W, 3).astype(np.int16)
    bright = a.min(2) > 215
    flat = (a.max(2) - a.min(2)) < 22
    mask = ndimage.binary_opening(bright & flat, iterations=2)
    lab, n = ndimage.label(mask)
    if n == 0:
        out.append(out[-1]); continue
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    k = int(np.argmax(sizes)) + 1
    ys, xs = np.where(lab == k)
    # robust edges: 0.5/99.5 percentiles ignore stray pixels
    x0, x1 = np.percentile(xs, 0.3), np.percentile(xs, 99.7)
    y0, y1 = np.percentile(ys, 0.3), np.percentile(ys, 99.7)
    out.append([round(float(x0), 1), round(float(y0), 1), round(float(x1 - x0), 1), round(float(y1 - y0), 1)])
# light temporal smoothing (the camera move is smooth; detection jitter is not)
arr = np.array(out)
sm = ndimage.uniform_filter1d(arr, size=5, axis=0, mode="nearest")
json.dump({"fps": meta["fps"], "frames": [[round(v, 1) for v in r] for r in sm.tolist()]}, open("src/v3/deskTrack.json", "w"))
print(len(out), "frames;", "first", out[0], "last", out[-1], "aspect", round(out[0][2] / out[0][3], 3))
