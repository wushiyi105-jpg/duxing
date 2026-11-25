"""核心编排:模型主路径 + 离线回退。

三条主能力:
  digest  —— 提炼核心观点,每条都要带原文引用
  mindmap —— 生成三级大纲
  ask     —— 按主题提问,走 ReAct 多步:先搜原文,再作答

一条硬规则:模型给出的每条观点、每个回答,都必须附一句能在原文里
查到的 quote。查不到就丢掉,并在问题清单里记一笔——不是修,是丢。
"""

from __future__ import annotations

from . import llm, mock, tools
from .llm import LLMError

MAX_STEPS = 14

DIGEST_SYSTEM = """你在做读书笔记。只依据用户给的正文,不许补充常识或书外信息。
输出 JSON:
{"points":[{"point":"一条核心观点,一句话","quote":"支撑这句的原文原句,原样抄,30~80 字"}],"note":"一段 150 字以内的整体笔记"}
要求:
- points 3~6 条,按重要性排,不要复述目录。
- quote 必须从正文逐字抄,不许改写、不许拼接两处。
- note 讲这本书在回答什么问题、结论是什么,不要空话。"""

MINDMAP_SYSTEM = """你在给一本书搭大纲。只依据正文结构与内容。
输出 JSON:
{"sections":[{"title":"一级标题","points":["二级要点 1","二级要点 2"]}]}
要求:
- 2~6 个一级标题,标题用原文的小节名或你能概括出的主题名。
- 每个一级标题下 2~4 个要点,一句话一个。
- 不要输出"引言/结语"这类空壳节点。"""

ASK_SYSTEM = """你在帮读者就一本书提问,只能依据原文回答。
可用工具:
__TOOLS__

每一步只输出一个 JSON(不要解释、不要代码块):
{"thought":"一句思路","tool":"search_book","args":{"keyword":"要搜的词"}}

信息够了就收尾:
{"thought":"可以回答了","tool":"finish","args":{"answer":"回答正文","quotes":[{"quote":"原文原句","para":段号}]}}

规则:
- 引用必须从工具返回的原文里逐字抄,不许改写或拼接。
- 原文没写到的就直说没写到,不要用常识补。
- keyword 尽量用原文里出现过的连续词;搜不到可以换词,但别超过两步。
- thought 里不要出现引号,也不要把 JSON 套进 JSON,一步一个对象。
- 最多 8 步,别反复搜同一个词。"""


# ---------------------------------------------------------------------------
# 共用
# ---------------------------------------------------------------------------
def _use_model(config: dict | None, force_mock: bool) -> bool:
    if force_mock:
        return False
    cfg = {**llm.default_config(), **(config or {})}
    return bool(cfg.get("api_key"))


def _cfg(config: dict | None) -> dict:
    return {**llm.default_config(), **(config or {})}


def _chat(messages, config, temperature=0.2, max_tokens=2048) -> str:
    return llm.chat(messages, config=_cfg(config), temperature=temperature, max_tokens=max_tokens)


def verify_points(points: list[dict], text: str) -> tuple[list[dict], list[str]]:
    """逐条回查 quote。返回(通过的条目, 被丢弃的原因)。"""
    kept, dropped = [], []
    for p in points:
        quote = str(p.get("quote", ""))
        if tools.contains_quote(text, quote):
            kept.append(p)
        else:
            dropped.append(f"引文查不到:{quote[:30]}")
    return kept, dropped


def compose_note(title: str, points: list[dict]) -> str:
    lines = [f"《{title}》"]
    for i, p in enumerate(points, 1):
        lines.append(f"{i}. {p.get('point', '')}")
        if p.get("quote"):
            lines.append(f"   原文:{p['quote']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# digest
# ---------------------------------------------------------------------------
def digest(book: dict, config: dict | None = None, force_mock: bool = False) -> dict:
    if not _use_model(config, force_mock):
        return mock.digest(book)
    text = book["content"]
    raw = _chat([
        {"role": "system", "content": DIGEST_SYSTEM},
        {"role": "user", "content": f"书名:{book['title']}\n\n正文:\n{text}"},
    ], config, max_tokens=2500)
    data = llm.extract_json(raw)
    points, dropped = verify_points(data.get("points", []), text)
    return {
        "title": book["title"],
        "points": points,
        "note": data.get("note") or compose_note(book["title"], points),
        "dropped": dropped,
        "stats": tools.stats(text),
        "offline": False,
    }


# ---------------------------------------------------------------------------
# mindmap
# ---------------------------------------------------------------------------
def mindmap(book: dict, config: dict | None = None, force_mock: bool = False) -> dict:
    if not _use_model(config, force_mock):
        return mock.mindmap(book)
    text = book["content"]
    heads = tools.outline(text)
    hint = "原文小节:" + "、".join(h["title"] for h in heads) if heads else "原文没有显式小节标题"
    raw = _chat([
        {"role": "system", "content": MINDMAP_SYSTEM},
        {"role": "user", "content": f"书名:{book['title']}\n{hint}\n\n正文:\n{text}"},
    ], config, max_tokens=2000)
    data = llm.extract_json(raw)
    sections = []
    for s in data.get("sections", []):
        title = str(s.get("title", "")).strip()
        if not title:
            continue
        sections.append({"title": title, "points": [str(p) for p in s.get("points", []) if str(p).strip()]})
    return {"title": book["title"], "sections": sections, "offline": False}


# ---------------------------------------------------------------------------
# ask(ReAct)
# ---------------------------------------------------------------------------
def ask(book: dict, question: str, config: dict | None = None, db=None, force_mock: bool = False) -> dict:
    if not _use_model(config, force_mock):
        return mock.ask(book, question)

    text = book["content"]
    system = ASK_SYSTEM.replace("__TOOLS__", tools.tool_list_text())
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": f"书名:{book['title']}\n问题:{question}"},
    ]
    trace = []
    bad = 0
    for _ in range(MAX_STEPS):
        raw = _chat(messages, config, max_tokens=1200)
        try:
            act = llm.extract_json(raw)
        except LLMError:
            bad += 1
            if bad >= 2:
                return {
                    "answer": raw,
                    "quotes": [],
                    "trace": trace,
                    "offline": False,
                    "warning": "模型连续两次没按格式回答,以上是原始输出",
                }
            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content": "上面不是合法 JSON。只输出一个 JSON 对象,thought 里不要用引号。"})
            continue
        tool = str(act.get("tool") or "")
        args = act.get("args") or {}
        if tool in ("finish", "") or not tool:
            answer = str(args.get("answer") or act.get("answer") or "").strip()
            quotes = []
            for q in args.get("quotes", []) or []:
                quote = str(q.get("quote", "")) if isinstance(q, dict) else str(q)
                if tools.contains_quote(text, quote):
                    quotes.append({"quote": quote, "para": q.get("para") if isinstance(q, dict) else None})
            if not quotes:
                return {
                    "answer": answer,
                    "quotes": [],
                    "trace": trace,
                    "offline": False,
                    "warning": "回答没有可回查的引文,建议核对原文",
                }
            return {"answer": answer, "quotes": quotes, "trace": trace, "offline": False}
        result = tools.execute(tool, args, db, book["id"])
        trace.append({"tool": tool, "args": args, "result": result})
        messages.append({"role": "assistant", "content": raw})
        messages.append({"role": "user", "content": f"工具 {tool} 返回:" + tools.dump(result)})
    return {"answer": "步数用尽,没有收尾", "quotes": [], "trace": trace, "offline": False}
