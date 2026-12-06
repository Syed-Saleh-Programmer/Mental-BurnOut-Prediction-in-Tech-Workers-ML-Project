"""Check the running Lab 13 app through both published HTTP entry points."""

import argparse
import json
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen


class AppDocument(HTMLParser):
    def __init__(self):
        super().__init__()
        self.has_root = False
        self.module = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "div" and attributes.get("id") == "root":
            self.has_root = True
        if tag == "script" and attributes.get("type") == "module" and attributes.get("src"):
            self.module = attributes["src"]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def fetch(base, path, payload=None):
    url = urljoin(f"{base.rstrip('/')}/", path)
    request = Request(url)
    if payload is not None:
        request.add_header("Content-Type", "application/json")
        request.data = json.dumps(payload).encode("utf-8")
    with urlopen(request, timeout=20) as response:
        return response.headers.get_content_type(), response.read()


def fetch_json(base, path, payload=None):
    content_type, body = fetch(base, path, payload)
    require(content_type == "application/json", f"{path} did not return JSON")
    return json.loads(body)


def verify(frontend, backend):
    health = fetch_json(backend, "/api/health")
    require(health["status"] == "ready" and health["model_loaded"], "FastAPI did not load the model")
    require(health["dataset_rows"] == 100_000, "FastAPI did not load the full dataset")
    require(health == fetch_json(frontend, "/api/health"), "The frontend proxy changed the health response")

    routes = ["/", "/research", "/application"]
    loaded_modules = set()
    for route in routes:
        content_type, body = fetch(frontend, route)
        document = AppDocument()
        document.feed(body.decode("utf-8"))
        require(content_type == "text/html" and document.has_root and document.module,
                f"{route} did not serve the React application")
        if document.module not in loaded_modules:
            asset_type, asset = fetch(frontend, urljoin(route, document.module))
            require("javascript" in asset_type and bool(asset), f"{document.module} failed to load")
            loaded_modules.add(document.module)

    catalog = fetch_json(frontend, "/api/workplace/catalog")
    model = next(row for row in catalog["models"] if row["id"] == "intention_catboost_full")
    sample = catalog["samples"][0]["id"]
    params = urlencode({"model": model["id"], "sample": sample})
    example = fetch_json(frontend, f"/api/workplace/example?{params}")
    require(example["model"] == model["id"] and example["sample"] == sample
            and 0 <= example["value"] <= 1 and example["factors"], "Model example is incomplete")
    sample_group = catalog["cohorts"][0]
    cohort = fetch_json(frontend, f"/api/workplace/cohort/{sample_group['id']}")
    require(cohort["n"] == sample_group["n"] and bool(cohort["signals"]), "Sample group is incomplete")
    result = {
        "frontend": frontend,
        "backend": backend,
        "health": health,
        "routes": routes,
        "models_available": len(catalog["models"]),
        "example": {"model": model["id"], "sample": sample, "estimate": example["value"],
                    "factor_count": len(example["factors"])},
        "sample_group": {"id": cohort["id"], "n": cohort["n"], "factor_count": len(cohort["signals"])},
    }
    if not catalog["guidance"]["configured"]:
        guidance = fetch_json(frontend, "/api/workplace/recommendations",
                              {"cohort": cohort["id"], "model": "openai/gpt-oss-20b"})
        require(guidance["source"] == "study" and guidance["status"] == "not_configured"
                and guidance["actions"], "Study-based recommendations are unavailable")
        result["recommendations"] = {"source": guidance["source"], "actions": len(guidance["actions"])}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend", default="http://127.0.0.1:5173")
    parser.add_argument("--backend", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    print(json.dumps(verify(args.frontend, args.backend), indent=2))
