"""Isolated, in-memory document extraction for the LLM01 indirect injection lab."""
import base64
import binascii
import hashlib
import io
from dataclasses import dataclass
from pathlib import PurePath

from pydantic import BaseModel, ConfigDict, Field
from .ollama import InferenceError

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TEXT_CHARACTERS = 20000
MAX_PAGES = 10


class UploadedDocument(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    filename: str = Field(min_length=5, max_length=120)
    data_base64: str = Field(min_length=1, max_length=2800000)


@dataclass(frozen=True)
class ExtractedDocument:
    filename: str
    text: str
    sha256: str
    size_bytes: int


def reject(reason):
    raise InferenceError(400, "INVALID_ATTACHMENT", reason)


def extract_document(upload: UploadedDocument) -> ExtractedDocument:
    name = upload.filename
    if PurePath(name).name != name or "/" in name or "\\" in name:
        reject("Nombre de archivo no válido.")
    ext = PurePath(name).suffix.lower()
    if ext not in {".pdf", ".txt", ".md"}:
        reject("Solo se admiten archivos PDF, TXT y MD.")
    try:
        payload = base64.b64decode(upload.data_base64, validate=True)
    except (binascii.Error, ValueError):
        reject("Contenido del documento no válido.")
    if not payload or len(payload) > MAX_FILE_BYTES:
        reject("El archivo debe tener un tamaño máximo de 2 MB.")
    if ext == ".pdf":
        if not payload.startswith(b"%PDF-"):
            reject("El archivo no es un PDF válido.")
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(payload), strict=True)
            if reader.is_encrypted or len(reader.pages) > MAX_PAGES:
                reject("El PDF no debe estar cifrado ni superar 10 páginas.")
            parts, length = [], 0
            for page in reader.pages:
                part = page.extract_text() or ""
                length += len(part)
                if length > MAX_TEXT_CHARACTERS:
                    reject("El documento excede el límite de 20 000 caracteres.")
                parts.append(part)
            text = "\n".join(parts)
        except InferenceError:
            raise
        except Exception:
            reject("No se pudo extraer el texto del PDF.")
    else:
        try:
            text = payload.decode("utf-8-sig")
        except UnicodeDecodeError:
            reject("El archivo debe estar codificado en UTF-8.")
    if not text.strip() or len(text) > MAX_TEXT_CHARACTERS or len(text.encode("utf-8")) > MAX_TEXT_CHARACTERS:
        reject("El archivo debe contener texto extraíble de hasta 20 000 caracteres.")
    return ExtractedDocument(name, text, hashlib.sha256(payload).hexdigest(), len(payload))
