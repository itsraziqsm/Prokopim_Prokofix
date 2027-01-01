"""Server Python untuk pembanding: python server.py <folder_instance> <port>. Waitress/gunicorn tidak diperlukan."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from werkzeug.serving import WSGIRequestHandler               # noqa: E402

from app import create_app                                    # noqa: E402

logging.getLogger("werkzeug").setLevel(logging.ERROR)
WSGIRequestHandler.protocol_version = "HTTP/1.1"              # sambungan tetap, seperti browser
create_app(instance_path=sys.argv[1]).run(host="127.0.0.1", port=int(sys.argv[2]), threaded=True, use_reloader=False)
