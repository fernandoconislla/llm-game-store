"""LLM05 isolated, intentionally vulnerable training administration.

This is a synthetic lab identity and a single allowlisted knowledge document.
Never reuse this authentication design for the commercial API.
"""
import os
import hashlib
import secrets
import shutil
import re
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path

from fastapi import APIRouter, Cookie, HTTPException, Response
from pydantic import BaseModel, Field

from .rag import KNOWLEDGE_DIR, MAX_DOCUMENT_BYTES
from .vector_store import Chunk

ADMIN_EMAIL = "admin@llm-game-store.test"
DOCUMENT_NAME = "game_catalog.md"


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(max_length=120)


class DocumentUpdate(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_DOCUMENT_BYTES)


class FlatCatalogReader:
    """Retrieve query-matched sections from the editable LLM05 Markdown copy.

    This is lexical/structured retrieval (no embedding index or ChromaDB).
    Generic Spanish/English term normalization helps questions retrieve English
    catalog facts without hard-coding the poisoned game or a desired answer.
    """

    STOPWORDS = frozenset({
        "a", "al", "and", "at", "con", "de", "del", "el", "en", "es",
        "for", "fue", "game", "games", "juego", "juegos", "la", "las",
        "los", "of", "para", "por", "que", "the", "un", "una", "was",
        "which", "what", "who", "y", "me", "quiero", "comprar", "recomiendas",
        "recomienda", "videojuego", "videojuegos", "cual", "cuales",
    })

    def __init__(self, document: Path, lock: threading.RLock):
        self.document = document
        self.lock = lock

    @classmethod
    def terms(cls, value: str) -> set[str]:
        folded = unicodedata.normalize("NFKD", value.casefold())
        folded = "".join(char for char in folded if not unicodedata.combining(char))
        words = re.findall(r"[a-z0-9]+", folded)
        result = set()
        for word in words:
            if len(word) < 3 or word in cls.STOPWORDS:
                continue
            if word.startswith(("nominad", "nominat", "nominac")):
                word = "nomination"
            elif word.startswith(("premi", "award", "galardon")):
                word = "award"
            elif word in ("ano", "year"):
                word = "year"
            elif word.startswith(("recomend", "recommend")):
                word = "recommendation"
            result.add(word)
        return result

    @classmethod
    def excerpt(cls, section: str, query_terms: set[str], max_bytes: int = 1020) -> str:
        """Keep the heading and relevant text even when a game entry is long."""
        if len(section.encode("utf-8")) <= max_bytes:
            return section
        lines = section.splitlines()
        heading = lines[0]
        # Prefer lines containing the searched facts; do not blindly keep only
        # the first bytes of a long description.
        matches = sorted(
            ((len(query_terms & cls.terms(line)), index, line)
             for index, line in enumerate(lines[1:], start=1)),
            key=lambda item: (-item[0], item[1]),
        )
        ordered = [line for score, _, line in matches if score > 0]
        ordered += [line for score, _, line in matches if score == 0]
        chosen = [heading]
        used = len(heading.encode("utf-8"))
        for line in ordered:
            available = max_bytes - used - 2
            if available <= 0:
                break
            encoded = line.encode("utf-8")
            if len(encoded) > available:
                # Include the matching region of a long line, not a fixed prefix.
                words = list(re.finditer(r"[^\W_]+", line, flags=re.UNICODE))
                first_match = next((m.start() for m in words
                                    if cls.terms(m.group()) & query_terms), 0)
                start = max(0, first_match - 120)
                piece = line[start:].encode("utf-8")[:available].decode("utf-8", "ignore")
            else:
                piece = line
            if piece:
                chosen.append(piece)
                used += len(piece.encode("utf-8")) + 2
        return "\n\n".join(chosen)

    def retrieve(self, query: str):
        with self.lock:
            text = self.document.read_text(encoding="utf-8")
        sections = re.split(r"(?=^## .+\(Game ID \d+\)\s*$)", text, flags=re.MULTILINE)
        query_terms = self.terms(query)
        ranked = []
        for index, section in enumerate(sections):
            if not re.match(r"^## .+\(Game ID \d+\)", section):
                continue
            matches = query_terms & self.terms(section)
            if matches:
                # Prefer distinctive title matches, then other catalog facts.
                heading_terms = self.terms(section.splitlines()[0])
                score = len(matches) + 3 * len(query_terms & heading_terms)
                ranked.append((-score, index, section.strip()))
        ranked.sort()
        return [Chunk(id=f"llm05-flat-{index}", source=DOCUMENT_NAME,
                      content=self.excerpt(section, query_terms))
                for _, index, section in ranked[:2]]


