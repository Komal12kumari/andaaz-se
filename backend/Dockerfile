# Build from the repository root (docker compose does this): the image needs sample-data/.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DATA_DIR=/srv/data SAMPLE_DATA_PATH=/srv/sample-data/recipes.json
WORKDIR /srv
COPY backend/requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home app && mkdir /srv/data && chown app /srv/data
COPY backend/app ./app
COPY sample-data ./sample-data
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
