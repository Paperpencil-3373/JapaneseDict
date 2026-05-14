import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main

from app.config import default_base_url, default_model, save_translation_settings
from app.formatter import filename_for_term, format_markdown
from app.models import DictionaryEntry, DictionarySection, SourceReference
from app.parser import parse_kotobank_sections
from app.providers import add_source_config, load_source_configs, toggle_source_config
from app.translator import OpenAICompatibleTranslator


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
    def test_format_markdown_uses_translated_chinese(self) -> None:
        entry = DictionaryEntry(
            term="言葉",
            reading="ことば",
            sections=[
                DictionarySection(
                    title="デジタル大辞泉 「言葉」の意味",
                    source_name="デジタル大辞泉",
                    definitions=["人が意味を伝えるために用いる表現。"],
                    zh_definitions=["人類用來傳達意義的表達方式。"],
                )
            ],
            sources=[SourceReference(name="Kotobank", url="https://kotobank.jp/word/test")],
            generated_at=datetime(2026, 5, 14, tzinfo=timezone.utc),
        )

        markdown = format_markdown(entry)

        self.assertIn("# 言葉", markdown)
        self.assertIn("讀音: ことば", markdown)
        self.assertIn("人類用來傳達意義的表達方式。", markdown)
        self.assertIn("[Kotobank](https://kotobank.jp/word/test)", markdown)

    def test_filename_for_term(self) -> None:
        self.assertEqual(filename_for_term("言葉"), "言葉.md")
        self.assertEqual(filename_for_term("   "), "japanese-dict.md")


class SourceConfigTests(TestCase):
    def test_add_and_toggle_source_config(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sources.json"
            add_source_config(path, "Weblio", "https://www.weblio.jp/content/{term}", True)
            configs = load_source_configs(path)

            self.assertEqual(configs[-1].name, "Weblio")
            self.assertTrue(configs[-1].enabled)

            toggle_source_config(path, len(configs) - 1)
            self.assertFalse(load_source_configs(path)[-1].enabled)


class TranslationConfigTests(TestCase):
    def test_openrouter_defaults(self) -> None:
        self.assertEqual(default_base_url("openrouter"), "https://openrouter.ai/api/v1/responses")
        self.assertEqual(default_model("openrouter"), "openai/gpt-4o-mini")

    def test_save_translation_settings(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            save_translation_settings(
                path,
                provider="openrouter",
                api_key="sk-or-test",
                model="openai/gpt-4o-mini",
                base_url="https://openrouter.ai/api/v1/responses",
            )

            content = path.read_text(encoding="utf-8")
            self.assertIn("TRANSLATION_PROVIDER=openrouter", content)
            self.assertIn("TRANSLATION_API_KEY=sk-or-test", content)

    def test_openrouter_headers(self) -> None:
        translator = OpenAICompatibleTranslator(
            provider="openrouter",
            api_key="sk-or-test",
            model="openai/gpt-4o-mini",
            base_url="https://openrouter.ai/api/v1/responses",
        )

        headers = translator._headers()

        self.assertEqual(headers["Authorization"], "Bearer sk-or-test")
        self.assertEqual(headers["HTTP-Referer"], "http://127.0.0.1:8000")
        self.assertEqual(headers["X-Title"], "JapaneseDict")


if __name__ == "__main__":
    main()
