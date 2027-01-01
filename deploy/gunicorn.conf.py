"""Konfigurasi gunicorn = server Python DI BELAKANG program inti Go (bin/prokopim).

Dinyalakan, dijaga, dan dimatikan oleh program Go; lihat ExecStart di deploy/prokofix-laptop.service dan deploy/superapp.service:
    bin/prokopim -port 8000 -perintah ".venv/bin/gunicorn --config deploy/gunicorn.conf.py --bind 127.0.0.1:{port} run:app"
`run:app` = objek `app` di run.py (dibuat create_app() saat diimpor; bagian "python run.py" tidak dijalankan).
"""
import os

# Login dan hak akses ada di program Go. Gunicorn yang dijalankan langsung hanya akan menjawab 403 untuk semua halaman, jadi lebih baik
# gagal di sini dengan sebab yang jelas di journalctl.
if not os.environ.get("SUPERAPP_KUNCI_INTI"):
    raise SystemExit("Berkas layanan systemd masih versi lama: yang dijalankan sekarang bin/prokopim, bukan gunicorn. "
                     "Ikuti deploy/README.md bagian \"Pindah ke program Go\".")

# WAJIB 1 proses: proses latar Pemecah SPT berjalan sebagai THREAD di dalam proses web dan progresnya ditanyakan
# ke proses yang sama. Lebih dari 1 worker = permintaan bisa jatuh ke proses lain. Konkurensi lewat thread.
workers = 1
worker_class = "gthread"
threads = 8

# Ekspor Word/PDF, gabung PDF, dan cadangan berjalan dalam satu permintaan; beri waktu cukup.
# (Untuk gthread, timeout = batas proses worker tidak memberi tanda hidup, bukan batas lama permintaan.)
timeout = 300
graceful_timeout = 60
keepalive = 5

# JANGAN pakai max_requests: worker yang dimulai ulang akan memutus thread pemrosesan SPT yang sedang jalan.

# Header X-Forwarded-* hanya dipercaya dari program Go di mesin yang sama
forwarded_allow_ips = "127.0.0.1"

# Log ke stdout/stderr -> ditangkap journald (lihat: journalctl -u superapp)
accesslog = "-"
errorlog = "-"
loglevel = "info"
# Format log akses + LAMA PROSES di server dalam milidetik (angka terakhir, "ms"). Untuk membedakan lambat di
# server vs lambat di jaringan (Cloudflare Tunnel): angka ms kecil (puluhan) = server cepat, lambatnya di jaringan.
# Yang tercatat hanya halaman yang dikerjakan Python; Beranda, Alat, Arsip, Cari, Pengaturan, dst. dikerjakan Go tanpa log akses.
#   journalctl --user -u prokofix -f      (laptop)   |   journalctl -u superapp -f   (server)
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(M)sms'
