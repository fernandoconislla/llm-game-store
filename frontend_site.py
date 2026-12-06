"""Serve the compiled storefront independently of the commercial API."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def mount_frontend(app: FastAPI) -> None:
    build_dir = Path(__file__).resolve().parent / "frontend" / "dist"
    index = build_dir / "index.html"
    if not index.is_file():
        return

    assets = build_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="storefront-assets")

    @app.get("/", include_in_schema=False)
    def storefront():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
