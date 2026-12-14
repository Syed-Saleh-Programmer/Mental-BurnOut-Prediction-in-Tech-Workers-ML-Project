# Lab 13 · Workwell

The original Lab 13 run used FastAPI with React/Vite. Docker Compose now defaults to the [PHP backend](../backend-php/README.md). The table and recorded evidence below describe the original run.

| Component | Lab implementation |
| --- | --- |
| Frontend | React/Vite compiled with Node.js 24 and served by Nginx on container port 8080 |
| Backend | FastAPI on Python 3.12, serving the existing saved model, data and research examples on container port 8000 |
| Browser URL | [http://127.0.0.1:5173](http://127.0.0.1:5173) |
| Direct API | [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) |
| API routing | Nginx forwards browser requests under `/api/` and `/resources/` to `backend:8000` on the Compose network |
| Automated build | [GitHub Actions workflow](../.github/workflows/docker-build.yml) builds both images, starts both containers, and verifies the browser-facing HTTP routes and sample data |

## Native run

Use the [native development instructions](../README.md#development-frontend-and-backend-separately) to install Python and npm dependencies and run Vite and FastAPI in separate terminals. Then run the following from the repository root. Use `python3` if that is your local Python command.

```sh
python backend/scripts/verify_lab13.py
```

Open the frontend, select **Research perspective**, choose an intention-to-leave model and example, and inspect the estimate. Under **Application perspective**, choose a sample team and select **Get support ideas**. The supplied synthetic sample data and built-in study recommendations work without a Groq credential.

## Container run

For PHP, use the commands below. To reproduce the original FastAPI run, replace `docker compose` in each command with `docker compose -f compose.yaml -f compose.python.yaml`. The [PHP workflow](../.github/workflows/docker-php.yml) runs separately from the original FastAPI check.

Install [Docker Desktop for supported Windows versions](https://docs.docker.com/desktop/setup/install/windows-install/) or [Docker Engine with Compose v2 on Linux](https://docs.docker.com/engine/install/). Verify Docker is started using `docker version` and `docker compose version`. Stop the native terminals before reusing their ports.

```sh
docker compose config --quiet
docker compose up --build --wait
docker compose ps
python backend/scripts/verify_lab13.py
docker compose down
```

Use the frontend URL above while both services are up. If ports are already in use, copy `.env.example` to `.env`, change the published ports, and pass matching `--frontend` and `--backend` URLs to the smoke test. For optional Groq guidance, set `GROQ_API_KEY` in the local `.env` and recreate the backend. The frontend never receives this credential. Use `docker compose logs --no-color` to diagnose startup failures before stopping the containers.

## Original FastAPI evidence

| Check | Result |
| --- | --- |
| Native Windows run | The React frontend reached FastAPI through its Vite proxy. The model loaded all 100,000 dataset rows. The smoke test confirmed three frontend routes, 29 research model variants, a preloaded group of 240 records, and three study-based support ideas. |
| Local tests | 16 browser tests, 77 backend tests and 52 research tests passed. The Vite production build also passed. |
| Compose on Windows | Configuration passed with the standalone Compose CLI. Docker Desktop requires a newer build than this workstation’s Windows 11 build 22000, so image execution was verified on Linux. |
| Compose in CI | Both images built, both containers reported healthy, the same frontend-to-API smoke test passed, and the workflow removed both containers. |

The work is on the [Lab 13 branch](https://github.com/Syed-Saleh-Programmer/Mental-BurnOut-Prediction-in-Tech-Workers-ML-Project/tree/codex/lab-13). The [GitHub Actions run summary](https://github.com/Syed-Saleh-Programmer/Mental-BurnOut-Prediction-in-Tech-Workers-ML-Project/actions/runs/47696852105) and [captured CI output](lab13/github-actions.txt) record the verified container status and API response. Native browser captures and the HTTP smoke output are in the local `output/lab13/` folder.
