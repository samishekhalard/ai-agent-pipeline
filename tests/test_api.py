"""Integration tests for the FastAPI agent."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agent.main import app

client = TestClient(app)


def test_health_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "ai-agent-pipeline"


def test_classify_endpoint():
    payload = {
        "filename": "contract.txt",
        "content": "This agreement is entered into by the parties hereby.",
    }
    response = client.post("/classify", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["label"] in {"legal", "financial", "technical", "general"}
    assert 0.0 <= body["confidence"] <= 1.0


def test_summarize_endpoint_returns_non_empty():
    payload = {
        "filename": "note.txt",
        "content": (
            "The quarterly report shows revenue growth. "
            "Operating expenses increased slightly. Profit margins remain strong."
        ),
    }
    response = client.post("/summarize", json=payload)
    assert response.status_code == 200
    assert response.json()["summary"].strip() != ""


def test_extract_entities_endpoint():
    payload = {
        "filename": "doc.txt",
        "content": "Email team@example.com or visit https://example.com on 2026-01-01.",
    }
    response = client.post("/extract-entities", json=payload)
    assert response.status_code == 200
    labels = {e["label"] for e in response.json()}
    assert {"EMAIL", "URL", "DATE"}.issubset(labels)


def test_process_endpoint_persists_and_lists():
    payload = {
        "filename": "earnings.txt",
        "content": (
            "Quarterly earnings report. Revenue USD 5M, dividend $0.10. "
            "Audit complete. Fiscal year closes December 31 2026."
        ),
    }
    process = client.post("/process", json=payload)
    assert process.status_code == 200
    body = process.json()
    assert body["id"] is not None
    assert body["classification"]["label"] in {"financial", "general", "legal", "technical"}
    assert body["processing_time_ms"] >= 0
    assert isinstance(body["entities"], list)

    listed = client.get("/results")
    assert listed.status_code == 200
    ids = [r["id"] for r in listed.json()["results"]]
    assert body["id"] in ids

    one = client.get(f"/results/{body['id']}")
    assert one.status_code == 200
    assert one.json()["filename"] == "earnings.txt"


def test_missing_result_returns_404():
    response = client.get("/results/999999")
    assert response.status_code == 404


def test_process_rejects_empty_content():
    response = client.post("/process", json={"filename": "x.txt", "content": ""})
    assert response.status_code == 422
