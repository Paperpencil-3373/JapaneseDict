from __future__ import annotations

import html
import re
from html.parser import HTMLParser

from .models import DictionarySection


_SPACE_RE = re.compile(r"\s+")
_NOISE_PATTERNS = (
    "Sponserd by",
    "Sponsored by",
    "広告",
    "PR",
)
_MAX_TEXT_LENGTH = 260


def normalize_text(value: str) -> str:
    return _SPACE_RE.sub(" ", html.unescape(value)).strip()


def is_noise(value: str) -> bool:
    text = normalize_text(value)
    if not text:
        return True
    return any(pattern in text for pattern in _NOISE_PATTERNS)


def shorten(value: str, limit: int = _MAX_TEXT_LENGTH) -> str:
    text = normalize_text(value)
    if len(text) <= limit:
        return text
    return f"{text[:limit].rstrip()}..."


class TextBlockParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str, str]] = []
        self._stack: list[str] = []
        self._buffer: list[str] = []
        self._current_tag: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._stack.append(tag)
        if tag in {"h1", "h2", "h3", "h4", "p", "li", "dt", "dd"}:
            self._flush()
            self._current_tag = tag

    def handle_endtag(self, tag: str) -> None:
        if tag in {"h1", "h2", "h3", "h4", "p", "li", "dt", "dd"}:
            self._flush()
            self._current_tag = None
        if self._stack:
            self._stack.pop()

    def handle_data(self, data: str) -> None:
        if self._current_tag:
            self._buffer.append(data)

    def close(self) -> None:
        super().close()
        self._flush()

    def _flush(self) -> None:
        if not self._current_tag or not self._buffer:
            self._buffer.clear()
            return
        text = normalize_text("".join(self._buffer))
        self._buffer.clear()
        if text:
            self.blocks.append((self._current_tag, text))


def extract_reading(term: str, blocks: list[tuple[str, str]]) -> str | None:
    title_candidates = [text for tag, text in blocks if tag == "h1"]
    for text in title_candidates:
        match = re.search(r"（読み）([^（）」]+)", text)
        if match:
            return normalize_text(match.group(1))
        match = re.search(r"\(([^()]+)\)", text)
        if match and match.group(1) != term:
            return normalize_text(match.group(1))
    return None


def parse_kotobank_sections(html_text: str) -> tuple[str | None, list[DictionarySection]]:
    parser = TextBlockParser()
    parser.feed(html_text)
    parser.close()

    reading = extract_reading("", parser.blocks)
    sections: list[DictionarySection] = []
    current: DictionarySection | None = None

    for tag, text in parser.blocks:
        if tag in {"h2", "h3"} and ("の解説" in text or "の意味" in text or "とは" in text):
            source_name = text.split("「", 1)[0].strip() or "Kotobank"
            current = DictionarySection(title=text, source_name=source_name)
            sections.append(current)
            continue

        if current is None:
            continue

        if text.startswith("出典") or text in {"情報", "凡例"} or is_noise(text):
            continue
        if len(text) < 8:
            continue
        if tag in {"p", "dd", "li"}:
            if "「" in text and "」" in text:
                current.examples.append(shorten(text))
            else:
                current.definitions.append(shorten(text))

    compacted: list[DictionarySection] = []
    for section in sections:
        section.definitions = section.definitions[:4]
        section.examples = section.examples[:3]
        if section.definitions or section.examples:
            compacted.append(section)
    return reading, compacted[:6]


def parse_generic_sections(html_text: str, source_name: str) -> tuple[str | None, list[DictionarySection]]:
    parser = TextBlockParser()
    parser.feed(html_text)
    parser.close()
    reading = extract_reading("", parser.blocks)
    title = next((text for tag, text in parser.blocks if tag in {"h1", "h2"}), source_name)
    section = DictionarySection(title=title, source_name=source_name)
    for tag, text in parser.blocks:
        if tag not in {"p", "dd", "li"} or is_noise(text) or text.startswith("出典"):
            continue
        if len(text) < 12:
            continue
        if "「" in text and "」" in text:
            section.examples.append(shorten(text))
        else:
            section.definitions.append(shorten(text))
        if len(section.definitions) >= 4 and len(section.examples) >= 2:
            break
    return reading, [section] if section.definitions or section.examples else []
