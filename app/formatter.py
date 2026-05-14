from __future__ import annotations

from datetime import timezone

from .models import DictionaryEntry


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
        for index, section in enumerate(entry.sections, start=1):
            if not section.definitions and not section.examples:
                continue
            lines.extend(
                [
                    f"### {index}. {section.title}",
                    "",
                    f"- 來源辭典: {section.source_name}",
                    "",
                ]
            )

            for definition_index, definition in enumerate(section.definitions, start=1):
                zh = _translated_or_missing(section.zh_definitions, definition_index)
                lines.extend(
                    [
                        f"**中文解釋 {definition_index}**",
                        "",
                        zh,
                        "",
                        "**日文參考摘要**",
                        "",
                        f"> {clean_line(definition)}",
                        "",
                    ]
                )

            if section.examples:
                lines.extend(["**例句/補充**", ""])
                for example_index, example in enumerate(section.examples, start=1):
                    zh_example = _translated_or_missing(section.zh_examples, example_index)
                    lines.append(f"- 中文: {zh_example}")
                    lines.append(f"  日文: {clean_line(example)}")
                lines.append("")

    lines.extend(["## 來源", ""])
    for source in entry.sources:
        lines.append(f"- [{source.name}]({source.url})")
    lines.append("")
    lines.append("> 本文件由 JapaneseDict 依來源內容摘要、翻譯、整理與排版產生，未完整轉載來源頁面。")
    lines.append("")
    return "\n".join(lines)


def _translated_or_missing(values: list[str], index: int) -> str:
    if index <= len(values) and values[index - 1].strip():
        return clean_line(values[index - 1])
    return "尚未產生中文翻譯。請到設定頁填入 OpenAI API key 後重新查詢。"


def filename_for_term(term: str) -> str:
    safe = "".join(ch for ch in term.strip() if ch.isalnum() or ch in ("-", "_"))
    return f"{safe or 'japanese-dict'}.md"
