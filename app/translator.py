from __future__ import annotations

import json
import os
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .config import default_base_url, default_model
from .formatter import is_grammar_summary
from .models import DictionaryEntry


class TranslationError(Exception):
    """Raised when a translation provider cannot produce Chinese output."""


@dataclass(frozen=True)
class TranslationStatus:
    enabled: bool
    provider: str
    model: str
    base_url: str
    message: str


def current_provider() -> str:
    return os.environ.get("TRANSLATION_PROVIDER", "openrouter").strip() or "openrouter"


def current_model() -> str:
    provider = current_provider()
    return os.environ.get("TRANSLATION_MODEL") or os.environ.get("OPENAI_MODEL") or default_model(provider)


def current_base_url() -> str:
    provider = current_provider()
    return os.environ.get("TRANSLATION_BASE_URL") or default_base_url(provider)


def current_api_key() -> str:
    return os.environ.get("TRANSLATION_API_KEY") or os.environ.get("OPENAI_API_KEY", "")


def translation_status() -> TranslationStatus:
    provider = current_provider()
    model = current_model()
    base_url = current_base_url()
    if current_api_key():
        return TranslationStatus(True, provider, model, base_url, "已啟用")
    return TranslationStatus(False, provider, model, base_url, "未設定翻譯 API key")


class OpenAICompatibleTranslator:
    def __init__(
        self,
        api_key: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        timeout_seconds: int = 45,
    ) -> None:
        self.provider = provider or current_provider()
        self.api_key = api_key or current_api_key()
        self.model = model or current_model()
        self.base_url = base_url or current_base_url()
        self.timeout_seconds = timeout_seconds

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def translate_entry(self, entry: DictionaryEntry) -> DictionaryEntry:
        if not self.enabled or not entry.has_content:
            return entry

        request = Request(
            self.base_url,
            data=json.dumps(self._build_payload(entry)).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise TranslationError(f"{self.provider} 翻譯失敗：HTTP {exc.code} {detail[:240]}") from exc
        except (URLError, TimeoutError) as exc:
            raise TranslationError(f"{self.provider} 翻譯連線失敗：{exc}") from exc

        text = _extract_output_text(data)
        if not text:
            raise TranslationError(f"{self.provider} 沒有回傳可用翻譯。")

        translated = json.loads(text)
        for section, translated_section in zip(entry.sections, translated.get("sections", [])):
            section.zh_definitions = [
                str(item).strip() for item in translated_section.get("definitions", []) if str(item).strip()
            ]
            section.zh_examples = [
                str(item).strip() for item in translated_section.get("examples", []) if str(item).strip()
            ]
        return entry

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        if self.provider == "openrouter":
            headers["HTTP-Referer"] = "http://127.0.0.1:8000"
            headers["X-Title"] = "JapaneseDict"
        return headers

    def _build_payload(self, entry: DictionaryEntry) -> dict[str, object]:
        sections = []
        for section in entry.sections[:6]:
            semantic_definitions = [
                definition for definition in section.definitions[:4] if not is_grammar_summary(definition)
            ]
            sections.append(
                {
                    "title": section.title,
                    "source": section.source_name,
                    "definitions": semantic_definitions,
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


OpenAITranslator = OpenAICompatibleTranslator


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
