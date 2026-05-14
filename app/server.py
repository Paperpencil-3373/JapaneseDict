from __future__ import annotations

import json
import mimetypes
import os
import sys
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .config import AppPaths, default_base_url, default_model, load_dotenv, save_translation_settings
from .formatter import filename_for_term, format_markdown
from .providers import (
    LookupError,
    add_source_config,
    load_source_configs,
    lookup_all,
    providers_from_config,
    toggle_source_config,
)
from .translator import OpenAICompatibleTranslator, TranslationError, translation_status


ROOT = Path(__file__).resolve().parent
PATHS = AppPaths(root=ROOT.parent, static=ROOT / "static", sources=ROOT.parent / "sources.json", env=ROOT.parent / ".env")
load_dotenv(PATHS.env)
RESULTS: dict[str, tuple[str, str]] = {}


def render_page(term: str = "", markdown: str = "", result_id: str = "", error: str = "") -> bytes:
    preview = escape_html(markdown)
    error_html = f'<div class="notice error">{escape_html(error)}</div>' if error else ""
    download_html = (
        f'<a class="button secondary" href="/download/{result_id}">下載 Markdown</a>' if result_id else ""
    )
    status = translation_status()
    status_class = "ok" if status.enabled else "warn"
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
    <nav class="top-nav">
      <a href="/">查詢</a>
      <a href="/settings">設定</a>
    </nav>
    <section class="lookup">
      <div>
        <h1>JapaneseDict</h1>
        <p>輸入日文詞彙，查詢來源網站後生成繁體中文日中字典 Markdown。</p>
      </div>
      <div class="notice {status_class}">
        翻譯狀態：{escape_html(status.message)}，
        Provider：{escape_html(status.provider)}，
        模型：{escape_html(status.model)}
      </div>
      <form method="post" action="/lookup" class="search-form">
        <input name="term" value="{escape_html(term)}" placeholder="例：言葉、走る、美しい" autocomplete="off" autofocus>
        <button type="submit">查詢並翻譯</button>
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


