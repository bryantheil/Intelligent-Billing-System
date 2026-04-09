from unittest.mock import patch

from fastapi.testclient import TestClient

import src.api as api


def setup_function() -> None:
    api._RUN_PREVIEW_CACHE.clear()


def test_preview_cache_eviction_returns_expired() -> None:
    client = TestClient(api.app)

    with patch.object(api, "_RUN_PREVIEW_CACHE_LIMIT", 2):
        with patch.object(api, "_now_seconds", return_value=1000):
            api._store_run_preview_source("run-1", "/tmp/a.pdf")
            api._store_run_preview_source("run-2", "/tmp/b.pdf")
            api._store_run_preview_source("run-3", "/tmp/c.pdf")

    response = client.post(
        "/profiles/ups/mappings/preview",
        json={
            "field_name": "customer_name",
            "aliases": ["Customer Name"],
            "run_id": "run-1",
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Preview context expired; please rerun."
    for context in api._RUN_PREVIEW_CACHE.values():
        assert "extracted_text" not in context


def test_preview_cache_ttl_returns_expired() -> None:
    client = TestClient(api.app)

    with patch.object(api, "_RUN_PREVIEW_CACHE_TTL_SECONDS", 1):
        with patch.object(api, "_now_seconds", return_value=1000):
            api._store_run_preview_source("run-ttl", "/tmp/ttl.pdf")

        with patch.object(api, "_now_seconds", return_value=1002):
            response = client.post(
                "/profiles/ups/mappings/preview",
                json={
                    "field_name": "customer_name",
                    "aliases": ["Customer Name"],
                    "run_id": "run-ttl",
                },
            )

    assert response.status_code == 404
    assert response.json()["detail"] == "Preview context expired; please rerun."
