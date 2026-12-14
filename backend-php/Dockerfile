# syntax=docker/dockerfile:1
# Convert the trusted pickle once. The serving image needs neither Python nor the pickle.
FROM python:3.12-slim-bookworm AS assets
ENV PYTHONDONTWRITEBYTECODE=1 LOKY_MAX_CPU_COUNT=2 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements-lock.txt backend/
RUN python -m pip install -r backend/requirements.txt -c backend/requirements-lock.txt
COPY backend/*.py backend/
COPY data/datasets/mental_health_burnout_tech_2026.csv data/datasets/
COPY data/models/turnover_pipeline.pkl data/models/
COPY data/demo/workplace_research.json data/demo/
COPY data/notebooks/Mental_burnut_and_turn_over_latest.ipynb data/notebooks/
COPY doc/research/*.pdf doc/research/
COPY doc/media/*.mp4 doc/media/
COPY backend-php/export.py backend-php/
RUN python backend-php/export.py

# Optional CI client. The reference service is used only to check the live HTTP results.
FROM assets AS contracts
COPY backend/requirements-dev.txt backend/
RUN python -m pip install -r backend/requirements-dev.txt -c backend/requirements-lock.txt
COPY backend/tests/*.py backend/tests/
ENTRYPOINT ["python", "-m", "pytest", "-q", "backend/tests"]

FROM composer:2 AS composer
FROM php:8.4-apache-bookworm AS php
RUN apt-get update && apt-get install -y --no-install-recommends libzip-dev \
    && docker-php-ext-install zip \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend-php

FROM php AS verified
COPY --from=composer /usr/bin/composer /usr/local/bin/composer
COPY backend-php/composer.json backend-php/composer.lock ./
RUN composer validate --no-check-publish \
    && composer install --no-dev --prefer-dist --no-interaction --no-scripts --no-plugins --no-progress
COPY backend-php/src/ src/
COPY backend-php/public/ public/
COPY backend-php/tests/ tests/
COPY --from=assets /app/backend-php/build/ build/
RUN find src public tests -name '*.php' -exec php -l {} + \
    && php tests/parity.php \
    && php tests/store.php \
    && rm build/parity.json

FROM php AS runtime
COPY backend-php/apache.conf /etc/apache2/sites-available/000-default.conf
COPY backend-php/workwell.ini /usr/local/etc/php/conf.d/workwell.ini
RUN sed -i 's/^Listen 80$/Listen 8000/' /etc/apache2/ports.conf \
    && a2disconf other-vhosts-access-log \
    && mkdir -p /var/run/apache2 /var/lock/apache2 \
    && chown www-data:www-data /var/run/apache2 /var/lock/apache2
COPY --from=verified /app/backend-php/vendor/ vendor/
COPY --from=verified /app/backend-php/src/ src/
COPY --from=verified /app/backend-php/public/ public/
COPY --from=verified /app/backend-php/build/ build/
COPY --from=assets /app/data/demo/ /app/data/demo/
COPY --from=assets /app/data/notebooks/ /app/data/notebooks/
COPY --from=assets /app/doc/ /app/doc/
USER www-data
RUN apache2ctl configtest
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=4s --start-period=15s --retries=12 \
    CMD ["php", "-r", "exit(@file_get_contents('http://127.0.0.1:8000/api/health') === false ? 1 : 0);"]
CMD ["apache2-foreground"]
