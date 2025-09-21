# Dockerfile
FROM python:3.12-slim

# Locale and timezone
ENV TZ=Asia/Tokyo
RUN apt-get update \
    && apt-get install -y tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
RUN mkdir -p data/log data/database/backups

ENV PYTHONPATH=/app/src

CMD ["python", "-m", "gmo_bot"]
