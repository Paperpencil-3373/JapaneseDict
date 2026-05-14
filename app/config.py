from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppPaths:
    root: Path
    static: Path
    sources: Path
    env: Path


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return

    import os

    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def env_value(path: Path, key: str) -> str:
    if not path.exists():
        return ""
    prefix = f"{key}="
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(prefix):
            return line.removeprefix(prefix).strip().strip('"').strip("'")
    return ""


def save_translation_settings(path: Path, provider: str, api_key: str, model: str, base_url: str) -> None:
    provider = provider.strip() or "openrouter"
    model = model.strip() or default_model(provider)
    base_url = base_url.strip() or default_base_url(provider)

    existing_key = env_value(path, "TRANSLATION_API_KEY") or env_value(path, "OPENAI_API_KEY")
    key_to_save = api_key.strip() or existing_key

    lines = [
        "# Local JapaneseDict settings. Do not commit this file.",
        f"TRANSLATION_PROVIDER={provider}",
        f"TRANSLATION_MODEL={model}",
        f"TRANSLATION_BASE_URL={base_url}",
    ]
    if key_to_save:
        lines.append(f"TRANSLATION_API_KEY={key_to_save}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def default_base_url(provider: str) -> str:
    if provider == "openrouter":
        return "https://openrouter.ai/api/v1/responses"
    return "https://api.openai.com/v1/responses"


def default_model(provider: str) -> str:
    if provider == "openrouter":
        return "openai/gpt-4o-mini"
    return "gpt-5-mini"
