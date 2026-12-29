"""Regression tests for public transcript routes with malformed ticket ids.

Before the fix, /api/v1/transcripts/view/abc answered 422 (int path converter)
and the transcript page logged one console error per bad link. Malformed ids
must answer the same 404 JSON as an unknown or expired transcript.

Run:  python -m pytest tests/test_transcripts_bad_id.py -q
"""

from __future__ import annotations

import os
import sys
import tempfile
import types
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="opsroom-transcripts-test-")
os.environ["TRANSCRIPT_STORAGE_PATH"] = _TMP

try:
    import config  # noqa: F401
except Exception:  # pragma: no cover - bare dev shell
    cfg = types.ModuleType("config")
    cfg.TRANSCRIPT_RETENTION_DAYS = 14
    sys.modules["config"] = cfg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import transcripts  # noqa: E402

app = FastAPI()
app.include_router(transcripts.router)
client = TestClient(app)


def test_bad_id_view_is_404_json():
    for bad in ("abc", "12x", "-1", "1.5", "0x10", "none"):
        r = client.get(f"/api/v1/transcripts/view/{bad}")
        assert r.status_code == 404, (bad, r.status_code, r.text)
        body = r.json()
        assert body["ok"] is False and body["expired"] is True


def test_bad_id_pdf_is_404_json():
    r = client.get("/api/v1/transcripts/abc/pdf")
    assert r.status_code == 404, r.text
    assert r.json()["ok"] is False


def test_unknown_numeric_id_is_404_same_shape():
    r = client.get("/api/v1/transcripts/view/424242")
    assert r.status_code == 404
    assert r.json()["expired"] is True


def test_good_id_still_served():
    path = Path(_TMP) / "77.json"
    path.write_text('{"ticket_number": 77, "subject": "Test", "messages": []}', encoding="utf-8")
    r = client.get("/api/v1/transcripts/view/77")
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True
    r2 = client.get("/api/v1/transcripts/77/pdf")
    assert r2.status_code == 200
