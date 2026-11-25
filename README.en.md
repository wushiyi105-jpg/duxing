# duxing (Read & Walk)

[![test](https://github.com/wushiyi105-jpg/duxing/workflows/test/badge.svg)](https://github.com/wushiyi105-jpg/duxing/actions)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![codecov](https://codecov.io/gh/wushiyi105-jpg/duxing/branch/main/graph/badge.svg)](https://codecov.io/gh/wushiyi105-jpg/duxing)

![usage](assets/demo.gif)

Paste a book's text in, get back key points with their sources, notes and a mind-map outline.

I have an old problem with reading: after closing a book all I remember is "it was good". The details, the actual sentences, are gone. Most note tools want me to copy things myself, and AI summarisers like to invent claims the book never made. So I built duxing: it does exactly one thing — **pick from the source text and always tell you which sentence it picked**.

## Features

- **Key points with sources**: 3–6 points, each tied to a 30–80 character verbatim quote. Quotes the model rewrote or stitched together are dropped, and the output tells you how many were dropped.
- **Mind-map outline**: uses `一、二、三` style section headings when they exist, otherwise splits paragraphs evenly; empty nodes ("introduction"/"conclusion") are filtered out.
- **Ask by topic**: a ReAct loop — `search_book` first, falling back to nearby passages when the literal search misses, then `get_passage` for the full paragraph, then `finish`. Every citation must be verifiable; if none is, you get an explicit warning.
- **Notes that stay**: summaries, outlines and Q&A can all be saved, searchable by book, kind and keyword.
- **Offline mode**: with no API key it switches to a built-in rule engine (marker words + numbers + length scoring). `--mock` forces it. The rule engine cites the source too — it does not invent.
- **Two entry points**: CLI for batch work, web page for quick paste. Standard library only, nothing to install.

## Quick start

```bash
git clone https://github.com/wushiyi105-jpg/duxing.git
cd duxing
python -m duxing --version
```

Works without a key, straight into offline mode:

```bash
python -m duxing add book.txt --title 注意力的额度 --author shiyi
python -m duxing digest 1
python -m duxing ask 1 "切换成本是什么意思"
```

To connect a model, copy the config:

```bash
cp .env.example .env
# fill in LLM_API_KEY; defaults to https://api.deepseek.com and model deepseek-flash
```

Any OpenAI-compatible endpoint works (Zhipu, Qwen, a local vLLM):

```bash
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4 LLM_MODEL=glm-4.6 python -m duxing digest 1
```

Web entry point:

```bash
python -m duxing web --port 8765
# open http://127.0.0.1:8765
```

## Command reference

| Command | What it does |
| --- | --- |
| `add <file> --title <title>` | Import text; `-` reads from stdin |
| `list` | List stored books |
| `show <book>` | Overview, first 300 characters, note count |
| `digest <book> [--save]` | Key points plus an overall note |
| `mindmap <book> [--save]` | Mind-map outline |
| `ask <book> <question...> [--save]` | Topic Q&A with citations and tool trace |
| `notes [--book] [--kind] [--search]` | Query notes |
| `rm <book>` | Delete a book (notes go with it) |
| `stats` | Library stats |
| `web [--host] [--port]` | Start the web UI |

Global switches: `--mock` forces offline, `--json` prints JSON, `--model` / `--base-url` / `--api-key` override config for one run, `--db` points at another database. Switches work before or after the subcommand.

`<book>` accepts either an id or a title.

## How it works

```mermaid
flowchart TD
    CLI["cli.py<br/>argparse subcommands"] --> AGENT
    WEB["web.py<br/>ThreadingHTTPServer + single page"] --> AGENT
    AGENT["agent.py<br/>model path / offline fallback"] -->|with key| LLM["llm.py<br/>urllib to /chat/completions"]
    AGENT -->|no key or --mock| MOCK["mock.py<br/>marker-word and number scoring"]
    AGENT -->|ReAct tools| TOOLS["tools.py<br/>paragraphs/sentences/search/quote check"]
    TOOLS --> DB["db.py<br/>sqlite3 + threading.Lock"]
    MOCK --> TOOLS
    LLM -->|JSON| AGENT
    AGENT -->|points/outline/answers| CLI
```

Three decisions worth explaining:

1. **Quote verification is a hard gate.** `tools.contains_quote` strips whitespace and punctuation from both source and quote before comparing; anything under 6 normalised characters is not a citation. A quote that fails is dropped with the point it supported — fewer points beats unverifiable points.
2. **The ReAct search takes one step back.** When the literal search misses, `search_fuzzy` cuts the keyword into two-character fragments and ranks paragraphs by how many fragments hit. It only finds fragments; relevance is still the model's call.
3. **Offline is not a crippled fallback.** The rule engine scores sentences on marker words (therefore/so/key/core/essence/means/conclusion), numbers and length, then takes the top ones — quotes are the sentences themselves, so nothing gets dropped.

Storage is a single SQLite file with `check_same_thread=False` plus a `threading.Lock` for serialisation, so the threaded web server cannot corrupt it. Default path `data/duxing.db`, overridable with `DUXING_DB`.

## Layout

```
duxing/
├── duxing/
│   ├── __init__.py      # version and blurb
│   ├── __main__.py      # python -m duxing
│   ├── llm.py           # OpenAI-compatible HTTP client + .env loader
│   ├── db.py            # SQLite persistence (thread-safe)
│   ├── tools.py         # pure text layer + tool registry
│   ├── mock.py          # offline rule engine
│   ├── agent.py         # orchestration: model path, fallback, quote checks
│   ├── cli.py           # command-line entry
│   └── web.py           # web UI
├── data/book-sample.json # built-in sample text
├── tests/test_duxing.py # offline unit tests
├── assets/demo.gif      # usage animation
├── .github/workflows/test.yml
├── pyproject.toml
├── README.md / README.en.md
└── CHANGELOG.md / SECURITY.md / CODE_OF_CONDUCT.md / CONTRIBUTING.md
```

## Author

shiyi · GitHub [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · wushiyi105@gmail.com

MIT License, Copyright (c) 2026 wushiyi105-jpg
