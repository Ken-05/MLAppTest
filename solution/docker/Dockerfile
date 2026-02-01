FROM python:3.11-slim
LABEL authors="kenny"

WORKDIR /app


COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt


COPY . .


CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "5000"]


#version: '3.8'
#
#services:
#  # The "Brain" - FastAPI Orchestrator
#  orchestrator:
#    build: .
#    ports:
#      - "5000:5000"
#    environment:
#      - MEMBER_DATA_URL=http://member_data:8000
#      - PREDICTION_URL=http://prediction:8001
#      - OFFER_URL=http://offer:8002
#    depends_on:
#      - member_data
#      - prediction
#      - offer
#
#
#  # The Mock External Apps (assuming they are in 'applications' folder)
#  member_data:
#    build:
#      context: .
#      dockerfile: ./applications/Dockerfile.member_data
#    ports:
#      - "8000:8000"
#
#  prediction:
#    build:
#      context: .
#      dockerfile: ./applications/Dockerfile.prediction
#    ports:
#      - "8001:8001"
#
#  offer:
#    build:
#      context: .
#      dockerfile: ./applications/Dockerfile.offer
#    ports:
#      - "8002:8002"