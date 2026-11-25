"""读行离线单测:不联网、不花 token。"""

from __future__ import annotations

import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

from duxing import agent, cli, mock, tools, web
from duxing.db import Database

SAMPLE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "book-sample.json")


def load_sample() -> dict:
    with open(SAMPLE, encoding="utf-8") as f:
        return json.load(f)


class BaseCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Database(os.path.join(self.tmp.name, "t.db"))
        data = load_sample()
        self.bid = self.db.add_book(data["title"], data["content"], data["author"])

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()


class TestTextLayer(unittest.TestCase):
    def test_split_paragraphs_drops_blank(self):
        paras = tools.split_paragraphs("第一段\n\n\n第二段\n")
        self.assertEqual(paras, ["第一段", "第二段"])

    def test_split_sentences_chinese_punct(self):
        sents = tools.split_sentences("他来了。她走了!你呢?")
        self.assertEqual(len(sents), 3)
        self.assertTrue(sents[0].endswith("。"))

    def test_contains_quote_ignores_punct_and_space(self):
        src = "研究里把这个叫切换成本,平均一次要花 15 分钟。"
        self.assertTrue(tools.contains_quote(src, "研究里把这个叫切换成本"))
        self.assertTrue(tools.contains_quote(src, "平均一次要花15分钟"))

    def test_contains_quote_rejects_short(self):
        self.assertFalse(tools.contains_quote("很长的原文内容在这里摆着", "原文"))

    def test_stats_counts(self):
        st = tools.stats("一。二。\n\n三。")
        self.assertEqual(st["paragraphs"], 2)
        self.assertEqual(st["sentences"], 3)

    def test_outline_finds_numbered_headings(self):
        data = load_sample()
        heads = tools.outline(data["content"])
        self.assertEqual(len(heads), 3)
        self.assertTrue(heads[0]["title"].startswith("一、"))


class TestDb(BaseCase):
    def test_add_and_get_by_title(self):
        book = self.db.get_book("注意力的额度")
        self.assertIsNotNone(book)
        self.assertEqual(book["id"], self.bid)

    def test_readd_same_title_updates_content(self):
        self.db.add_book("注意力的额度", "新的正文。", "shiyi")
        book = self.db.get_book("注意力的额度")
        self.assertEqual(book["content"], "新的正文。")

    def test_note_save_and_search(self):
        nid = self.db.add_note(self.bid, "summary", "这是一条关于切换成本的笔记")
        self.assertTrue(nid > 0)
        hits = self.db.search_notes("切换成本")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["title"], "注意力的额度")

    def test_delete_book_cascades_notes(self):
        self.db.add_note(self.bid, "qa", "问答内容")
        self.assertTrue(self.db.delete_book(self.bid))
        self.assertEqual(self.db.list_notes(), [])
        self.assertEqual(self.db.list_books(), [])


class TestOfflineEngine(BaseCase):
    def test_mock_digest_quotes_all_verifiable(self):
        r = mock.digest(self.db.get_book(self.bid))
        self.assertTrue(r["offline"])
        self.assertTrue(r["points"])
        for p in r["points"]:
            self.assertIn(tools.normalize(p["quote"]), tools.normalize(load_sample()["content"]))

    def test_mock_mindmap_has_three_sections(self):
        r = mock.mindmap(self.db.get_book(self.bid))
        self.assertEqual(len(r["sections"]), 3)

    def test_mock_ask_hits_source(self):
        r = mock.ask(self.db.get_book(self.bid), "切换成本是什么意思")
        self.assertIn("原文相关处", r["answer"])
        self.assertTrue(r["quotes"])

    def test_mock_ask_without_hit_says_so(self):
        r = mock.ask(self.db.get_book(self.bid), "量子力学")
        self.assertEqual(r["quotes"], [])
        self.assertIn("没有出现", r["answer"])

    def test_verify_points_drops_fabricated_quote(self):
        text = load_sample()["content"]
        kept, dropped = agent.verify_points(
            [
                {"point": "真的", "quote": "研究里把这个叫切换成本,平均一次要花 15 分钟才能回到原来的深度"},
                {"point": "假的", "quote": "作者说过一句原文里没有的话"},
            ],
            text,
        )
        self.assertEqual(len(kept), 1)
        self.assertEqual(len(dropped), 1)


class TestCli(BaseCase):
    def _run(self, argv, db_path):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--db", db_path] + argv)
        return buf.getvalue()

    def test_add_list_digest(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        db_path = os.path.join(tmp.name, "cli.db")
        text = load_sample()["content"]
        f = os.path.join(tmp.name, "s.txt")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(text)
        out1 = self._run(["add", f, "--title", "注意力的额度"], db_path)
        self.assertIn("已入库", out1)
        out2 = self._run(["list"], db_path)
        self.assertIn("注意力的额度", out2)
        out3 = self._run(["--mock", "digest", "1"], db_path)
        self.assertIn("原文", out3)
        out4 = self._run(["--mock", "ask", "1", "切换成本"], db_path)
        self.assertIn("原文相关处", out4)
        tmp.cleanup()


class TestWeb(BaseCase):
    def test_api_digest_and_status(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web._make_handler(self.db, {"api_key": ""}, True))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        port = httpd.server_address[1]
        try:
            body = json.dumps({"book_id": self.bid}).encode("utf-8")
            req = Request(f"http://127.0.0.1:{port}/api/digest", data=body,
                          headers={"Content-Type": "application/json"}, method="POST")
            with urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data["offline"])
            self.assertTrue(data["points"])
            with urlopen(f"http://127.0.0.1:{port}/api/status", timeout=10) as resp:
                st = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(st["mock"])
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
