"""纯函数文本层 + 工具注册表。

分工:这里只做能算准的事——切段、切句、关键词定位、引用回查,
不做任何理解。理解与生成在 agent.py 里交给模型。
"""

from __future__ import annotations

import json
import re

# 段落:按空行或单换行切,去掉只有一个标题符号的行
_SPLIT = re.compile(r"\n\s*\n|\n")


def split_paragraphs(text: str) -> list[str]:
    """把正文切成段落,丢掉空白段。"""
    parts = [p.strip() for p in _SPLIT.split(text or "")]
    return [p for p in parts if p]


def split_sentences(para: str) -> list[str]:
    """按中文句号/问号/叹号/分号切句,保留句子内容。"""
    out = []
    buf = ""
    for ch in para:
        buf += ch
        if ch in "。！？；!?;":
            if buf.strip():
                out.append(buf.strip())
            buf = ""
    if buf.strip():
        out.append(buf.strip())
    return out


def normalize(text: str) -> str:
    """比对用归一化:去掉所有空白与常见全角标点。"""
    return re.sub(r"[\s\u3000，。、；：！？,.;:!?\"'“”‘’（）()【】\[\]—…·]", "", text or "")


def contains_quote(source: str, quote: str) -> bool:
    """引用是否真的出现在原文里(忽略空白与标点)。"""
    q = normalize(quote)
    if len(q) < 6:
        return False
    return q in normalize(source)


def search(text: str, keyword: str, limit: int = 5) -> list[dict]:
    """关键词命中的段落,返回段号与原文(段号从 1 起,和模型看到的编号一致)。"""
    kw = (keyword or "").strip()
    if not kw:
        return []
    hits = []
    for idx, para in enumerate(split_paragraphs(text), 1):
        if kw in para:
            hits.append({"index": idx, "text": para})
        if len(hits) >= limit:
            break
    return hits


def search_fuzzy(text: str, keyword: str, limit: int = 5) -> list[dict]:
    """字面搜不到时的退一步:把关键词切成二字片段,按命中片段数给人排个序。

    只在原文里找片段,不做同义词联想——目的只是让模型看到「可能相关的段落」,
    不是替它判断相关性。
    """
    q = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", keyword or "")
    grams = [q[i : i + 2] for i in range(len(q) - 1)] or ([q] if q else [])
    scored = []
    for idx, para in enumerate(split_paragraphs(text), 1):
        hit = [g for g in grams if g in para]
        if hit:
            scored.append((len(hit), idx, para, hit))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [{"index": i, "text": p, "matched": h} for _, i, p, h in scored[:limit]]


def outline(text: str) -> list[dict]:
    """抽出小节标题:以「第X章」「一、」「1.」这类编号开头的短行。"""
    pat = re.compile(r"^(第[一二三四五六七八九十百]+[章节]|[一二三四五六七八九十]+、|\d+[.、)])\s*\S")
    out = []
    for para in split_paragraphs(text):
        if len(para) <= 40 and pat.match(para):
            out.append({"title": para, "index": len(out) + 1})
    return out


def stats(text: str) -> dict:
    paras = split_paragraphs(text)
    return {
        "chars": len(text or ""),
        "paragraphs": len(paras),
        "sentences": sum(len(split_sentences(p)) for p in paras),
    }


# ---------------------------------------------------------------------------
# 工具注册表(ReAct 用)
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "name": "search_book",
        "desc": "在本书正文里搜关键词,返回命中的段号与原文。",
        "args": {"keyword": "要搜的词"},
    },
    {
        "name": "get_passage",
        "desc": "按段号取一段原文(段号从 1 起)。",
        "args": {"index": "段号,整数"},
    },
    {
        "name": "save_note",
        "desc": "把一条笔记存进库。",
        "args": {"kind": "summary/mindmap/qa 之一", "content": "笔记正文"},
    },
    {
        "name": "outline",
        "desc": "列出全书小节标题,用于搭大纲。",
        "args": {},
    },
]


def tool_list_text() -> str:
    """给模型看的工具清单(紧凑一行一个)。"""
    lines = []
    for t in TOOLS:
        args = ", ".join(f"{k}" for k in t["args"]) or "无"
        lines.append(f"- {t['name']}({args}):{t['desc']}")
    return "\n".join(lines)


def execute(name: str, args: dict, db, book_id: int) -> dict:
    """执行一次工具调用,返回可 JSON 序列化的结果。"""
    book = db.get_book(book_id)
    if not book:
        return {"error": "书不存在"}
    text = book["content"]
    if name == "search_book":
        kw = str(args.get("keyword", ""))
        hits = search(text, kw)
        if hits:
            return {"hits": hits}
        return {"hits": [], "fuzzy": search_fuzzy(text, kw), "note": "字面没命中,以下是片段相近的段落"}
    if name == "get_passage":
        paras = split_paragraphs(text)
        try:
            idx = int(args.get("index", 0))
        except (TypeError, ValueError):
            return {"error": "段号必须是整数"}
        if not 1 <= idx <= len(paras):
            return {"error": f"段号超出范围(共 {len(paras)} 段)"}
        return {"index": idx, "text": paras[idx - 1]}
    if name == "save_note":
        content = str(args.get("content", "")).strip()
        if not content:
            return {"error": "笔记内容为空"}
        nid = db.add_note(book_id, str(args.get("kind", "qa")), content)
        return {"saved": True, "note_id": nid}
    if name == "outline":
        return {"outline": outline(text)}
    return {"error": f"未知工具: {name}"}


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)
