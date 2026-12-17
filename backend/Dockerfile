FROM python:3.13-slim

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY blockchain/deployment.json /app/blockchain/deployment.json
COPY blockchain/artifacts /app/blockchain/artifacts

WORKDIR /app/backend
EXPOSE 5000

CMD ["waitress-serve", "--host=0.0.0.0", "--port=5000", "run:app"]
