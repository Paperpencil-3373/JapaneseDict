# JapaneseDict

JapaneseDict is a local-first Japanese-to-Chinese dictionary generator.

The current version accepts one Japanese term, searches Kotobank, rewrites the
available entry data into a Traditional Chinese dictionary-style Markdown
document, and provides a download button from a local web interface.

## Quick Start

```powershell
python -m app.server
```

Then open:

```text
http://127.0.0.1:8000
```

## Features

- Local web interface in Traditional Chinese.
- Kotobank-first lookup.
- Markdown preview and download.
- Source attribution with links.
- Optional custom source configuration through `sources.json`.
- Standard-library implementation; no Python package installation required.

## Project Layout

```text
app/
  server.py       Local web server and routes
  providers.py    Source provider contract and Kotobank provider
  parser.py       Kotobank HTML extraction
  formatter.py    Dictionary Markdown formatting
  models.py       Shared data structures
  static/style.css
tests/
  test_core.py    Standard-library unit tests
```

## Notes

This project summarizes and reformats source content instead of mirroring full
third-party pages. Generated Markdown includes source names and URLs.

## Custom Sources

Copy `sources.example.json` to `sources.json`, enable a source, and adjust its
URL template. Available placeholders:

- `{term}`: URL-encoded lookup term
- `{raw_term}`: original lookup term

Kotobank always runs first. Custom sources use a generic HTML parser, so quality
depends on the target page structure.
