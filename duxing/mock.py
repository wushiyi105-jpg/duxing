"""离线规则兜底:没配 key 时用确定性规则给出可用的结果。

规则只做「抽句子、按标记排序」这类能算准的事,不假装懂内容;
所以离线笔记一定比模型版短,这一点在 README 里写明了。
"""

from __future__ import annotations

import re

from . import tools

MARKERS = ("因此", "所以", "关键", "核心", "本质", "意味着", "真正", "结论", "要点")
STOP = set("的 了 是 在 和 与 也 就 都 而 并 吗 呢 吧 啊 一下 请问".split())


def _score(sentence: str) -> float:
    s = 0.0
    if any(m in sentence for m in MARKERS):
        s += 2
    if re.search(r"\d", sentence):
        s += 1
    if 20 <= len(sentence) <= 90:
        s += 1
    return s


def _best_sentences(text: str, k: int = 5) -> list[dict]:
    """按标记打分挑句子,返回原文句子(quote 可直接回查)。"""
    scored = []
    for pidx, para in enumerate(tools.split_paragraphs(text), 1):
        for sent in tools.split_sentences(para):
            if len(sent) < 12:
                continue
            scored.append((_score(sent), pidx, sent))
    scored.sort(key=lambda x: (-x[0], x[1]))
    picked = []
    for _, pidx, sent in scored[:k]:
        picked.append({"point": sent, "quote": sent, "para": pidx})
    return picked


def digest(book: dict) -> dict:
    text = book["content"]
    points = _best_sentences(text, 5)
    st = tools.stats(text)
    lines = [f"《{book['title']}》共 {st['chars']} 字、{st['paragraphs']} 段。"]
    for i, p in enumerate(points, 1):
        lines.append(f"{i}. {p['point']}")
    return {
        "title": book["title"],
        "points": points,
        "note": "\n".join(lines),
        "stats": st,
        "offline": True,
    }


def mindmap(book: dict) -> dict:
    text = book["content"]
    paras = tools.split_paragraphs(text)
    heads = tools.outline(text)
    sections = []
    if heads:
        idxs = []
        for h in heads:
            for j, para in enumerate(paras):
                if para == h["title"]:
                    idxs.append(j)
                    break
        for k, j in enumerate(idxs):
            end = idxs[k + 1] if k + 1 < len(idxs) else len(paras)
            body = paras[j + 1 : end]
            points = [tools.split_sentences(p)[0] for p in body[:4] if p]
            sections.append({"title": paras[j], "points": points})
    if not sections:
        n = 3 if len(paras) >= 3 else 1
        size = max(1, (len(paras) + n - 1) // n)
        for i in range(n):
            chunk = paras[i * size : (i + 1) * size]
            if not chunk:
                continue
            sections.append(
                {"title": f"第 {i + 1} 部分", "points": [tools.split_sentences(p)[0] for p in chunk]}
            )
    return {"title": book["title"], "sections": sections, "offline": True}


def _keywords(question: str, text: str) -> list[str]:
    """从问题里挑出原文确实存在的词:按 4→3→2 字滑窗,命中原文即收,跳过重叠。"""
    q = re.sub(r"[^\u4e00-\u9fff]", "", question or "")
    found: list[str] = []
    taken = [False] * len(q)
    for n in (4, 3, 2):
        for i in range(len(q) - n + 1):
            if any(taken[i : i + n]):
                continue
            w = q[i : i + n]
            if w in STOP or w in ("什么", "怎么", "为什么", "如何", "意思", "一下"):
                continue
            if w in text:
                found.append(w)
                for j in range(i, i + n):
                    taken[j] = True
    return found[:6]


def ask(book: dict, question: str) -> dict:
    text = book["content"]
    hits = []
    for kw in _keywords(question, text):
        for h in tools.search(text, kw, limit=2):
            if h not in hits:
                hits.append(h)
    if not hits:
        return {
            "answer": "原文里没有出现这个问题涉及的说法,离线模式无法推断。换成原文用词再问一次,或配 key 让模型读全文。",
            "quotes": [],
            "offline": True,
        }
    quotes = []
    lines = []
    for h in hits[:3]:
        sent = tools.split_sentences(h["text"])[0]
        quotes.append({"quote": sent, "para": h["index"]})
        lines.append(f"第 {h['index']} 段:{sent}")
    return {"answer": "原文相关处:\n" + "\n".join(lines), "quotes": quotes, "offline": True}
