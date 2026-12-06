# Lab 13 · Workwell

The Lab 13 manual calls for a local frontend-to-backend request, separate Docker images, a Docker Compose run, a push to GitHub, automated builds, and evidence for the paper. This project uses **FastAPI** and **React/Vite** in place of the manual’s example frameworks, at the project owner’s request.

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

Install [Docker Desktop for supported Windows versions](https://docs.docker.com/desktop/setup/install/windows-install/) or [Docker Engine with Compose v2 on Linux](https://docs.docker.com/engine/install/). Verify Docker is started using `docker version` and `docker compose version`. Stop the native terminals before reusing their ports.

```sh
docker compose config --quiet
docker compose up --build --wait
docker compose ps
python backend/scripts/verify_lab13.py
docker compose down
```

Use the frontend URL above while both services are up. If ports are already in use, copy `.env.example` to `.env`, change the published ports, and pass matching `--frontend` and `--backend` URLs to the smoke test. For optional Groq guidance, set `GROQ_API_KEY` in the local `.env` and recreate the backend. The frontend never receives this credential. Use `docker compose logs --no-color` to diagnose startup failures before stopping the containers.

## Evidence

The native smoke test verified the model and all 100,000 dataset rows, the three frontend routes, FastAPI responses through the Vite proxy, an example from the 29 available research model variants, a preloaded group with 240 records, and three built-in support ideas. Docker Desktop requires a newer Windows build than the local 21H2 build 22000. The separate-image build and Compose run are built into the Linux GitHub Actions workflow, whose run summary records the container and HTTP results.
