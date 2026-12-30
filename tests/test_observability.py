"""Tests for request ids, security headers and logging."""

import logging

from fastapi.testclient import TestClient

from app.core.logging import configure_logging
from app.db.rate_limit import describe
from app.main import app


def test_each_response_has_its_own_id_and_security_headers() -> None:
    client = TestClient(app)
    first, second = client.get("/api/health"), client.get("/api/health")
    assert first.headers["x-request-id"] != second.headers["x-request-id"]
    assert first.headers["x-content-type-options"] == "nosniff"
    assert first.headers["x-frame-options"] == "DENY"


def test_request_line_is_logged_without_the_query(caplog) -> None:
    with caplog.at_level(logging.INFO, logger="app.requests"):
        TestClient(app).get("/api/health?secret=123")
    assert "GET /api/health -> 200" in caplog.text
    assert "123" not in caplog.text.split("app.requests")[-1].split("->")[0]


def test_log_lines_carry_a_request_id(capsys) -> None:
    root = logging.getLogger()
    previous_handlers, previous_level = root.handlers[:], root.level
    try:
        configure_logging("INFO")
        logging.getLogger("app.test").info("hello")
        assert "| - | app.test | hello" in capsys.readouterr().err
    finally:
        root.handlers, root.level = previous_handlers, previous_level


def test_waiting_times_are_readable() -> None:
    assert [describe(30), describe(600), describe(7200)] == [
        "30 seconds",
        "10 minutes",
        "2 hours",
    ]
