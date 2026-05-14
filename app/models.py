from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class SourceReference:
    name: str
    url: str


@dataclass
class DictionarySection:
    title: str
    source_name: str
    definitions: list[str] = field(default_factory=list)
    examples: list[str] = field(default_factory=list)
    zh_definitions: list[str] = field(default_factory=list)
    zh_examples: list[str] = field(default_factory=list)


@dataclass
class DictionaryEntry:
    term: str
    reading: str | None
    sections: list[DictionarySection]
    sources: list[SourceReference]
    generated_at: datetime

    @property
    def has_content(self) -> bool:
        return any(section.definitions or section.examples for section in self.sections)
