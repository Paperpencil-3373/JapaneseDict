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


def save_env_settings(path: Path, api_key: str, model: str) -> None:
    lines = [
        "# Local JapaneseDict settings. Do not commit this file.",
        f"OPENAI_MODEL={model.strip() or 'gpt-5-mini'}",
    ]
    if api_key.strip():
        lines.append(f"OPENAI_API_KEY={api_key.strip()}")
    elif path.exists():
        current = path.read_text(encoding="utf-8")
        for line in current.splitlines():
            if line.startswith("OPENAI_API_KEY="):
                lines.append(line)
                break
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
