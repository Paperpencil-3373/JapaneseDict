from __future__ import annotations

import json
import mimetypes
import sys
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .formatter import filename_for_term, format_markdown
from .providers import KotobankProvider, LookupError, load_configured_providers, lookup_all


ROOT = Path(__file__).resolve().parent
STATIC_ROOT = ROOT / "static"
RESULTS: dict[str, tuple[str, str]] = {}
PROVIDERS = [KotobankProvider(), *load_configured_providers(ROOT.parent / "sources.json")]


def render_page(term: str = "", markdown: str = "", result_id: str = "", error: str = "") -> bytes:
    preview = escape_html(markdown)
    error_html = f'<div class="notice error">{escape_html(error)}</div>' if error else ""
    download_html = (
        f'<a class="button secondary" href="/download/{result_id}">下載 Markdown</a>' if result_id else ""
    )
    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>JapaneseDict</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <main class="shell">
    <section class="lookup">
      <div>
        <h1>JapaneseDict</h1>
        <p>輸入日文詞彙，生成整理過的日中字典 Markdown。</p>
      </div>
      <form method="post" action="/lookup" class="search-form">
        <input name="term" value="{escape_html(term)}" placeholder="例：言葉、走る、美しい" autocomplete="off" autofocus>
        <button type="submit">查詢</button>
      </form>
      {error_html}
    </section>
    <section class="result">
      <div class="result-header">
        <h2>Markdown 預覽</h2>
        {download_html}
      </div>
      <pre>{preview or "查詢結果會顯示在這裡。"}</pre>
    </section>
  </main>
</body>
</html>""".encode("utf-8")


def escape_html(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


class JapaneseDictHandler(BaseHTTPRequestHandler):
    server_version = "JapaneseDict/0.1"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.respond_html(render_page())
            return
        if parsed.path.startswith("/static/"):
            self.serve_static(parsed.path)
            return
        if parsed.path.startswith("/download/"):
            self.serve_download(parsed.path.removeprefix("/download/"))
            return
        if parsed.path == "/health":
            self.respond_json({"ok": True})
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/lookup":
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return

        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8", errors="replace")
        term = parse_qs(body).get("term", [""])[0].strip()

        try:
            entry = lookup_all(term, PROVIDERS)
            markdown = format_markdown(entry)
            result_id = uuid.uuid4().hex
            RESULTS[result_id] = (filename_for_term(entry.term), markdown)
            self.respond_html(render_page(term=term, markdown=markdown, result_id=result_id))
        except LookupError as exc:
            self.respond_html(render_page(term=term, error=str(exc)))

    def serve_static(self, path: str) -> None:
        relative = path.removeprefix("/static/").replace("/", "\\")
        target = (STATIC_ROOT / relative).resolve()
        if STATIC_ROOT.resolve() not in target.parents and target != STATIC_ROOT.resolve():
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return
        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.end_headers()
        self.wfile.write(target.read_bytes())

    def serve_download(self, result_id: str) -> None:
        if result_id not in RESULTS:
            self.send_error(HTTPStatus.NOT_FOUND, "Result expired or not found")
            return
        filename, markdown = RESULTS[result_id]
        data = markdown.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/markdown; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def respond_html(self, body: bytes) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def respond_json(self, payload: dict[str, object]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))


def main() -> None:
    host = "127.0.0.1"
    port = 8000
    httpd = ThreadingHTTPServer((host, port), JapaneseDictHandler)
    print(f"JapaneseDict running at http://{host}:{port}")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
