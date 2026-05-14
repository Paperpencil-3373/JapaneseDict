from __future__ import annotations

import json
import os
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .models import DictionaryEntry


class TranslationError(Exception):
    """Raised when a translation provider cannot produce Chinese output."""


@dataclass(frozen=True)
class TranslationStatus:
    enabled: bool
    provider: str
    model: str
    message: str


def translation_status() -> TranslationStatus:
    model = os.environ.get("OPENAI_MODEL", "gpt-5-mini")
    if os.environ.get("OPENAI_API_KEY"):
        return TranslationStatus(True, "OpenAI Responses API", model, "已啟用")
    return TranslationStatus(False, "OpenAI Responses API", model, "未設定 OPENAI_API_KEY")


class OpenAITranslator:
    def __init__(self, api_key: str | None = None, model: str | None = None, timeout_seconds: int = 45) -> None:
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.model = model or os.environ.get("OPENAI_MODEL", "gpt-5-mini")
        self.timeout_seconds = timeout_seconds

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def translate_entry(self, entry: DictionaryEntry) -> DictionaryEntry:
        if not self.enabled or not entry.has_content:
            return entry

        request = Request(
            "https://api.openai.com/v1/responses",
            data=json.dumps(self._build_payload(entry)).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise TranslationError(f"OpenAI 翻譯失敗：HTTP {exc.code} {detail[:240]}") from exc
        except (URLError, TimeoutError) as exc:
            raise TranslationError(f"OpenAI 翻譯連線失敗：{exc}") from exc

        text = _extract_output_text(data)
        if not text:
            raise TranslationError("OpenAI 沒有回傳可用翻譯。")

        translated = json.loads(text)
        for section, translated_section in zip(entry.sections, translated.get("sections", [])):
            section.zh_definitions = [
                str(item).strip() for item in translated_section.get("definitions", []) if str(item).strip()
            ]
            section.zh_examples = [
                str(item).strip() for item in translated_section.get("examples", []) if str(item).strip()
            ]
        return entry

    def _build_payload(self, entry: DictionaryEntry) -> dict[str, object]:
        sections = []
        for section in entry.sections[:6]:
            sections.append(
                {
                    "title": section.title,
                    "source": section.source_name,
                    "definitions": section.definitions[:4],
                    "examples": section.examples[:3],
                }
            )

        return {
            "model": self.model,
            "instructions": (
                "你是日中辭典編輯。請把日文詞典資料改寫成自然、精確的繁體中文。"
                "不要逐字硬翻；保留必要語法資訊。只輸出 JSON，不要 Markdown。"
            ),
            "input": (
                "請翻譯以下日文詞條資料。輸出格式必須是："
                "{\"sections\":[{\"definitions\":[...],\"examples\":[...]}]}。"
                f"\n詞條：{entry.term}\n讀音：{entry.reading or ''}\n資料："
                + json.dumps(sections, ensure_ascii=False)
            ),
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "japanese_dict_translation",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "sections": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "additionalProperties": False,
                                    "properties": {
                                        "definitions": {"type": "array", "items": {"type": "string"}},
                                        "examples": {"type": "array", "items": {"type": "string"}},
                                    },
                                    "required": ["definitions", "examples"],
                                },
                            }
                        },
                        "required": ["sections"],
                    },
                }
            },
        }


def _extract_output_text(data: dict[str, object]) -> str:
    if isinstance(data.get("output_text"), str):
        return str(data["output_text"])

    chunks: list[str] = []
    for item in data.get("output", []):
        if not isinstance(item, dict):
            continue
        for content in item.get("content", []):
            if isinstance(content, dict) and content.get("type") in {"output_text", "text"}:
                chunks.append(str(content.get("text", "")))
    return "".join(chunks).strip()
