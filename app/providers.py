from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .models import DictionaryEntry, SourceReference
from .parser import parse_generic_sections, parse_kotobank_sections


class LookupError(Exception):
    """Raised when a source cannot return a usable dictionary result."""


class SourceProvider(Protocol):
    name: str

    def lookup(self, term: str) -> DictionaryEntry:
        ...


@dataclass(frozen=True)
class KotobankProvider:
    name: str = "Kotobank"
    base_url: str = "https://kotobank.jp/word"
    timeout_seconds: int = 15

    def lookup(self, term: str) -> DictionaryEntry:
        normalized = term.strip()
        if not normalized:
            raise LookupError("請輸入要查詢的日文詞彙。")

        url = f"{self.base_url}/{quote(normalized)}"
        request = Request(
            url,
            headers={
                "User-Agent": "JapaneseDict/0.1 (+local dictionary research tool)",
                "Accept-Language": "ja,en;q=0.8,zh-TW;q=0.6",
            },
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                body = response.read()
                charset = response.headers.get_content_charset() or "utf-8"
                html_text = body.decode(charset, errors="replace")
        except HTTPError as exc:
            if exc.code == 404:
                raise LookupError(f"Kotobank 找不到「{normalized}」。") from exc
            raise LookupError(f"Kotobank 回應錯誤：HTTP {exc.code}") from exc
        except URLError as exc:
            raise LookupError(f"無法連線到 Kotobank：{exc.reason}") from exc
        except TimeoutError as exc:
            raise LookupError("連線到 Kotobank 逾時，請稍後再試。") from exc

        reading, sections = parse_kotobank_sections(html_text)
        return DictionaryEntry(
            term=normalized,
            reading=reading,
            sections=sections,
            sources=[SourceReference(name=self.name, url=url)],
            generated_at=datetime.now(timezone.utc),
        )


@dataclass(frozen=True)
class ConfiguredWebProvider:
    name: str
    url_template: str
    timeout_seconds: int = 15

    def lookup(self, term: str) -> DictionaryEntry:
        normalized = term.strip()
        if not normalized:
            raise LookupError("請輸入要查詢的日文詞彙。")
        url = self.url_template.format(term=quote(normalized), raw_term=normalized)
        request = Request(
            url,
            headers={
                "User-Agent": "JapaneseDict/0.1 (+local dictionary research tool)",
                "Accept-Language": "ja,en;q=0.8,zh-TW;q=0.6",
            },
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                body = response.read()
                charset = response.headers.get_content_charset() or "utf-8"
                html_text = body.decode(charset, errors="replace")
        except (HTTPError, URLError, TimeoutError) as exc:
            raise LookupError(f"{self.name} 查詢失敗：{exc}") from exc

        reading, sections = parse_generic_sections(html_text, self.name)
        return DictionaryEntry(
            term=normalized,
            reading=reading,
            sections=sections,
            sources=[SourceReference(name=self.name, url=url)],
            generated_at=datetime.now(timezone.utc),
        )


def load_configured_providers(config_path: Path) -> list[SourceProvider]:
    if not config_path.exists():
        return []
    data = json.loads(config_path.read_text(encoding="utf-8"))
    providers: list[SourceProvider] = []
    for item in data.get("sources", []):
        if not item.get("enabled", True):
            continue
        name = str(item["name"])
        url_template = str(item["url_template"])
        providers.append(ConfiguredWebProvider(name=name, url_template=url_template))
    return providers


def lookup_all(term: str, providers: list[SourceProvider]) -> DictionaryEntry:
    errors: list[str] = []
    entries: list[DictionaryEntry] = []
    for provider in providers:
        try:
            entries.append(provider.lookup(term))
        except LookupError as exc:
            errors.append(str(exc))

    if not entries:
        raise LookupError("；".join(errors) if errors else "沒有可用來源。")

    first = entries[0]
    for entry in entries[1:]:
        first.sections.extend(entry.sections)
        first.sources.extend(entry.sources)
        if not first.reading and entry.reading:
            first.reading = entry.reading
    return first
