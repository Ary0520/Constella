#!/usr/bin/env bash
# Mix music + SFX, master to -14 LUFS (web), mux onto a rendered picture.
# usage: scripts/mix.sh <video.mp4> <out.mp4> [music.wav]
set -euo pipefail
FF=$(~/.cache/constella-venv/bin/python -c "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())")
VID=$1; OUT=$2; MUS=${3:-out/music.wav}; SFX=${4:-out/sfx.wav}
"$FF" -hide_banner -loglevel error -y -i "$VID" -i "$MUS" -i "$SFX" -filter_complex \
 "[1:a]volume=-7dB[m];[2:a]volume=0dB[s];[m][s]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1:LRA=11[a]" \
 -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 256k -ar 48000 -shortest "$OUT"
echo "$OUT"
