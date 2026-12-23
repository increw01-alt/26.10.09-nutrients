"""로컬 확인용 서버 — Cloudflare Pages 처럼 확장자 없는 주소(/i/zinc)를 .html 파일로 보여 준다.

  python scripts/dev_server.py [포트]      # 기본 8080, 127.0.0.1 에서만 열림
내부 링크가 확장자 없는 정식 주소라 python -m http.server 로는 링크가 404 가 된다."""
from __future__ import annotations

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Handler(SimpleHTTPRequestHandler):
    def send_head(self):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if not path.endswith("/") and "." not in path.rsplit("/", 1)[-1]:   # compare 처럼 같은 이름의 폴더가 있어도 페이지가 먼저
            if Path(self.translate_path(path + ".html")).is_file():
                self.path = path + ".html"
        return super().send_head()


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    print(f"http://localhost:{port}  (종료: Ctrl+C)")
    ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(ROOT))).serve_forever()


if __name__ == "__main__":
    main()
