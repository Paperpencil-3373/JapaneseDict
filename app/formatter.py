from __future__ import annotations

from dataclasses import dataclass
from datetime import timezone

from .models import DictionaryEntry, DictionarySection


GRAMMAR_TERMS = (
    "名詞",
    "動詞",
    "自動詞",
    "他動詞",
    "形容詞",
    "形容動詞",
    "副詞",
    "助詞",
    "助動詞",
    "連体詞",
    "接続詞",
    "感動詞",
    "接頭語",
    "接尾語",
    "五段",
    "上一段",
    "下一段",
    "サ変",
    "カ変",
    "活用",
)


@dataclass(frozen=True)
class DefinitionPair:
    source_section: DictionarySection
    japanese: str
    chinese: str


def clean_line(value: str) -> str:
    return " ".join(value.split())


def format_markdown(entry: DictionaryEntry, translation_note: str = "") -> str:
    reading = entry.reading or "未取得"
    generated = entry.generated_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = [
        f"# {entry.term}",
        "",
        f"- 讀音: {reading}",
        f"- 生成時間: {generated}",
        "",
        "## 日中字典整理",
        "",
    ]

    if translation_note:
        lines.extend([f"> {translation_note}", ""])

    if not entry.has_content:
        lines.extend(["目前沒有取得足夠的詞條內容。請嘗試更常用的日文表記，或稍後再查詢。", ""])
    else:
        lines.extend(_format_grammar_info(entry.sections))
        lines.extend(_format_definition_pairs(entry.sections))
        lines.extend(_format_examples(entry.sections))

    lines.extend(["## 來源", ""])
    for source in entry.sources:
        lines.append(f"- [{source.name}]({source.url})")
    lines.append("")
    lines.append("> 本文件由 JapaneseDict 依來源內容摘要、翻譯、整理與排版產生，未完整轉載來源頁面。")
    lines.append("")
    return "\n".join(lines)


def _format_grammar_info(sections: list[DictionarySection]) -> list[str]:
    grammar_items: list[tuple[DictionarySection, str]] = []
    for section in sections:
        for definition in section.definitions:
            if is_grammar_summary(definition):
                grammar_items.append((section, definition))

    if not grammar_items:
        return []

    lines = ["### 語法資訊", ""]
    seen: set[str] = set()
    for section, item in grammar_items:
        cleaned = clean_line(item)
        if cleaned in seen:
            continue
        seen.add(cleaned)
        lines.append(f"- {cleaned}（來源：{section.source_name}）")
    lines.append("")
    return lines


def _format_definition_pairs(sections: list[DictionarySection]) -> list[str]:
    pairs: list[DefinitionPair] = []
    for section in sections:
        semantic_definitions = [definition for definition in section.definitions if not is_grammar_summary(definition)]
        for index, definition in enumerate(semantic_definitions, start=1):
            pairs.append(
                DefinitionPair(
                    source_section=section,
                    japanese=definition,
                    chinese=_translated_or_missing(section.zh_definitions, index),
                )
            )

    lines: list[str] = []
    for index, pair in enumerate(pairs, start=1):
        lines.extend(
            [
                f"### 解釋 {index}",
                "",
                f"- 來源辭典: {pair.source_section.source_name}",
                f"- 中文: {pair.chinese}",
                f"- 日文: {clean_line(pair.japanese)}",
                "",
            ]
        )
    return lines


def _format_examples(sections: list[DictionarySection]) -> list[str]:
    example_rows: list[tuple[str, str]] = []
    for section in sections:
        for index, example in enumerate(section.examples, start=1):
            example_rows.append((_translated_or_missing(section.zh_examples, index), example))

    if not example_rows:
        return []

    lines = ["### 例句/補充", ""]
    for index, (chinese, japanese) in enumerate(example_rows, start=1):
        lines.append(f"{index}. 中文: {chinese}")
        lines.append(f"   日文: {clean_line(japanese)}")
    lines.append("")
    return lines


def is_grammar_summary(value: str) -> bool:
    text = clean_line(value)
    if not text:
        return False
    if len(text) > 80:
        return False
    bracketed = (
        text.startswith("〔")
        or text.startswith("［")
        or text.startswith("[")
        or text.startswith("〘")
        or text.startswith("【")
    )
    return bracketed and any(term in text for term in GRAMMAR_TERMS)


def _translated_or_missing(values: list[str], index: int) -> str:
    if index <= len(values) and values[index - 1].strip():
        return clean_line(values[index - 1])
    return "尚未產生中文翻譯。請到設定頁填入翻譯 API key 後重新查詢。"


def filename_for_term(term: str) -> str:
    safe = "".join(ch for ch in term.strip() if ch.isalnum() or ch in ("-", "_"))
    return f"{safe or 'japanese-dict'}.md"
