FROM python:3.12-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client-17 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -r -u 10001 acharya && mkdir -p /var/backups/acharya && chown acharya /var/backups/acharya
COPY . .
USER acharya
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
