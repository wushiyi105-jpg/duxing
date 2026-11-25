# 读行 duxing

[![test](https://github.com/wushiyi105-jpg/duxing/workflows/test/badge.svg)](https://github.com/wushiyi105-jpg/duxing/actions)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![codecov](https://codecov.io/gh/wushiyi105-jpg/duxing/branch/main/graph/badge.svg)](https://codecov.io/gh/wushiyi105-jpg/duxing)

![示例](assets/demo.gif)

把一本书的正文丢进去,拿回带原文出处的观点、笔记和思维导图大纲。

我读书有个老毛病:合上书之后能记住的只有"这本书挺好的",具体好在哪、原话怎么说的,全忘了。市面上的笔记工具大多让我自己抄,AI 摘要工具又喜欢替我总结出一堆书里根本没写的话。所以做了读行:它只做一件事——**从原文里挑,并且每一条都告诉你挑的是哪一句**。

## 功能特性

- **带出处的核心观点**:提炼 3~6 条观点,每条附一句 30~80 字的原文原句。模型改写过的、拼接过的引文一律丢,并在输出里告诉你丢了几条。
- **思维导图大纲**:有「一、二、三」这类小节就按小节走,没有就按段落均分,空壳节点(引言/结语)会被过滤。
- **按主题问答**:走 ReAct 多步——先 `search_book` 搜原文,搜不到会退一步给片段相近的段落,再 `get_passage` 取整段,最后 `finish` 作答。回答里的每个引用都要能回查,查不到就明确告警。
- **笔记可存可查**:摘要、大纲、问答都能落库,支持按书名、类型、关键词检索。
- **离线模式**:没有 API key 时自动切到内置规则引擎(标记词 + 数字 + 长度打分抽句),`--mock` 可以强制离线。规则引擎一样给原文引用,不会瞎编。
- **双入口**:命令行做批处理,网页做随手粘贴。都是纯标准库,不需要装任何东西就能跑。

## 快速开始

```bash
git clone https://github.com/wushiyi105-jpg/duxing.git
cd duxing
python -m duxing --version
```

不配 key 也能用,直接进离线模式:

```bash
python -m duxing add book.txt --title 注意力的额度 --author shiyi
python -m duxing digest 1
python -m duxing ask 1 "切换成本是什么意思"
```

想接模型,复制一份配置:

```bash
cp .env.example .env
# 填 LLM_API_KEY,默认连 https://api.deepseek.com,默认模型 deepseek-flash
```

也支持任意 OpenAI 兼容端点(智谱、通义、本地 vLLM 都行):

```bash
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4 LLM_MODEL=glm-4.6 python -m duxing digest 1
```

网页入口:

```bash
python -m duxing web --port 8765
# 浏览器打开 http://127.0.0.1:8765
```

Docker 运行(容器内用默认端口 8000):

```bash
docker build -t duxing .
docker run -p 8000:8000 duxing
```

## 🤔 为什么不用通用大模型直接问

通用对话模型能读完一本书然后写一段漂亮的总结,但读行补的是它做不到的四件事:

1. **结果可回查** —— 每条观点后面挂一句原文,`tools.contains_quote` 去掉空白和标点再比对,不足 6 个字的不算引用;模型改写过的、拼接过的引文直接丢,还会告诉你丢了几条。通用模型给你的总结读着顺,但你没法回到书里确认那句话在哪。
2. **数据留在本地** —— 书全文、笔记、问答记录存在 `data/duxing.db`。走模型时按需发送检索到的候选段落,不把整本书一次性推上去;离线时一个字都不出本机。
3. **离线可用** —— 没 key 时规则引擎按标记词、数字、句长打分抽句,引用就是原句本身,反而不会出现引文被丢的情况。通用对话离线就停。
4. **结构化输出** —— `digest` 给你「观点 + 引文」的配对,`mindmap` 给你层级大纲,`ask` 带工具轨迹和引用清单,`--json` 可直接入库或喂给别的程序;通用对话是一段散文,拿去做笔记还得手动切。

## 🎯 适用场景

- **读完一章就要留下笔记**:把这一章的正文粘进 `add`,再 `digest 1 --save`,观点和原句成对存进笔记库;过两周只记得「这本书不错」时,用 `notes --search 切换成本` 把当时挑的原句翻出来。
- **写论文、做汇报要引原话**:用 `ask 1 "作者怎么定义切换成本"` 问具体问题,回答里的每一条引用都能在原文里搜到,查不到会明确告警,不用怕引错句子。
- **拿到一份长报告先看骨架**:正文导入后 `mindmap`,有「一、二、三」小节就按小节走,没有就按段落均分,先看清楚结构再决定哪几节细读。

## 🗺 Roadmap

- **笔记导出**:把摘要、大纲、问答导成 Markdown,直接贴进 Obsidian 或仓库的 `docs/`。
- **引用定位到段落序号**:现在能回查句子,但要点开原文才知道在第几段;补上段落编号,长文里更好找。
- **EPUB 导入**:`zipfile` 解包取正文,省得先手动复制粘贴。
- **同一本书的追问上下文**:连着问三个相关问题,保留上一轮的工具结果,而不是每次重新检索。
- **多书对照**:同一个主题在两本书里各问了什么,并排看两边的引用。

## ❓ FAQ

**API key 从哪来?**
项目不带 key。默认连 DeepSeek(`https://api.deepseek.com`),去开放平台注册拿 key 后填进 `.env` 的 `LLM_API_KEY`,或 `export LLM_API_KEY=...`。任何 OpenAI 兼容端点都行(智谱、通义、本地 vLLM),`LLM_BASE_URL` 和 `LLM_MODEL` 一起改。

**数据和书稿存在哪?会不会整本书上传?**
默认 `data/duxing.db` 单个 SQLite 文件,`DUXING_DB` 可改路径。书全文和笔记都在本机;走模型时发给它的是按问题检索出来的候选段落和必要上下文,不是整本正文。

**没有 key 能不能用?**
能。离线模式用规则抽句,`digest`、`mindmap`、`ask` 都有结果,引用都是原句。差别在理解力:规则不认识同义说法,问得偏了可能抽不到最相关的那句;需要更细的语义判断时再配 key。

**怎么换模型?**
`LLM_BASE_URL`、`LLM_MODEL`、`LLM_API_KEY` 三个环境变量,或在命令上加 `--model` / `--base-url` / `--api-key` 临时覆盖,不用改代码。

**为什么观点只有三条,不是五六条?**
因为引文没通过回查就被丢了,连带它支撑的观点一起丢,输出里会写明丢了几条。宁可少一条,也不留一条在原文里搜不到的「观点」。

## 命令参考

| 命令 | 作用 |
| --- | --- |
| `add <file> --title <书名>` | 导入正文,`-` 表示从 stdin 读 |
| `list` | 列出已入库的书 |
| `show <书>` | 概况、前 300 字、笔记条数 |
| `digest <书> [--save]` | 核心观点 + 整体笔记 |
| `mindmap <书> [--save]` | 思维导图大纲 |
| `ask <书> <问题...> [--save]` | 按主题问答,带引用与工具轨迹 |
| `notes [--book] [--kind] [--search]` | 查笔记 |
| `rm <书>` | 删书(连带删笔记) |
| `stats` | 库统计 |
| `web [--host] [--port]` | 启动 Web UI |

全局开关:`--mock` 强制离线、`--json` 输出 JSON、`--model` / `--base-url` / `--api-key` 临时覆盖配置、`--db` 指定数据库。开关放在子命令前后都可以。

`<书>` 可以写 id,也可以写书名。

## 工作原理

```mermaid
flowchart TD
    CLI["cli.py<br/>argparse 子命令"] --> AGENT
    WEB["web.py<br/>ThreadingHTTPServer + 单页"] --> AGENT
    AGENT["agent.py<br/>模型主路径 / 离线回退"] -->|有 key| LLM["llm.py<br/>urllib 直连 /chat/completions"]
    AGENT -->|无 key 或 --mock| MOCK["mock.py<br/>标记词与数字打分抽句"]
    AGENT -->|ReAct 工具| TOOLS["tools.py<br/>切段/切句/搜段/引用回查"]
    TOOLS --> DB["db.py<br/>sqlite3 + threading.Lock"]
    MOCK --> TOOLS
    LLM -->|JSON| AGENT
    AGENT -->|观点/大纲/问答| CLI
```

三处设计上的取舍:

1. **引文回查是硬门槛**。`tools.contains_quote` 把原文和引文都去掉空白与标点再比对,归一化后不足 6 字的不算引用。模型给的 quote 过不了这一关就整条丢弃——宁可少一条观点,也不留一条没法回查的。
2. **ReAct 的搜索会退一步**。字面搜不到时,`search_fuzzy` 把关键词切成二字片段,按命中片段数排序返回候选段落。它只找片段,不做同义联想,相关性判断仍留给模型。
3. **离线不是降级成残废**。规则引擎用标记词(因此/所以/关键/核心/本质/意味着/结论/要点)、数字、句子长度三项打分,挑分高的句子,引用直接就是原句——离线模式下反而没有引文被丢的问题。

数据库是单文件 SQLite,`check_same_thread=False` 加一把 `threading.Lock` 串行化,Web 多线程下不会崩。默认落在 `data/duxing.db`,可用 `DUXING_DB` 环境变量改。

## 目录结构

```
duxing/
├── duxing/
│   ├── __init__.py      # 版本与简介
│   ├── __main__.py      # python -m duxing
│   ├── llm.py           # OpenAI 兼容 HTTP 客户端 + .env 加载
│   ├── db.py            # SQLite 持久层(线程安全)
│   ├── tools.py         # 纯函数文本层 + 工具注册表
│   ├── mock.py          # 离线规则引擎
│   ├── agent.py         # 编排:模型主路径 + 回退 + 引文核验
│   ├── cli.py           # 命令行入口
│   └── web.py           # Web UI
├── data/book-sample.json # 内置示例正文
├── tests/test_duxing.py # 离线单测
├── assets/demo.gif      # 使用示例动图
├── .github/workflows/test.yml
├── pyproject.toml
├── README.md / README.en.md
└── CHANGELOG.md / SECURITY.md / CODE_OF_CONDUCT.md / CONTRIBUTING.md
```

## 作者

shiyi · GitHub [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · wushiyi105@gmail.com

MIT License,Copyright (c) 2026 wushiyi105-jpg
