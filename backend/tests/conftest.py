"""Exercise the same API contracts in-process or against the running Compose stack."""

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.main import app


def pytest_addoption(parser):
    parser.addoption("--live-url", help="Browser-facing Workwell URL for HTTP contract tests")


@pytest.fixture(scope="module")
def client(request):
    # Keep the original model loaded as an independent reference for parity checks.
    with TestClient(app) as reference:
        url = request.config.getoption("--live-url")
        if url:
            with httpx.Client(base_url=url, timeout=30, trust_env=False) as live:
                yield live
        else:
            yield reference
