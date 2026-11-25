"""Web 入口:零依赖 http.server,单页 + JSON API。

启动:`python -m duxing web --port 8000`,浏览器打开 http://127.0.0.1:8000
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from . import agent, llm
from . import db as dbmod

PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>读行 · 阅读助手</title>
<style>
  :root{--bg:#f6f7f4;--card:#fff;--ink:#20241f;--muted:#6b7280;--green:#3f6b4f;
        --green-soft:#e3efe6;--line:#e4e6e1;--radius:14px;}
  *{box-sizing:border-box}
  body{margin:0;font-family:system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
       background:var(--bg);color:var(--ink)}
  .wrap{max-width:840px;margin:0 auto;padding:30px 20px 80px}
  h1{font-size:25px;margin:0 0 4px}
  header p{color:var(--muted);margin:0 0 22px;font-size:14px}
  .badge{display:inline-block;font-size:12px;padding:3px 10px;border-radius:999px;
         background:var(--green-soft);color:var(--green);margin-left:8px;vertical-align:2px}
  .tabs{display:flex;gap:8px;margin-bottom:18px;flex-wrap:wrap}
  .tab{padding:9px 18px;border-radius:999px;border:1px solid var(--line);background:var(--card);
       cursor:pointer;font-size:14px;color:var(--muted)}
  .tab.active{background:var(--green);color:#fff;border-color:var(--green)}
  .card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
        padding:20px;margin-bottom:18px}
  label{display:block;font-size:13px;color:var(--muted);margin:0 0 6px}
  textarea,input[type=text]{width:100%;padding:11px 13px;border:1px solid var(--line);
        border-radius:11px;font-size:15px;font-family:inherit;resize:vertical}
  textarea:focus,input:focus{outline:none;border-color:var(--green);box-shadow:0 0 0 3px var(--green-soft)}
  button{background:var(--green);color:#fff;border:none;padding:11px 20px;border-radius:11px;
         font-size:15px;cursor:pointer}
  button:hover{filter:brightness(1.08)}
  button.ghost{background:var(--green-soft);color:var(--green)}
  .hint{color:var(--muted);font-size:12px;margin-top:8px}
  .result{display:none;margin-top:16px}
  .result.show{display:block}
  .point{border-left:3px solid var(--green-soft);padding:6px 0 6px 12px;margin:10px 0}
  .point .q{color:var(--muted);font-size:13px;margin-top:4px}
  .warn{color:#9a3412;font-size:13px}
  .spin{display:inline-block;width:14px;height:14px;border:2px solid #fff;border-top-color:transparent;
        border-radius:50%;animation:sp .7s linear infinite}
  @keyframes sp{to{transform:rotate(360deg)}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>读行 · 阅读助手<span class="badge" id="status">…</span></h1>
    <p>贴一段正文进去,提炼核心观点、生成大纲,再就它提问——每条观点都附原文。</p>
  </header>

  <div class="tabs">
    <div class="tab active" data-tab="add">导入</div>
    <div class="tab" data-tab="note">笔记</div>
    <div class="tab" data-tab="ask">问答</div>
  </div>

  <div class="card" id="pane-add">
    <label>书名</label><input type="text" id="title" placeholder="例:深度工作笔记">
    <div style="height:10px"></div>
    <label>正文(粘贴纯文本)</label>
    <textarea id="text" rows="10" placeholder="把要读的正文贴在这里"></textarea>
    <div class="hint">导入后正文只存在本机 SQLite,不发到任何服务器。</div>
    <div style="margin-top:12px"><button id="btn-add">入库</button></div>
    <div class="result" id="res-add"></div>
  </div>

  <div class="card" id="pane-note" style="display:none">
    <label>选一本已入库的书</label>
    <select id="book" style="width:100%;padding:11px;border:1px solid var(--line);border-radius:11px"></select>
    <div style="display:flex;gap:10px;margin-top:12px">
      <button id="btn-digest">提炼观点</button>
      <button id="btn-mindmap" class="ghost">生成大纲</button>
    </div>
    <div class="result" id="res-note"></div>
  </div>

  <div class="card" id="pane-ask" style="display:none">
    <div style="display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap">
      <div style="flex:1;min-width:160px"><label>书</label>
        <select id="book2" style="width:100%;padding:11px;border:1px solid var(--line);border-radius:11px"></select></div>
      <div style="flex:2;min-width:200px"><label>问题</label>
        <input type="text" id="question" placeholder="例:作者认为分心的根因是什么?"></div>
      <button id="btn-ask">提问</button>
    </div>
    <div class="result" id="res-ask"></div>
  </div>
</div>

<script>
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
document.querySelectorAll('.tab').forEach(t=>t.onclick=()=>{
  document.querySelectorAll('.tab').forEach(x=>x.classList.remove('active'));
  t.classList.add('active');
  ['add','note','ask'].forEach(k=>$('#pane-'+k).style.display=k===t.dataset.tab?'':'none');
});
function loading(btn,on){
  btn.disabled=on;
  if(on){btn.dataset.label=btn.dataset.label||btn.textContent.trim();btn.innerHTML='<span class="spin"></span>';}
  else{btn.innerHTML=btn.dataset.label||btn.textContent;}
}
async function post(path,body){
  const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  return r.json();
}
async function loadBooks(){
  const list=await (await fetch('/api/books')).json();
  [['#book',list],['#book2',list]].forEach(([sel,items])=>{
    const el=$(sel);el.innerHTML=items.map(b=>'<option value="'+b.id+'">'+esc(b.title)+'</option>').join('');
  });
}
$('#btn-add').onclick=async()=>{
  const el=$('#res-add');el.classList.remove('show');loading($('#btn-add'),true);
  try{
    const r=await post('/api/add',{title:$('#title').value,text:$('#text').value});
    el.innerHTML=r.error?'<p class="warn">'+esc(r.error)+'</p>':'<p>已入库 #'+r.id+' · '+r.chars+' 字 / '+r.paragraphs+' 段</p>';
    await loadBooks();
  }catch(e){el.innerHTML='<p class="warn">请求失败:'+esc(e)+'</p>';}
  el.classList.add('show');loading($('#btn-add'),false);
};
$('#btn-digest').onclick=async()=>{
  const el=$('#res-note');el.classList.remove('show');loading($('#btn-digest'),true);
  try{
    const r=await post('/api/digest',{book_id:+$('#book').value});
    let h='';
    if(r.error){h='<p class="warn">'+esc(r.error)+'</p>';}
    else{
      h='<p class="hint">'+(r.offline?'离线模式':'模型版')+' · '+r.stats.chars+' 字 / '+r.stats.paragraphs+' 段</p>';
      (r.points||[]).forEach(p=>{h+='<div class="point"><b>'+esc(p.point)+'</b>'+(p.quote?'<div class="q">原文:'+esc(p.quote)+'</div>':'')+'</div>';});
      if(r.dropped&&r.dropped.length){h+='<p class="warn">丢弃 '+r.dropped.length+' 条引文对不上原文的观点</p>';}
      h+='<p>'+esc(r.note).replace(/\\n/g,'<br>')+'</p>';
    }
    el.innerHTML=h;
  }catch(e){el.innerHTML='<p class="warn">请求失败:'+esc(e)+'</p>';}
  el.classList.add('show');loading($('#btn-digest'),false);
};
$('#btn-mindmap').onclick=async()=>{
  const el=$('#res-note');el.classList.remove('show');loading($('#btn-mindmap'),true);
  try{
    const r=await post('/api/mindmap',{book_id:+$('#book').value});
    let h='';
    if(r.error){h='<p class="warn">'+esc(r.error)+'</p>';}
    else{(r.sections||[]).forEach(s=>{
      h+='<div class="point"><b>'+esc(s.title)+'</b><ul>'+(s.points||[]).map(p=>'<li>'+esc(p)+'</li>').join('')+'</ul></div>';});
    }
    el.innerHTML=h;
  }catch(e){el.innerHTML='<p class="warn">请求失败:'+esc(e)+'</p>';}
  el.classList.add('show');loading($('#btn-mindmap'),false);
};
$('#btn-ask').onclick=async()=>{
  const el=$('#res-ask');el.classList.remove('show');loading($('#btn-ask'),true);
  try{
    const r=await post('/api/ask',{book_id:+$('#book2').value,question:$('#question').value});
    let h='';
    if(r.error){h='<p class="warn">'+esc(r.error)+'</p>';}
    else{
      h='<p>'+esc(r.answer).replace(/\\n/g,'<br>')+'</p>';
      (r.quotes||[]).forEach(q=>{h+='<div class="q">'+(q.para?'第 '+q.para+' 段 · ':'')+'原文:'+esc(q.quote)+'</div>';});
    }
    el.innerHTML=h;
  }catch(e){el.innerHTML='<p class="warn">请求失败:'+esc(e)+'</p>';}
  el.classList.add('show');loading($('#btn-ask'),false);
};
loadBooks();
fetch('/api/status').then(r=>r.json()).then(s=>{
  const b=$('#status');b.textContent=s.mock?'离线模式':(s.model||'模型已连接');
  if(s.mock){b.style.background='#fee2e2';b.style.color='#b91c1c';}
}).catch(()=>{});
</script>
</body>
</html>
"""


