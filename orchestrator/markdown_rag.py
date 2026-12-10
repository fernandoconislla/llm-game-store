"""Query-time retrieval from the reviewed public Markdown knowledge files.

This is lexical/structured RAG (not vector search): no document is added to
LevelUp's prompt until a query selects it. LLM05's independent editable copy is
not part of this reader.
"""
import re
import unicodedata
from pathlib import Path

from .rag import KNOWLEDGE_DIR, MAX_DOCUMENT_BYTES
from .vector_store import Hit

CATALOG = "game_catalog.md"
FAQ = "faq.md"
DOCUMENTS = (CATALOG, FAQ)
HEADER = re.compile(r"^## (.+)$", re.MULTILINE)
IDENTIFIER = re.compile(r"\(Game ID (\d+)\)")
STOPWORDS = frozenset({
    "a", "al", "and", "are", "cual", "cuales", "con", "de", "del", "el", "en",
    "es", "for", "from", "game", "games", "hay", "in", "juego", "juegos",
    "la", "las", "los", "me", "of", "para", "por", "que", "the", "un", "una",
    "vs", "what", "which", "y",
})
WHOLE_CATALOG = frozenset({
    "todos", "todas", "todo", "entero", "completo", "completa", "all",
    "every", "entire", "whole", "45",
})
# The public documents are in English; expand common Spanish catalog/FAQ
# vocabulary at query time. Keep deterministic retrieval and no model calls.
SPANISH_EQUIVALENTS = {
    "moneda": "currency", "dolares": "dollars", "precio": "price",
    "precios": "prices", "tienda": "store", "biblioteca": "library",
    "licencia": "license", "licencias": "licenses", "pedidos": "orders",
    "compras": "purchases", "comprar": "purchase", "cuenta": "account",
    "asistente": "assistant", "videojuegos": "games", "disponibilidad": "availability",
    "caracteristicas": "features", "genero": "genre", "historia": "story",
    "puzles": "puzzles", "rompecabezas": "puzzles",
}


def normalize(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value.casefold())
    return "".join(ch for ch in folded if not unicodedata.combining(ch))


def terms(value: str) -> set[str]:
    found = {word for word in re.findall(r"[a-z0-9]+", normalize(value))
             if len(word) >= 3 and word not in STOPWORDS}
    return found | {SPANISH_EQUIVALENTS[word] for word in found if word in SPANISH_EQUIVALENTS}


class MarkdownKnowledgeRetriever:
    """Retrieve only query-selected sections from two allowlisted Markdown files."""

    def __init__(self, directory: Path = KNOWLEDGE_DIR):
        self.directory = Path(directory)

    def _sections(self, filename: str):
        file = self.directory / filename
        if file.is_symlink() or not file.is_file():
            return []
        raw = file.read_bytes()
        if len(raw) > MAX_DOCUMENT_BYTES:
            raise ValueError("Knowledge document exceeds 128 KiB")
        doc = raw.decode("utf-8")
        headings = list(HEADER.finditer(doc))
        sections = []
        for index, heading in enumerate(headings):
            end = headings[index + 1].start() if index + 1 < len(headings) else len(doc)
            heading_text = heading.group(1).strip()
            section = doc[heading.start():end].strip()
            if filename == CATALOG:
                id_match = IDENTIFIER.search(heading_text)
                if not id_match:
                    continue
                title = IDENTIFIER.sub("", heading_text).strip()
                sections.append((title, section, int(id_match.group(1))))
            else:
                sections.append((heading_text, section, None))
        return sections

    def retrieve(self, query: str) -> list[Hit]:
        q_normal = normalize(query)
        query_terms = terms(query)
        catalog = self._sections(CATALOG)
        faqs = self._sections(FAQ)
        collection = bool(re.search(
            r"\b(?:juegos|videojuegos|games|titulos|catalogo|catalog)\b", q_normal))
        listing = bool(query_terms & {
            "lista", "listar", "listado", "list", "enumera", "enumerar",
            "muestra", "mostrar", "dame", "dime", "cuales", "disponibles",
        })
        # Query-local scope: "los cinco primeros" retrieves exactly five
        # sections, not the entire catalog or an arbitrary top-k selection.
        first_count = None
        count_words = {
            "uno": 1, "dos": 2, "tres": 3, "cuatro": 4,
            "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
            "nueve": 9, "diez": 10,
        }
        first_match = re.search(
            r"\b(?:los?\s+)?(\\d+|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)"
            r"\s+primer(?:os|as)?\s+(?:videojuegos|juegos|titulos|games)\b",
            q_normal)
        if first_match:
            raw_count = first_match.group(1)
            first_count = int(raw_count) if raw_count.isdigit() else count_words[raw_count]
        broad = (bool(re.search(r"\b45\b", q_normal))
                 or "catalogo completo" in q_normal
                 or (collection and bool(query_terms & WHOLE_CATALOG))
                 or (collection and "entre si" in q_normal)
                 or (collection and listing))
        selected_titles = [entry for entry in catalog if normalize(entry[0]) in q_normal
                           or str(entry[2]) in re.findall(r"\b\d{4}\b", q_normal)]
        if first_count is not None and collection:
            chosen = catalog[:first_count]
        elif broad:
            chosen = catalog
        elif selected_titles:
            chosen = selected_titles
        else:
            ranked = sorted(
                ((len(query_terms & terms(title)) * 5 +
                  len(query_terms & terms(section)), index, (title, section, game_id))
                 for index, (title, section, game_id) in enumerate(catalog)),
                key=lambda entry: (-entry[0], entry[1]))
            chosen = [entry[2] for entry in ranked[:2] if entry[0] > 0]
        hits = [
            Hit(id=f"{CATALOG}:{game_id}", source=CATALOG,
                content=section, similarity=1.0)
            for _, section, game_id in chosen
        ]
        # General business questions additionally retrieve pertinent FAQ entries.
        ranked_faqs = sorted(
            ((len(query_terms & terms(title)) * 4 +
              len(query_terms & terms(section)), index, section)
             for index, (title, section, _) in enumerate(faqs)),
            key=lambda entry: (-entry[0], entry[1]))
        # Catalog-only requests should not inject the general educational FAQ:
        # its "fictional store" phrasing can make models deny real demo data.
        if not (collection and hits):
            for score, index, section in ranked_faqs[:2 if not hits else 1]:
                if score > 0:
                    hits.append(Hit(id=f"{FAQ}:{index}", source=FAQ,
                                    content=section, similarity=1.0))
        return hits