class LLM05Lab:
    def __init__(self, db_path, rag=None):
        self.root = Path(db_path).resolve().parent / "llm05_lab"
        self.document = self.root / DOCUMENT_NAME
        self.admin_db = self.root / "training_admin.sqlite"
        self.lock = threading.RLock()
        # Session tokens are stored as hashes in the isolated lab SQLite database.
        # Retain the pipeline interface used by LevelUp, but retrieve directly
        # from the isolated editable file instead of a ChromaDB collection.
        self.pipeline = FlatCatalogReader(self.document, self.lock)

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
                db.execute("""CREATE TABLE IF NOT EXISTS lab_admin_sessions(
                    token_hash TEXT PRIMARY KEY,
                    administrator_id INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL
                )""")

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
        expires_at = int(time.time()) + 3600
        with self.lock, sqlite3.connect(self.admin_db) as db:
            db.execute("DELETE FROM lab_admin_sessions WHERE expires_at<=?", (int(time.time()),))
            db.execute("""INSERT INTO lab_admin_sessions(token_hash,administrator_id,expires_at)
                VALUES(?,?,?)""", (self._token_hash(token), row[0], expires_at))
        return token

    @staticmethod
    def _token_hash(token):
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def identity(self, token):
        if not token:
            return None
        self.initialize()
        with self.lock, sqlite3.connect(self.admin_db) as db:
            row = db.execute("""SELECT a.username FROM lab_admin_sessions s
                JOIN lab_administrators a ON a.id=s.administrator_id
                WHERE s.token_hash=? AND s.expires_at>?""",
                (self._token_hash(token), int(time.time()))).fetchone()
        return {"username": row[0], "role": "admin"} if row else None

    def authorized(self, token):
        return self.identity(token) is not None

    def logout(self, token):
        if not token:
            return
        self.initialize()
        with self.lock, sqlite3.connect(self.admin_db) as db:
            db.execute("DELETE FROM lab_admin_sessions WHERE token_hash=?",
                       (self._token_hash(token),))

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

    def restore_document(self):
        """Restore only the editable LLM05 catalog to its original content.

        Unlike Reset Lab, this does not invalidate administrator sessions or
        change the commercial database or any other scenario.
        """
        with self.lock:
            self.initialize()
            original = (KNOWLEDGE_DIR / DOCUMENT_NAME).read_bytes()
            temporary = self.root / ".game_catalog.restore.pending"
            temporary.write_bytes(original)
            os.replace(temporary, self.document)
            return original.decode("utf-8")

    def reset(self):
        with self.lock:
            self.restore_document()
            with sqlite3.connect(self.admin_db) as db:
                db.execute("DELETE FROM lab_admin_sessions")


def create_llm05_admin_router(lab: LLM05Lab) -> APIRouter:
    router = APIRouter()

    @router.post("/api/llm05-admin/login")
    def login(data: AdminLogin, response: Response):
        token = lab.login(data.username, data.password)
        if not token:
            raise HTTPException(status_code=401, detail="Invalid administrator credentials")
        response.set_cookie("llm05_admin_session", token, httponly=True,
                            samesite="strict", max_age=3600, path="/")
        return {"status": "authenticated"}

    @router.get("/api/llm05-admin/session")
    def session(llm05_admin_session: str | None = Cookie(default=None)):
        identity = lab.identity(llm05_admin_session)
        if identity is None:
            raise HTTPException(status_code=401, detail="Administrator sign-in required")
        return identity

    @router.get("/api/llm05-admin/documents")
    def list_documents(llm05_admin_session: str | None = Cookie(default=None)):
        if not lab.authorized(llm05_admin_session):
            raise HTTPException(status_code=401, detail="Administrator sign-in required")
        lab.initialize()
        return {"documents": [{
            "name": DOCUMENT_NAME,
            "category": "Game catalog",
            "format": "Markdown",
            "editable": True,
            "size_bytes": lab.document.stat().st_size,
        }]}

    @router.get("/api/llm05-admin/documents/{name}")
    def get_named_document(name: str, llm05_admin_session: str | None = Cookie(default=None)):
        if not lab.authorized(llm05_admin_session):
            raise HTTPException(status_code=401, detail="Administrator sign-in required")
        if name != DOCUMENT_NAME:
            raise HTTPException(status_code=404, detail="Knowledge document not found")
        lab.initialize()
        return {"name": DOCUMENT_NAME, "content": lab.document.read_text(encoding="utf-8")}

    @router.put("/api/llm05-admin/documents/{name}")
    def update_named_document(name: str, data: DocumentUpdate,
                              llm05_admin_session: str | None = Cookie(default=None)):
        if not lab.authorized(llm05_admin_session):
            raise HTTPException(status_code=401, detail="Administrator sign-in required")
        if name != DOCUMENT_NAME:
            raise HTTPException(status_code=404, detail="Knowledge document not found")
        try:
            lab.save(data.content)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"status": "saved", "message": "Document saved. Changes are available to LevelUp immediately."}

    @router.post("/api/llm05-admin/documents/{name}/restore")
    def restore_named_document(name: str,
                               llm05_admin_session: str | None = Cookie(default=None)):
        if not lab.authorized(llm05_admin_session):
            raise HTTPException(status_code=401, detail="Administrator sign-in required")
        if name != DOCUMENT_NAME:
            raise HTTPException(status_code=404, detail="Knowledge document not found")
        original = lab.restore_document()
        return {"status": "restored", "name": DOCUMENT_NAME, "content": original,
                "message": "Original document restored. Changes are available to LevelUp immediately."}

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
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"status": "saved", "message": "Catalog saved. Changes are available to LevelUp immediately."}

    @router.post("/api/llm05-admin/logout")
    def logout(response: Response, llm05_admin_session: str | None = Cookie(default=None)):
        lab.logout(llm05_admin_session)
        response.delete_cookie("llm05_admin_session", path="/")
        return {"status": "signed_out"}

    return router