def render_settings(message: str = "", error: str = "") -> bytes:
    configs = load_source_configs(PATHS.sources)
    status = translation_status()
    rows = []
    for index, config in enumerate(configs):
        enabled = "啟用" if config.enabled else "停用"
        rows.append(
            f"""
            <tr>
              <td>{escape_html(config.name)}</td>
              <td><code>{escape_html(config.url_template)}</code></td>
              <td>{enabled}</td>
              <td>
                <form method="post" action="/settings/toggle-source">
                  <input type="hidden" name="index" value="{index}">
                  <button class="small" type="submit">切換</button>
                </form>
              </td>
            </tr>
            """
        )

    message_html = f'<div class="notice ok">{escape_html(message)}</div>' if message else ""
    error_html = f'<div class="notice error">{escape_html(error)}</div>' if error else ""
    masked = "已儲存在 .env" if os.environ.get("TRANSLATION_API_KEY") or os.environ.get("OPENAI_API_KEY") else "尚未設定"
    openrouter_selected = "selected" if status.provider == "openrouter" else ""
    openai_selected = "selected" if status.provider == "openai" else ""
    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>JapaneseDict 設定</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <main class="shell">
    <nav class="top-nav">
      <a href="/">查詢</a>
      <a href="/settings">設定</a>
    </nav>
    <section class="lookup">
      <h1>設定</h1>
      {message_html}
      {error_html}
      <h2>翻譯 API</h2>
      <p>目前狀態：{escape_html(status.message)}。API key：{masked}</p>
      <form method="post" action="/settings/translation" class="settings-form">
        <label>Provider
          <select name="provider">
            <option value="openrouter" {openrouter_selected}>OpenRouter</option>
            <option value="openai" {openai_selected}>OpenAI</option>
          </select>
        </label>
        <label>API key
          <input name="api_key" type="password" placeholder="OpenRouter 或 OpenAI key；留空會保留既有 key">
        </label>
        <label>模型
          <input name="model" value="{escape_html(status.model)}" placeholder="OpenRouter 例：openai/gpt-4o-mini">
        </label>
        <label>Responses API endpoint
          <input name="base_url" value="{escape_html(status.base_url)}" placeholder="https://openrouter.ai/api/v1/responses">
        </label>
        <button type="submit">儲存翻譯設定</button>
      </form>
    </section>
    <section class="result">
      <div class="result-header">
        <h2>搜尋來源</h2>
        <span class="path-label">{escape_html(str(PATHS.sources))}</span>
      </div>
      <p>Kotobank 會固定優先查詢。下方可新增其他來源；新增後會自動建立或更新 sources.json。</p>
      <table>
        <thead><tr><th>名稱</th><th>URL 模板</th><th>狀態</th><th>操作</th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
      <form method="post" action="/settings/add-source" class="settings-form">
        <label>來源名稱
          <input name="name" placeholder="例：Weblio">
        </label>
        <label>URL 模板
          <input name="url_template" placeholder="https://www.weblio.jp/content/{{term}}">
        </label>
        <label class="checkbox">
          <input name="enabled" type="checkbox" checked> 啟用此來源
        </label>
        <button type="submit">新增來源</button>
      </form>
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
    server_version = "JapaneseDict/0.3"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.respond_html(render_page())
            return
        if parsed.path == "/settings":
            self.respond_html(render_settings())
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
        if parsed.path == "/lookup":
            self.handle_lookup()
            return
        if parsed.path == "/settings/add-source":
            self.handle_add_source()
            return
        if parsed.path == "/settings/toggle-source":
            self.handle_toggle_source()
            return
        if parsed.path == "/settings/translation":
            self.handle_translation_settings()
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def form_data(self) -> dict[str, list[str]]:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8", errors="replace")
        return parse_qs(body)

    def handle_lookup(self) -> None:
        form = self.form_data()
        term = form.get("term", [""])[0].strip()
        try:
            entry = lookup_all(term, providers_from_config(PATHS.sources))
            note = ""
            translator = OpenAICompatibleTranslator()
            if translator.enabled:
                entry = translator.translate_entry(entry)
                note = f"中文翻譯由 {translator.provider} 模型 {translator.model} 產生。"
            else:
                note = "尚未設定翻譯 API key，因此本次只保留中文欄位與日文摘要。請到設定頁啟用翻譯。"
            markdown = format_markdown(entry, translation_note=note)
            result_id = uuid.uuid4().hex
            RESULTS[result_id] = (filename_for_term(entry.term), markdown)
            self.respond_html(render_page(term=term, markdown=markdown, result_id=result_id))
        except (LookupError, TranslationError, json.JSONDecodeError) as exc:
            self.respond_html(render_page(term=term, error=str(exc)))

    def handle_add_source(self) -> None:
        form = self.form_data()
        name = form.get("name", [""])[0].strip()
        url_template = form.get("url_template", [""])[0].strip()
        enabled = "enabled" in form
        if not name or not url_template or "{term}" not in url_template:
            self.respond_html(render_settings(error="來源名稱與 URL 模板必填，且 URL 模板需包含 {term}。"))
            return
        add_source_config(PATHS.sources, name, url_template, enabled)
        self.respond_html(render_settings(message="已新增來源。下一次查詢會套用最新設定。"))

    def handle_toggle_source(self) -> None:
        form = self.form_data()
        try:
            index = int(form.get("index", ["-1"])[0])
            toggle_source_config(PATHS.sources, index)
            self.respond_html(render_settings(message="已切換來源狀態。"))
        except (ValueError, LookupError) as exc:
            self.respond_html(render_settings(error=str(exc)))

    def handle_translation_settings(self) -> None:
        form = self.form_data()
        provider = form.get("provider", ["openrouter"])[0].strip() or "openrouter"
        api_key = form.get("api_key", [""])[0]
        model = form.get("model", [default_model(provider)])[0].strip() or default_model(provider)
        base_url = form.get("base_url", [default_base_url(provider)])[0].strip() or default_base_url(provider)

        save_translation_settings(PATHS.env, provider, api_key, model, base_url)
        os.environ["TRANSLATION_PROVIDER"] = provider
        os.environ["TRANSLATION_MODEL"] = model
        os.environ["TRANSLATION_BASE_URL"] = base_url
        if api_key.strip():
            os.environ["TRANSLATION_API_KEY"] = api_key.strip()
        elif PATHS.env.exists():
            load_dotenv(PATHS.env)
        self.respond_html(render_settings(message="已儲存翻譯設定。下一次查詢會使用新的設定。"))

    def serve_static(self, path: str) -> None:
        relative = path.removeprefix("/static/").replace("/", "\\")
        target = (PATHS.static / relative).resolve()
        if PATHS.static.resolve() not in target.parents and target != PATHS.static.resolve():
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
