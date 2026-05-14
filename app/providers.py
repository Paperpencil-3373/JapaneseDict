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
class SourceConfig:
    name: str
    url_template: str
    enabled: bool = True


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
        html_text = fetch_html(url, self.timeout_seconds)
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
        html_text = fetch_html(url, self.timeout_seconds)
        reading, sections = parse_generic_sections(html_text, self.name)
        return DictionaryEntry(
            term=normalized,
            reading=reading,
            sections=sections,
            sources=[SourceReference(name=self.name, url=url)],
            generated_at=datetime.now(timezone.utc),
        )


def fetch_html(url: str, timeout_seconds: int) -> str:
    request = Request(
        url,
        headers={
            "User-Agent": "JapaneseDict/0.2 (+local dictionary research tool)",
            "Accept-Language": "ja,en;q=0.8,zh-TW;q=0.6",
        },
    )
    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            body = response.read()
            charset = response.headers.get_content_charset() or "utf-8"
            return body.decode(charset, errors="replace")
    except HTTPError as exc:
        if exc.code == 404:
            raise LookupError(f"來源找不到頁面：{url}") from exc
        raise LookupError(f"來源回應錯誤：HTTP {exc.code}") from exc
    except URLError as exc:
        raise LookupError(f"無法連線到來源：{exc.reason}") from exc
    except TimeoutError as exc:
        raise LookupError("連線到來源逾時，請稍後再試。") from exc


def default_source_configs() -> list[SourceConfig]:
    return [
        SourceConfig(name="Weblio", url_template="https://www.weblio.jp/content/{term}", enabled=False),
    ]


def load_source_configs(config_path: Path) -> list[SourceConfig]:
    if not config_path.exists():
        save_source_configs(config_path, default_source_configs())
        return default_source_configs()

    data = json.loads(config_path.read_text(encoding="utf-8"))
    configs: list[SourceConfig] = []
    for item in data.get("sources", []):
        configs.append(
            SourceConfig(
                name=str(item.get("name", "")).strip(),
                url_template=str(item.get("url_template", "")).strip(),
                enabled=bool(item.get("enabled", True)),
            )
        )
    return [config for config in configs if config.name and config.url_template]


def save_source_configs(config_path: Path, configs: list[SourceConfig]) -> None:
    data = {
        "sources": [
            {"name": config.name, "enabled": config.enabled, "url_template": config.url_template}
            for config in configs
        ]
    }
    config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def add_source_config(config_path: Path, name: str, url_template: str, enabled: bool) -> None:
    configs = load_source_configs(config_path)
    configs.append(SourceConfig(name=name.strip(), url_template=url_template.strip(), enabled=enabled))
    save_source_configs(config_path, configs)


def toggle_source_config(config_path: Path, index: int) -> None:
    configs = load_source_configs(config_path)
    if index < 0 or index >= len(configs):
        raise LookupError("找不到指定的來源設定。")
    target = configs[index]
    configs[index] = SourceConfig(target.name, target.url_template, not target.enabled)
    save_source_configs(config_path, configs)


def providers_from_config(config_path: Path) -> list[SourceProvider]:
    providers: list[SourceProvider] = [KotobankProvider()]
    for config in load_source_configs(config_path):
        if config.enabled:
            providers.append(ConfiguredWebProvider(name=config.name, url_template=config.url_template))
    return providers


def lookup_all(term: str, providers: list[SourceProvider]) -> DictionaryEntry:
    errors: list[str] = []
    entries: list[DictionaryEntry] = []
    for provider in providers:
        try:
            entries.append(provider.lookup(term))
        except LookupError as exc:
            errors.append(f"{provider.name}: {exc}")

    if not entries:
        raise LookupError("；".join(errors) if errors else "沒有可用來源。")

    first = entries[0]
    for entry in entries[1:]:
        first.sections.extend(entry.sections)
        first.sources.extend(entry.sources)
        if not first.reading and entry.reading:
            first.reading = entry.reading
    return first
