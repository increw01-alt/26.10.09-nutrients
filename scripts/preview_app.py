"""로컬 앱 화면 미리보기. 실행: python scripts/preview_app.py [--port 8083] [--open]"""
import argparse
import functools
import http.server
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class PreviewHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?", 1)[0] == "/__app-preview":
            page = (ROOT / "scripts" / "app-preview.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
        else:
            super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8083)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/__app-preview"
    handler = functools.partial(PreviewHandler, directory=str(ROOT))
    try:
        with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
            print(f"App preview: {url}\nStop: Ctrl+C", flush=True)
            if args.open:
                threading.Timer(0.5, lambda: webbrowser.open(url)).start()
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as error:
        raise SystemExit(f"Cannot start preview ({error}). Try --port 8084.")
