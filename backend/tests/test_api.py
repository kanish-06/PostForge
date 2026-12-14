"""API contract tests."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_platforms_returns_metadata_in_display_order(client: TestClient) -> None:
    response = client.get("/api/platforms")

    assert response.status_code == 200
    platforms = response.json()["platforms"]
    assert [platform["id"] for platform in platforms] == ["x", "linkedin", "instagram"]
    assert platforms[0] == {
        "id": "x",
        "label": "X",
        "max_chars": 280,
        "target_chars": [180, 260],
        "hashtags": [1, 2],
    }
    assert platforms[1]["max_chars"] == 3000
    assert platforms[2]["hashtags"] == [5, 8]


def test_invalid_platforms_return_422(client: TestClient) -> None:
    response = client.post(
        "/api/generate",
        json={
            "url": "https://example.com/article",
            "article_text": None,
            "platforms": ["myspace"],
        },
    )

    assert response.status_code == 422


def test_duplicate_platforms_return_422(client: TestClient) -> None:
    response = client.post(
        "/api/generate",
        json={
            "url": "https://example.com/article",
            "article_text": None,
            "platforms": ["x", "x"],
        },
    )

    assert response.status_code == 422


def test_openapi_exposes_contracts(client: TestClient) -> None:
    openapi = client.get("/openapi.json").json()

    assert "/api/platforms" in openapi["paths"]
    assert "GenerateRequest" in openapi["components"]["schemas"]
    assert "GenerateResponse" in openapi["components"]["schemas"]
    assert "PlatformsResponse" in openapi["components"]["schemas"]
    assert "ErrorResponse" in openapi["components"]["schemas"]
