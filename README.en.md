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

Run in Docker (the container uses the default port 8000):

```bash
docker build -t duxing .
docker run -p 8000:8000 duxing
```

## 🤔 Why not just ask a general LLM

A general chat model can read a book and write a smooth summary. What duxing adds is the four things it cannot do:

1. **Every result can be traced back** — each point carries a verbatim quote; `tools.contains_quote` strips whitespace and punctuation before comparing and anything under six characters does not count. Rewritten or stitched quotes are dropped, and you are told how many. A chat model's summary reads well, but you cannot walk back into the book to find that sentence.
2. **Data stays local** — the full text, notes and Q&A records live in `data/duxing.db`. On the model path only the retrieved candidate passages are sent, never the whole book at once; offline, nothing leaves the machine.
3. **Works offline** — with no key the rule engine scores sentences on marker words, numbers and length, and the quotes are the sentences themselves, so nothing gets dropped. A general chat assistant stops when offline.
4. **Structured output** — `digest` gives point-and-quote pairs, `mindmap` gives a hierarchy, `ask` returns a tool trace plus a citation list, and `--json` feeds any of it into another program. A chat model gives prose you still have to split by hand.

## 🎯 Use cases

- **Finishing a chapter and wanting notes**: paste that chapter into `add`, run `digest 1 --save`, and points and sentences are stored side by side. Two weeks later, when all you remember is "it was good", `notes --search switching cost` brings back the sentences you picked.
- **Writing a paper or a report that needs exact quotations**: ask a specific question with `ask 1 "how does the author define switching cost"`. Every citation in the answer can be found in the source; when none can, you get an explicit warning instead of a plausible-sounding quote.
- **Getting the skeleton of a long report first**: import the text and run `mindmap`. Section headings like `一、二、三` are followed when present, paragraphs are split evenly when not, so you can see the structure before deciding which sections to read closely.

## 🗺 Roadmap

- **Note export**: write summaries, outlines and Q&A out as Markdown for Obsidian or a repo's `docs/`.
- **Paragraph numbers on citations**: quotes are verifiable today, but you still have to open the text to find where; adding paragraph indices makes long documents easier to navigate.
- **EPUB import**: unpack with `zipfile` and take the body text, instead of copy-pasting first.
- **Follow-up context within one book**: ask three related questions in a row and keep the previous tool results instead of re-searching each time.
- **Cross-book comparison**: put the same topic asked in two books side by side, citations included.

## ❓ FAQ

**Where do I get an API key?**
The project ships without one. It talks to DeepSeek (`https://api.deepseek.com`) by default: create a key in the console, put it in `.env` as `LLM_API_KEY`, or `export LLM_API_KEY=...`. Any OpenAI-compatible endpoint works (Zhipu, Qwen, a local vLLM) — change `LLM_BASE_URL` and `LLM_MODEL` together.

**Where are my books and notes stored, and is the whole book uploaded?**
By default in `data/duxing.db`, a single SQLite file, with `DUXING_DB` to relocate it. The full text and notes stay local; on the model path it receives the candidate passages retrieved for your question plus the necessary context, not the entire book.

**Does it work without a key?**
Yes. Offline mode extracts sentences with rules, and `digest`, `mindmap` and `ask` all return results with verbatim quotes. The difference is comprehension: the rules do not know synonyms, so an oddly phrased question may miss the most relevant sentence. Add a key when you need finer semantic judgement.

**How do I switch models?**
Three environment variables — `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` — or override per run with `--model` / `--base-url` / `--api-key`. No code changes.

**Why did I get three points instead of five or six?**
Because a quote that fails verification is dropped together with the point it supported, and the output reports how many were dropped. Fewer points beats a point whose sentence cannot be found in the source.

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
