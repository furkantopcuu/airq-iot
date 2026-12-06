# airq-iot demo in one container: broker (Mosquitto, secured per run), edge, ingest, predictor,
# virtual fleet, API and dashboard. Build and run:  docker compose up --build
# The data and the trained models are downloaded on the first start into the mounted folders.
FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends mosquitto libgomp1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 10001 airq
WORKDIR /app

# dependencies first: this layer is cached until pyproject.toml changes
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[ml,iot,dash]"

COPY configs ./configs
COPY scripts ./scripts
COPY .streamlit ./.streamlit
COPY docker/entrypoint.sh /usr/local/bin/airq-entrypoint
RUN chmod +x /usr/local/bin/airq-entrypoint \
    && mkdir -p data models reports release \
    && chown -R airq:airq /app

USER airq
# the services listen on all interfaces INSIDE the container; docker-compose.yml publishes the two
# ports on the host's loopback only (the control panel has no login)
ENV AIRQ_API_HOST=0.0.0.0 \
    AIRQ_DASHBOARD_ADDRESS=0.0.0.0 \
    PYTHONUNBUFFERED=1
EXPOSE 8000 8501
ENTRYPOINT ["airq-entrypoint"]
