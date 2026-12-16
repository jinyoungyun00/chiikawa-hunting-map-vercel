"""로컬 실행: python3 scripts/dev.py  →  http://localhost:3000

.env.local 의 토스 테스트 키를 읽고, Vercel과 같은 방식으로
/api/toss 는 서버 함수로, 나머지 주소는 index.html 로 응답한다.
"""
import os
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
env = ROOT / ".env.local"
if env.exists():
    for line in env.read_text().splitlines():
        name, sep, value = line.partition("=")
        if sep and not name.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip())

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "api"))
from toss import handler as TossHandler  # noqa: E402


class Dev(TossHandler):
    def do_GET(self):
        if urlsplit(self.path).path == "/api/toss":
            return super().do_GET()
        raw = (ROOT / "index.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        if urlsplit(self.path).path == "/api/toss":
            return super().do_POST()
        self.send_error(404)


port = int(os.environ.get("PORT", 3000))
print(f"http://localhost:{port}", flush=True)
ThreadingHTTPServer(("127.0.0.1", port), Dev).serve_forever()
