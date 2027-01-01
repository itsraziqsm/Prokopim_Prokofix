#!/usr/bin/env bash
# Ubah setiap keluar/*.webm menjadi MP4 kecil + poster JPG di app/static/panduan/umum/.
set -e
cd "$(dirname "$0")"
TUJUAN="../../app/static/panduan/umum"
mkdir -p "$TUJUAN"
for webm in keluar/*.webm; do
  [ -e "$webm" ] || continue
  nama="$(basename "$webm" .webm)"
  ffmpeg -hide_banner -loglevel error -i "$webm" -an -vf "fps=24,format=yuv420p" \
    -c:v libx264 -crf 28 -preset veryslow -movflags +faststart "$TUJUAN/$nama.mp4" -y
  ffmpeg -hide_banner -loglevel error -ss 0.3 -i "$webm" -frames:v 1 -vf "scale=1440:-1" "$TUJUAN/$nama.jpg" -y
  echo "$(du -h "$TUJUAN/$nama.mp4" | cut -f1)  $nama.mp4"
done
