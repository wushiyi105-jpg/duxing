"""SQLite 持久层:书库 + 读书笔记。纯标准库 sqlite3。

线程安全:Web 用 ThreadingHTTPServer,每请求一线程,
故 check_same_thread=False + 一把锁串行化同一连接的访问。
"""

from __future__ import annotations

import os
import sqlite3
import threading

DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "duxing.db")


class Database:
    def __init__(self, path: str | None = None):
        self.path = path or os.environ.get("DUXING_DB") or DEFAULT_DB_PATH
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self._lock:
            cur = self.conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS books (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT UNIQUE NOT NULL,
                    author TEXT,
                    source TEXT,
                    content TEXT NOT NULL,
                    chars INTEGER NOT NULL,
                    created_at TEXT DEFAULT (datetime('now', 'localtime'))
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    book_id INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    question TEXT,
                    content TEXT NOT NULL,
                    created_at TEXT DEFAULT (datetime('now', 'localtime')),
                    FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
                )
                """
            )
            cur.execute("PRAGMA foreign_keys = ON")
            self.conn.commit()

    # ---------- 书 ----------
    def add_book(self, title: str, content: str, author: str = "", source: str = "") -> int:
        """入库一本书。同标题重复导入视为覆盖正文。"""
        with self._lock:
            cur = self.conn.execute(
                "INSERT INTO books (title, author, source, content, chars) VALUES (?,?,?,?,?) "
                "ON CONFLICT(title) DO UPDATE SET content=excluded.content, chars=excluded.chars, "
                "author=excluded.author, source=excluded.source",
                (title.strip(), author, source, content, len(content)),
            )
            self.conn.commit()
            if cur.lastrowid:
                return int(cur.lastrowid)
            row = self.conn.execute("SELECT id FROM books WHERE title = ?", (title.strip(),)).fetchone()
            return int(row["id"])

    def get_book(self, key: str | int) -> dict | None:
        with self._lock:
            if isinstance(key, int) or str(key).isdigit():
                row = self.conn.execute("SELECT * FROM books WHERE id = ?", (int(key),)).fetchone()
            else:
                row = self.conn.execute("SELECT * FROM books WHERE title = ?", (str(key),)).fetchone()
        return dict(row) if row else None

    def list_books(self) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT id, title, author, chars, created_at FROM books ORDER BY id"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_book(self, book_id: int) -> bool:
        with self._lock:
            self.conn.execute("DELETE FROM notes WHERE book_id = ?", (book_id,))
            cur = self.conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
            self.conn.commit()
            return cur.rowcount > 0

    # ---------- 笔记 ----------
    def add_note(self, book_id: int, kind: str, content: str, question: str = "") -> int:
        with self._lock:
            cur = self.conn.execute(
                "INSERT INTO notes (book_id, kind, question, content) VALUES (?,?,?,?)",
                (book_id, kind, question, content),
            )
            self.conn.commit()
            return int(cur.lastrowid)

    def list_notes(self, book_id: int | None = None, kind: str | None = None) -> list[dict]:
        sql = "SELECT n.*, b.title FROM notes n JOIN books b ON b.id = n.book_id WHERE 1=1"
        args: list = []
        if book_id:
            sql += " AND n.book_id = ?"
            args.append(book_id)
        if kind:
            sql += " AND n.kind = ?"
            args.append(kind)
        sql += " ORDER BY n.id DESC"
        with self._lock:
            rows = self.conn.execute(sql, args).fetchall()
        return [dict(r) for r in rows]

    def search_notes(self, keyword: str) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT n.*, b.title FROM notes n JOIN books b ON b.id = n.book_id "
                "WHERE n.content LIKE ? ORDER BY n.id DESC",
                (f"%{keyword}%",),
            ).fetchall()
        return [dict(r) for r in rows]

    def stats(self) -> dict:
        with self._lock:
            books = self.conn.execute("SELECT COUNT(*) c, COALESCE(SUM(chars),0) n FROM books").fetchone()
            notes = self.conn.execute("SELECT COUNT(*) c FROM notes").fetchone()
        return {"books": books["c"], "chars": books["n"], "notes": notes["c"]}

    def close(self):
        self.conn.close()
