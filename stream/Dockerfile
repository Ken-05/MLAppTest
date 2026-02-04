FROM python:3.11-slim
LABEL authors="kenny"

# Install build essentials for uvloop (C-extensions)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

## Optimize Python for production
#ENV PYTHONDONTWRITEBYTECODE=1 \
#    PYTHONUNBUFFERED=1 \
#    PYTHONOPTIMIZE=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY docker .

# Run with uvloop and httptools for max performance
# We use 1 worker per core or a fixed number to keep the loop hot
CMD ["uvicorn", "solution.app.main:app", "--host", "0.0.0.0", "--port", "5000", "--loop", "uvloop", "--http", "httptools", "--workers", "2"]