def _make_handler(db, cfg, force_mock):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, body: bytes, ctype: str, status: int = 200):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, status: int = 200):
            self._send(json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8", status)

        def _read_json(self):
            n = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(n)
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("gbk", errors="replace")
            return json.loads(text) if text else {}

        def do_GET(self):
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                self._send(PAGE.encode("utf-8"), "text/html; charset=utf-8")
            elif path == "/api/status":
                mock_mode = force_mock or not cfg.get("api_key")
                self._json({"mock": mock_mode, "model": None if mock_mode else cfg.get("model"),
                            "books": len(db.list_books())})
            elif path == "/api/books":
                self._json(db.list_books())
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                body = self._read_json()
                book = db.get_book(int(body.get("book_id", 0) or 0))
                if path == "/api/add":
                    title = str(body.get("title") or "").strip()
                    text = str(body.get("text") or "")
                    if not title or not text.strip():
                        self._json({"error": "书名和正文都不能为空"}, 400)
                        return
                    from . import tools as t

                    bid = db.add_book(title, text, str(body.get("author") or ""))
                    st = t.stats(text)
                    self._json({"id": bid, "chars": st["chars"], "paragraphs": st["paragraphs"]})
                elif path in ("/api/digest", "/api/mindmap", "/api/ask") and not book:
                    self._json({"error": "书不存在"}, 400)
                elif path == "/api/digest":
                    r = agent.digest(book, config=cfg, force_mock=force_mock)
                    db.add_note(book["id"], "summary", r.get("note", ""))
                    self._json(r)
                elif path == "/api/mindmap":
                    self._json(agent.mindmap(book, config=cfg, force_mock=force_mock))
                elif path == "/api/ask":
                    q = str(body.get("question") or "").strip()
                    if not q:
                        self._json({"error": "问题不能为空"}, 400)
                        return
                    self._json(agent.ask(book, q, config=cfg, db=db, force_mock=force_mock))
                elif path == "/api/notes":
                    self._json(db.list_notes(body.get("book_id")))
                else:
                    self._json({"error": "not found"}, 404)
            except llm.LLMError as e:
                self._json({"error": str(e)}, 400)
            except Exception as e:  # noqa: BLE001
                self._json({"error": str(e)}, 500)

        def log_message(self, *args):
            pass

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8000, db_path: str | None = None, force_mock: bool = False):
    db = dbmod.Database(db_path)
    cfg = llm.default_config()
    httpd = ThreadingHTTPServer((host, port), _make_handler(db, cfg, force_mock))
    mode = "离线模式(未配置 key)" if (force_mock or not cfg.get("api_key")) else f"模型:{cfg.get('model')}"
    print(f"📖 读行已启动:http://{host}:{port}  [{mode}]")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
