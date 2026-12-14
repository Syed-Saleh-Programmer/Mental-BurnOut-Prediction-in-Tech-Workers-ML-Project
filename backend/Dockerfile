FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LOKY_MAX_CPU_COUNT=2

WORKDIR /app

COPY backend/requirements.txt backend/requirements-lock.txt ./backend/
RUN python -m pip install -r backend/requirements.txt -c backend/requirements-lock.txt \
    && groupadd --system workwell \
    && useradd --system --gid workwell --no-create-home workwell

COPY backend/*.py ./backend/
COPY data/datasets/mental_health_burnout_tech_2026.csv ./data/datasets/
COPY data/models/turnover_pipeline.pkl ./data/models/
COPY data/demo/workplace_research.json ./data/demo/
COPY data/notebooks/Mental_burnut_and_turn_over_latest.ipynb ./data/notebooks/
COPY doc/research/*.pdf ./doc/research/
COPY doc/media/*.mp4 ./doc/media/

USER workwell
EXPOSE 8000

CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
