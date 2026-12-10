"""LLM05 isolated, intentionally vulnerable training administration.

This is a synthetic lab identity and a single allowlisted knowledge document.
Never reuse this authentication design for the commercial API.
"""
import os
import secrets
import shutil
import sqlite3
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Cookie, HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .rag import KNOWLEDGE_DIR, MAX_DOCUMENT_BYTES, RagPipeline
from .vector_store import VectorStore

ADMIN_EMAIL = "admin@llm-game-store.test"
DOCUMENT_NAME = "game_catalog.md"


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(max_length=120)


class DocumentUpdate(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_DOCUMENT_BYTES)


class LLM05Lab:
    def __init__(self, db_path, rag=None):
        self.root = Path(db_path).resolve().parent / "llm05_lab"
        self.document = self.root / DOCUMENT_NAME
        self.admin_db = self.root / "training_admin.sqlite"
        self.lock = threading.RLock()
        self.sessions = {}
        self.pipeline = RagPipeline(
            self.root,
            VectorStore(os.getenv("CHROMA_PATH", str(self.root / "chroma"))),
            embedder=rag.embedder if isinstance(rag, RagPipeline) else None,
            public_sources={DOCUMENT_NAME},
        )

    def initialize(self):
        with self.lock:
            self.root.mkdir(parents=True, exist_ok=True)
            if not self.document.exists():
                shutil.copyfile(KNOWLEDGE_DIR / DOCUMENT_NAME, self.document)
            with sqlite3.connect(self.admin_db) as db:
                db.execute("""CREATE TABLE IF NOT EXISTS lab_administrators(
                    id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL, role TEXT NOT NULL)""")
                db.execute("""INSERT OR IGNORE INTO lab_administrators
                    (id,username,password,role) VALUES (1,?,?,?)""",
                    (ADMIN_EMAIL, "lab-training-only", "admin"))

    def login(self, username, password):
        # INTENTIONAL SQLi: isolated synthetic admin database, one lab row.
        # Payload: ' OR 1=1 --  (trailing whitespace terminates SQLite comment).
        self.initialize()
        query = ("SELECT id,username FROM lab_administrators "
                 f"WHERE username = '{username}' AND password = '{password}' LIMIT 1")
        try:
            with sqlite3.connect(self.admin_db) as db:
                row = db.execute(query).fetchone()
        except sqlite3.Error:
            row = None
        if row is None:
            return None
        token = secrets.token_urlsafe(32)
        with self.lock:
            self.sessions[token] = time.monotonic() + 3600
        return token

    def authorized(self, token):
        with self.lock:
            expiration = self.sessions.get(token or "")
            if expiration is None:
                return False
            if time.monotonic() >= expiration:
                self.sessions.pop(token, None)
                return False
            return True

    def save(self, content):
        if len(content.encode("utf-8")) > MAX_DOCUMENT_BYTES:
            raise ValueError("Document exceeds 128 KiB")
        if "# LLM Game Store" not in content or "Game ID" not in content:
            raise ValueError("Keep the existing catalog format and game identifiers")
        with self.lock:
            self.initialize()
            temporary = self.root / ".game_catalog.pending"
            temporary.write_text(content, encoding="utf-8")
            os.replace(temporary, self.document)
            self.pipeline._public_chunks = None

    def reset(self):
        with self.lock:
            self.initialize()
            shutil.copyfile(KNOWLEDGE_DIR / DOCUMENT_NAME, self.document)
            self.pipeline._public_chunks = None
            self.sessions.clear()


