"""Serve the built storefront, LevelUp, and isolated educational lab."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


BUILD_DIR = Path(__file__).resolve().parent / "frontend" / "dist"


def mount_frontend(app: FastAPI) -> None:
    index = BUILD_DIR / "index.html"
    if not index.is_file():
        return

    assets = BUILD_DIR / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="storefront-assets")

    lab = BUILD_DIR / "owasp-lab"
    if (lab / "index.html").is_file():
        app.mount("/owasp-lab", StaticFiles(directory=lab, html=True), name="owasp-lab")

    @app.get("/chat", include_in_schema=False)
    @app.get("/", include_in_schema=False)
    def storefront():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
