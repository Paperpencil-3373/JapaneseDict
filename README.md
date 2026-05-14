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
- OpenAI-powered Japanese-to-Traditional-Chinese translation when an API key is configured.
- Markdown preview and download.
- Source attribution with links.
- Custom source configuration through the Settings page or `sources.json`.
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

Open `http://127.0.0.1:8000/settings` and add sources from the UI. The app
creates `sources.json` automatically. You can also edit it manually. Available
placeholders:

- `{term}`: URL-encoded lookup term
- `{raw_term}`: original lookup term

Kotobank always runs first. Custom sources use a generic HTML parser, so quality
depends on the target page structure.

## Translation

Open `http://127.0.0.1:8000/settings` and save an OpenAI API key. The app stores
local settings in `.env`, which is ignored by git. Without a key, Markdown still
shows the source summaries, but Chinese translation fields will explain that
translation is not enabled.
