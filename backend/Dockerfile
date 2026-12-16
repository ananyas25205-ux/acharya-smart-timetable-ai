FROM python:3.12-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client-17 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -r -u 10001 acharya && mkdir -p /var/backups/acharya && chown acharya /var/backups/acharya
COPY . .
RUN sed -i 's/\r$//' /app/backend/start.sh && chmod +x /app/backend/start.sh
USER acharya
CMD ["sh","/app/backend/start.sh"]
