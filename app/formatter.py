from __future__ import annotations

from datetime import timezone

from .models import DictionaryEntry


def _clean_line(value: str) -> str:
    return " ".join(value.split())


def _zh_summary(japanese_text: str) -> str:
    text = _clean_line(japanese_text)
    if not text:
        return ""
    return f"此義項表示：{text}"


def format_markdown(entry: DictionaryEntry) -> str:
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

    if not entry.has_content:
        lines.extend(
            [
                "目前沒有取得足夠的詞條內容。請嘗試更常用的日文表記，或稍後再查詢。",
                "",
            ]
        )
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
                lines.extend(
                    [
                        f"**中文解釋 {definition_index}**",
                        "",
                        _zh_summary(definition),
                        "",
                        "**日文參考摘要**",
                        "",
                        f"> {_clean_line(definition)}",
                        "",
                    ]
                )
            if section.examples:
                lines.append("**例句/補充**")
                lines.append("")
                for example in section.examples:
                    lines.append(f"- {_clean_line(example)}")
                lines.append("")

    lines.extend(["## 來源", ""])
    for source in entry.sources:
        lines.append(f"- [{source.name}]({source.url})")
    lines.append("")
    lines.append("> 本文件由 JapaneseDict 依來源內容摘要、整理與排版產生，未完整轉載來源頁面。")
    lines.append("")
    return "\n".join(lines)


def filename_for_term(term: str) -> str:
    safe = "".join(ch for ch in term.strip() if ch.isalnum() or ch in ("-", "_"))
    return f"{safe or 'japanese-dict'}.md"

