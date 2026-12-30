#!/usr/bin/env bash
# Rekam video Panduan: jalankan server demo sementara -> Playwright -> .webm di keluar/.
set -e
cd "$(dirname "$0")"
PORT="${1:-5099}"
INST="$(mktemp -d)"
python server.py "$INST" "$PORT" >/tmp/panduan_server.log 2>&1 &
SRV=$!
trap 'kill $SRV 2>/dev/null; rm -rf "$INST"' EXIT
for i in $(seq 40); do curl -s -o /dev/null "http://127.0.0.1:$PORT/masuk" && break; sleep 0.25; done
node rekam.mjs "$PORT" keluar
