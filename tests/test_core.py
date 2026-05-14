from datetime import datetime, timezone
from unittest import TestCase, main

from app.formatter import filename_for_term, format_markdown
from app.models import DictionaryEntry, DictionarySection, SourceReference
from app.parser import parse_kotobank_sections


class ParserTests(TestCase):
    def test_parse_kotobank_like_sections(self) -> None:
        html = """
        <html><body>
          <h1>言葉（読み）ことば</h1>
          <h2>デジタル大辞泉 「言葉」の意味・読み・例文・類語</h2>
          <p>人が声に出して言ったり文字に書いて表したりする、意味のある表現。</p>
          <p>「美しい言葉を使う」</p>
          <p>出典 小学館</p>
        </body></html>
        """
        reading, sections = parse_kotobank_sections(html)

        self.assertEqual(reading, "ことば")
        self.assertEqual(len(sections), 1)
        self.assertIn("意味のある表現", sections[0].definitions[0])
        self.assertIn("美しい言葉", sections[0].examples[0])


class FormatterTests(TestCase):
    def test_format_markdown_includes_source(self) -> None:
        entry = DictionaryEntry(
            term="言葉",
            reading="ことば",
            sections=[
                DictionarySection(
                    title="デジタル大辞泉 「言葉」の意味",
                    source_name="デジタル大辞泉",
                    definitions=["人が意味を伝えるために用いる表現。"],
                )
            ],
            sources=[SourceReference(name="Kotobank", url="https://kotobank.jp/word/test")],
            generated_at=datetime(2026, 5, 14, tzinfo=timezone.utc),
        )

        markdown = format_markdown(entry)

        self.assertIn("# 言葉", markdown)
        self.assertIn("讀音: ことば", markdown)
        self.assertIn("中文解釋", markdown)
        self.assertIn("[Kotobank](https://kotobank.jp/word/test)", markdown)

    def test_filename_for_term(self) -> None:
        self.assertEqual(filename_for_term("言葉"), "言葉.md")
        self.assertEqual(filename_for_term("   "), "japanese-dict.md")


if __name__ == "__main__":
    main()