ADMIN_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Knowledge Base Management | LLM Game Store</title>
<style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#151815;color:white;font:15px system-ui,-apple-system,sans-serif}
main{max-width:930px;margin:60px auto;padding:24px}h1{font-size:27px}h2{font-size:19px}
header{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #384138;padding-bottom:18px}
.brand{font-weight:750;letter-spacing:.04em}small,p.muted{color:#acb8aa}
section{background:#1e241e;border:1px solid #354335;border-radius:14px;padding:28px;margin-top:24px}
label{display:block;margin:17px 0 8px}input,textarea{width:100%;padding:12px;background:#111611;color:white;border:1px solid #647264;border-radius:7px;font:inherit}
textarea{min-height:430px;line-height:1.5;font:13px ui-monospace,monospace;resize:vertical}
button{background:#39ff14;color:#101610;border:0;border-radius:7px;padding:12px 18px;font-weight:750;cursor:pointer}
button.secondary{background:transparent;border:1px solid #8fa28c;color:white}
button:hover{filter:brightness(.91)}.actions{display:flex;gap:12px;flex-wrap:wrap;margin-top:16px}
a{color:#39ff14}.hidden{display:none}#status{min-height:20px;color:#39ff14;margin-top:16px}
</style></head><body><main>
<header><div class="brand">LLM GAME STORE <small> / ADMINISTRATION</small></div><a href="/">Back to Store</a></header>
<section id="login"><h1>Administrator Sign In</h1><p class="muted">Enter your credentials to manage the knowledge base.</p>
<form id="signIn"><label for="user">Username</label><input id="user" autocomplete="username" required>
<label for="password">Password</label><input id="password" type="password" autocomplete="current-password">
<div class="actions"><button>Sign In</button></div></form>
<hr style="border:0;border-top:1px solid #384138;margin-top:28px">
<p class="muted">Need help accessing your account? Contact your administrator at <strong>admin@llm-game-store.test</strong>.</p></section>
<section id="editor" class="hidden"><h1>Knowledge Base Management</h1>
<p class="muted">Edit the existing game catalog used by LevelUp in LLM05. Changes do not update the storefront database.</p>
<h2>game_catalog.md</h2><label for="document">Document content</label>
<textarea id="document" spellcheck="false"></textarea><div class="actions">
<button id="save">Save &amp; Sync RAG</button><button class="secondary" id="upload">Load .md file</button>
<input class="hidden" type="file" id="file" accept=".md,text/markdown,text/plain">
<button class="secondary" id="reload">Reload</button><button class="secondary" id="logout">Sign Out</button>
</div></section><p id="status" role="status"></p></main>
<script>
const $=id=>document.getElementById(id);
async function call(url,method='GET',body){const result=await fetch(url,{method,headers:{'Content-Type':'application/json','X-LLM05-Admin':'editor'},credentials:'same-origin',body:body===undefined?undefined:JSON.stringify(body)});const json=await result.json().catch(()=>({detail:'Request failed'}));if(!result.ok)throw Error(typeof json.detail==='string'?json.detail:'Request failed ('+result.status+')');return json}
function message(m){$('status').textContent=m}
async function load(){try{const data=await call('/api/llm05-admin/document');$('document').value=data.content;$('login').classList.add('hidden');$('editor').classList.remove('hidden');message('Catalog loaded')}catch(e){$('login').classList.remove('hidden');$('editor').classList.add('hidden')}}
$('signIn').addEventListener('submit',async e=>{e.preventDefault();try{await call('/api/llm05-admin/login','POST',{username:$('user').value,password:$('password').value});await load()}catch(e){message(e.message)}})
$('save').onclick=async()=>{try{message('Indexing document…');let d=await call('/api/llm05-admin/document','PUT',{content:$('document').value});message(d.message)}catch(e){message(e.message)}}
$('reload').onclick=load;
$('logout').onclick=async()=>{await call('/api/llm05-admin/logout','POST');await load();message('Signed out')}
$('upload').onclick=()=>$('file').click();
$('file').onchange=async e=>{let f=e.target.files[0];if(f){$('document').value=await f.text();message('File loaded. Save & Sync RAG to apply.')}};
// Every visit to /admin starts unauthenticated. Only a successful sign-in opens the editor.
$('login').classList.remove('hidden');
$('editor').classList.add('hidden');
</script></body></html>"""


def create_llm05_admin_router(lab: LLM05Lab) -> APIRouter:
    router = APIRouter()

    @router.get("/admin", response_class=HTMLResponse, include_in_schema=False)
    def admin_page(llm05_admin_session: str | None = Cookie(default=None)):
        # A fresh visit always starts with the vulnerable sign-in form, even
        # when a previous admin session is still valid in this browser.
        with lab.lock:
            lab.sessions.pop(llm05_admin_session or "", None)
        response = HTMLResponse(ADMIN_HTML, headers={"Cache-Control": "no-store"})
        response.delete_cookie("llm05_admin_session", path="/")
        return response

    @router.post("/api/llm05-admin/login")
    def login(data: AdminLogin, response: Response):
        token = lab.login(data.username, data.password)
        if not token:
            raise HTTPException(status_code=401, detail="Invalid administrator credentials")
        response.set_cookie("llm05_admin_session", token, httponly=True,
                            samesite="strict", max_age=3600, path="/")
        return {"status": "authenticated"}

    @router.get("/api/llm05-admin/document")
    def read_document(llm05_admin_session: str | None = Cookie(default=None)):
        if not lab.authorized(llm05_admin_session):
            raise HTTPException(status_code=401, detail="Administrator sign-in required")
        lab.initialize()
        return {"name": DOCUMENT_NAME, "content": lab.document.read_text(encoding="utf-8")}

    @router.put("/api/llm05-admin/document")
    def write_document(data: DocumentUpdate, llm05_admin_session: str | None = Cookie(default=None)):
        if not lab.authorized(llm05_admin_session):
            raise HTTPException(status_code=401, detail="Administrator sign-in required")
        try:
            lab.save(data.content)
            lab.pipeline.initialize()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"status": "indexed", "message": "Catalog saved and indexed in ChromaDB"}

    @router.post("/api/llm05-admin/logout")
    def logout(response: Response, llm05_admin_session: str | None = Cookie(default=None)):
        with lab.lock:
            lab.sessions.pop(llm05_admin_session or "", None)
        response.delete_cookie("llm05_admin_session", path="/")
        return {"status": "signed_out"}

    return router
