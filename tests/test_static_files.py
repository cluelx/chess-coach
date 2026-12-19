"""Regression for Windows hosts whose registry labels JavaScript as text/plain."""
import mimetypes
import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.static_files import WebStaticFiles


@pytest.fixture
def client(monkeypatch):
    mimetypes.init()
    for ext in WebStaticFiles.MEDIA_TYPES:
        monkeypatch.setitem(mimetypes.types_map, ext, "text/plain")
    app = FastAPI()
    app.mount("/static", WebStaticFiles(directory=Path(__file__).resolve().parents[1] / "web"))
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("path,expected", [
    ("academy/ui.js?v=2", "text/javascript"),
    ("js/app.js?v=2", "text/javascript"),
    ("vendor/chess.min.js", "text/javascript"),
    ("academy/shell.css?v=2", "text/css"),
    ("first-game/course.zh-CN.json", "application/json"),
    ("first-game/pieces/wK.svg", "image/svg+xml"),
    ("index.html", "text/html"),
])
def test_host_mime_overrides_do_not_break_assets(client, path, expected):
    response = client.get("/static/" + path)
    assert response.status_code == 200
    assert response.headers["content-type"].split(";")[0] == expected
    assert response.content


def test_cache_and_head_still_work(client):
    url = "/static/js/app.js?v=2"
    response = client.get(url)
    assert client.get(url, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    head = client.head(url)
    assert head.status_code == 200
    assert head.headers["content-type"].startswith("text/javascript")
    assert not head.content


def test_missing_files_still_return_404(client):
    assert client.get("/static/does-not-exist.js").status_code == 404


def test_every_entry_page_script_has_executable_type(client):
    html = client.get("/static/index.html").text
    scripts = re.findall(r'<script[^>]+src="([^"]+)"', html)
    assert len(scripts) > 20
    for script in scripts:
        response = client.get(script)
        assert response.status_code == 200, script
        assert response.headers["content-type"].startswith("text/javascript"), script
