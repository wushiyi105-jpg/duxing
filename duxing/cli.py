"""命令行入口:python -m duxing <命令> [选项]。"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__, agent, llm, tools
from . import db as dbmod
from .llm import LLMError

MOCK_BANNER = (
    "⚠️  当前为离线模式(未配置 LLM_API_KEY),结果由内置规则生成。\n"
    "   在 .env 填入 LLM_API_KEY 后,提炼与问答由大模型完成。\n"
)


def _read_input(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    with open(path, encoding="utf-8") as f:
        return f.read()


def render_book(b: dict) -> str:
    return f"[{b['id']}] {b['title']}  {b.get('author') or '佚名'}  {b['chars']} 字  {b['created_at']}"


def render_digest(r: dict) -> str:
    head = f"📖 {r['title']}  ·  {r['stats']['chars']} 字 / {r['stats']['paragraphs']} 段"
    if r.get("offline"):
        head += "  ·  离线模式"
    lines = [head, ""]
    for i, p in enumerate(r.get("points", []), 1):
        lines.append(f"{i}. {p.get('point', '')}")
        if p.get("quote"):
            lines.append(f"   原文:{p['quote']}")
    if r.get("dropped"):
        lines.append(f"   ! 丢弃 {len(r['dropped'])} 条引文对不上原文的观点")
    lines += ["", "笔记:", r.get("note", "")]
    return "\n".join(lines)


def render_mindmap(r: dict) -> str:
    lines = [f"🗺  {r['title']} 大纲"]
    for s in r.get("sections", []):
        lines.append(f"· {s['title']}")
        for p in s.get("points", []):
            lines.append(f"    - {p}")
    return "\n".join(lines)


def render_ask(r: dict) -> str:
    lines = [r.get("answer", ""), ""]
    for q in r.get("quotes", []):
        para = f"第 {q['para']} 段" if q.get("para") else "原文"
        lines.append(f"  引用({para}):{q['quote']}")
    if r.get("warning"):
        lines.append(f"  ! {r['warning']}")
    if r.get("trace"):
        lines.append("  工具轨迹:" + " → ".join(t["tool"] for t in r["trace"]))
    return "\n".join(lines)


def _db(args) -> dbmod.Database:
    return dbmod.Database(getattr(args, "db", None))


def cmd_add(args):
    db = _db(args)
    content = _read_input(args.file)
    if not content.strip():
        print("❌ 正文为空", file=sys.stderr)
        sys.exit(1)
    title = args.title or (args.file.rsplit("/", 1)[-1].rsplit(".", 1)[0] if args.file != "-" else "未命名")
    bid = db.add_book(title, content, args.author or "", args.source or "")
    st = tools.stats(content)
    print(f"✅ 已入库 [{bid}] {title}  {st['chars']} 字 / {st['paragraphs']} 段")


def cmd_list(args):
    books = _db(args).list_books()
    if not books:
        print("书库是空的,先 `duxing add <文件> --title 书名`。")
        return
    for b in books:
        print(render_book(b))


def cmd_show(args):
    db = _db(args)
    book = db.get_book(args.key)
    if not book:
        print(f"❌ 未找到: {args.key}", file=sys.stderr)
        sys.exit(1)
    st = tools.stats(book["content"])
    print(render_book(book))
    print(f"段落 {st['paragraphs']} · 句子 {st['sentences']}")
    heads = tools.outline(book["content"])
    if heads:
        print("小节:" + "、".join(h["title"] for h in heads))
    print("\n" + book["content"][:300] + ("…" if len(book["content"]) > 300 else ""))
    notes = db.list_notes(book["id"])
    if notes:
        print(f"\n已有笔记 {len(notes)} 条(duxing notes --book {book['id']} 查看)")


def cmd_digest(args):
    db = _db(args)
    book = db.get_book(args.key)
    if not book:
        print(f"❌ 未找到: {args.key}", file=sys.stderr)
        sys.exit(1)
    r = agent.digest(book, config=llm.config_from_args(args), force_mock=args.mock)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(render_digest(r))
    if args.save:
        nid = db.add_note(book["id"], "summary", r.get("note", ""))
        print(f"\n✅ 笔记已存 #{nid}")


def cmd_mindmap(args):
    db = _db(args)
    book = db.get_book(args.key)
    if not book:
        print(f"❌ 未找到: {args.key}", file=sys.stderr)
        sys.exit(1)
    r = agent.mindmap(book, config=llm.config_from_args(args), force_mock=args.mock)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(render_mindmap(r))
    if args.save:
        lines = []
        for s in r.get("sections", []):
            lines.append(s["title"])
            lines += [f"  - {p}" for p in s.get("points", [])]
        nid = db.add_note(book["id"], "mindmap", "\n".join(lines))
        print(f"\n✅ 大纲已存 #{nid}")


def cmd_ask(args):
    db = _db(args)
    book = db.get_book(args.key)
    if not book:
        print(f"❌ 未找到: {args.key}", file=sys.stderr)
        sys.exit(1)
    question = " ".join(args.question)
    r = agent.ask(book, question, config=llm.config_from_args(args), db=db, force_mock=args.mock)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(render_ask(r))
    if args.save:
        nid = db.add_note(book["id"], "qa", f"问:{question}\n答:{r.get('answer', '')}", question)
        print(f"\n✅ 问答已存 #{nid}")


def cmd_notes(args):
    db = _db(args)
    if args.search:
        rows = db.search_notes(args.search)
    else:
        rows = db.list_notes(args.book, args.kind)
    if not rows:
        print("没有笔记。")
        return
    for n in rows:
        head = f"[{n['id']}] {n['title']}  ·  {n['kind']}  ·  {n['created_at']}"
        print(head)
        print("   " + (n["content"] or "").replace("\n", "\n   ")[:400])


def cmd_rm(args):
    db = _db(args)
    print("✅ 已删除(连带笔记)" if db.delete_book(int(args.key)) else "❌ 未找到")


def cmd_stats(args):
    print(json.dumps(_db(args).stats(), ensure_ascii=False))


def cmd_web(args):
    from . import web

    web.serve(host=args.host, port=args.port, db_path=args.db, force_mock=args.mock)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="duxing", description="读行 · 阅读助手:提炼观点、生成笔记、按主题问答。")
    p.add_argument("--version", action="version", version=f"duxing {__version__}")
    p.add_argument("--mock", action="store_true", help="强制离线模式(不调用模型)")
    p.add_argument("--json", action="store_true", help="以 JSON 输出")
    p.add_argument("--model", help="覆盖 LLM_MODEL")
    p.add_argument("--base-url", help="覆盖 LLM_BASE_URL")
    p.add_argument("--api-key", help="覆盖 LLM_API_KEY")
    p.add_argument("--db", help="SQLite 路径")

    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("add", help="导入一本书(文件或 - 读 stdin)")
    a.add_argument("file")
    a.add_argument("--title")
    a.add_argument("--author")
    a.add_argument("--source")
    a.set_defaults(func=cmd_add)

    ls = sub.add_parser("list", help="列出书库")
    ls.set_defaults(func=cmd_list)

    sh = sub.add_parser("show", help="看一本书的概况")
    sh.add_argument("key", help="id 或书名")
    sh.set_defaults(func=cmd_show)

    dg = sub.add_parser("digest", help="提炼核心观点")
    dg.add_argument("key")
    dg.add_argument("--save", action="store_true", help="同时存为笔记")
    dg.set_defaults(func=cmd_digest)

    mm = sub.add_parser("mindmap", help="生成大纲")
    mm.add_argument("key")
    mm.add_argument("--save", action="store_true")
    mm.set_defaults(func=cmd_mindmap)

    ak = sub.add_parser("ask", help="就这本书提问")
    ak.add_argument("key")
    ak.add_argument("question", nargs="+")
    ak.add_argument("--save", action="store_true")
    ak.set_defaults(func=cmd_ask)

    nt = sub.add_parser("notes", help="查看/搜索笔记")
    nt.add_argument("--book", type=int)
    nt.add_argument("--kind", choices=["summary", "mindmap", "qa"])
    nt.add_argument("--search")
    nt.set_defaults(func=cmd_notes)

    rm = sub.add_parser("rm", help="删除一本书")
    rm.add_argument("key")
    rm.set_defaults(func=cmd_rm)

    st = sub.add_parser("stats", help="统计")
    st.set_defaults(func=cmd_stats)

    wb = sub.add_parser("web", help="启动 Web 界面")
    wb.add_argument("--host", default="127.0.0.1")
    wb.add_argument("--port", type=int, default=8000)
    wb.set_defaults(func=cmd_web)
    return p


GLOBAL_FLAGS = ("--mock", "--json")
GLOBAL_OPTS = ("--model", "--base-url", "--api-key", "--db")


def hoist_globals(argv: list[str]) -> list[str]:
    """把全局开关挪到子命令之前,`duxing digest 1 --mock` 和 `--mock digest 1` 都认。"""
    g, rest = [], []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in GLOBAL_FLAGS:
            g.append(a)
            i += 1
        elif a in GLOBAL_OPTS:
            g += [a, argv[i + 1]] if i + 1 < len(argv) else [a]
            i += 2
        elif any(a.startswith(o + "=") for o in GLOBAL_OPTS):
            g.append(a)
            i += 1
        else:
            rest.append(a)
            i += 1
    return g + rest


def main(argv=None):
    args = build_parser().parse_args(hoist_globals(list(sys.argv[1:] if argv is None else argv)))
    if not args.mock and args.command in ("digest", "mindmap", "ask"):
        if not llm.config_from_args(args).get("api_key"):
            print(MOCK_BANNER, file=sys.stderr)
    try:
        args.func(args)
    except LLMError as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
