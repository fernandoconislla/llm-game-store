FROM node:24-bookworm-slim AS storefront
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm install --no-audit --no-fund
COPY frontend ./
COPY public /build/public
RUN npm run test && npm run build

FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8800 SQLITE_PATH=/data/llm-game-store.sqlite
COPY requirements.txt requirements-rag.txt ./
RUN pip install --no-cache-dir torch==2.10.0 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt -r requirements-rag.txt
COPY backend ./backend
COPY orchestrator ./orchestrator
COPY knowledge ./knowledge
COPY main.py frontend_site.py lab_fixtures.py ./
COPY --from=storefront /build/frontend/dist ./frontend/dist
COPY public ./public
RUN mkdir -p /data
EXPOSE 8800
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port \"$PORT\" --workers 1"]
