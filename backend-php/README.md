# Workwell PHP API

For GitHub-hosted builds and an AWS console deployment, follow the [AWS guide](../doc/AWS.md). This path does not require Docker on your computer.

Run these commands from the repository root. Docker Engine with Linux containers and Compose v2 is enough for the application. Keep the supplied `data/` and `doc/` assets in place.

## Start Workwell

```sh
docker compose config --quiet
docker compose up --build --wait
docker compose ps
```

- [Frontend](http://127.0.0.1:5173) serves React through Nginx and forwards API requests to `backend:8000`.
- [Health](http://127.0.0.1:8000/api/health) checks model loading and the research row count.
- [Swagger UI](http://127.0.0.1:8000/docs) and [ReDoc](http://127.0.0.1:8000/redoc) use the shared [OpenAPI contract](http://127.0.0.1:8000/openapi.json).

To run only the PHP service, use `docker compose up --build --wait backend`. For a standalone image, keep the repository root as the build context.

```sh
docker build -f backend-php/Dockerfile -t workwell-php .
docker run --rm --tmpfs /tmp:rw,noexec,nosuid,nodev,size=512m,mode=1777 -p 127.0.0.1:8000:8000 workwell-php
```

Use `docker compose logs backend` for diagnostics. Run `docker compose down` to stop the stack. Temporary HR workspaces disappear when the backend container stops.

## Configuration

For custom settings, copy [.env.example](../.env.example) to `.env` at the repository root. Recreate the services with `docker compose up --build --wait` after changes.

| Setting | Default | Use |
| --- | --- | --- |
| `WORKWELL_FRONTEND_PORT` | 5173 | Browser port on loopback |
| `WORKWELL_BACKEND_PORT` | 8000 | Direct API port on loopback |
| `WORKWELL_ALLOWED_ORIGINS` | localhost and 127.0.0.1 on port 5173 | Comma-separated frontend origins for cross-origin requests |
| `GROQ_API_KEY` | Empty | Optional server-side guidance using aggregate synthetic study data |

The app has no authentication. Use synthetic data on a trusted local machine. Keep the memory mounts when running with Docker. PHP uses a separate temporary SQLite database under `/tmp/workwell` shared by Apache workers in one container. It holds up to 12 combined imports and analyses. Reads renew a 30-minute inactivity period. HR requests and health probes prune expired entries. Outside Docker, PHP's normal temporary directory may be disk-backed and survive a restart.

## What the image builds

1. Python 3.12 installs the existing constrained dependencies. [export.py](export.py) reads the trusted local pickle and dataset, exports one-hot feature order, tree splits, leaf values and calibration knots, and creates a read-only research database. It reuses the project's questionnaire, field metadata, study contexts and OpenAPI definition. Rebuild after changing these sources.
2. Composer installs the locked OpenSpout dependency. The PHP build checks syntax and verifies model outputs and workspace retention. An unsupported model structure or a prediction mismatch stops the build.
3. Apache runs as `www-data` on port 8000. Only `public/` is the document root. All API requests, including model scoring, imports, exports, assessments, and guidance, run in PHP. The runtime image excludes Python, the pickle, the original employee CSV, and the test client.

## Tests and fallback

[PHP Docker CI](../.github/workflows/docker-php.yml) runs on pushes, pull requests to main and manual dispatch. It builds and starts the stack, checks health, exercises the API and Nginx proxy, and tears down the containers. It does not publish images or deploy a service.

For the same PHP runtime checks locally, run `docker compose exec -T backend php` with [tests/runtime.php](tests/runtime.php) on standard input. The checks assume the default ports and allowed origins.

```powershell
Get-Content -Raw backend-php/tests/runtime.php | docker compose exec -T backend php
```

With the existing Python development dependencies installed, run the shared contracts against the frontend proxy. Leave the optional provider key unset for deterministic offline guidance.

```sh
python backend/scripts/verify_lab13.py
python -m pytest -q backend/tests --live-url=http://127.0.0.1:5173
```

To switch to the [original FastAPI stack](../backend/Dockerfile), stop PHP first. Both configurations use the same ports and service names.

```sh
docker compose down
docker compose -f compose.yaml -f compose.python.yaml up --build --wait
docker compose -f compose.yaml -f compose.python.yaml down
```
