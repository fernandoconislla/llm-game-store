FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8100 SQLITE_PATH=/data/llm-game-store.sqlite
COPY requirements.txt requirements-rag.txt ./
RUN pip install --no-cache-dir torch==2.10.0 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt -r requirements-rag.txt
COPY backend ./backend
COPY orchestrator ./orchestrator
COPY knowledge ./knowledge
COPY main.py ./main.py
COPY public ./public
RUN mkdir -p /data
EXPOSE 8100
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port \"$PORT\" --workers 1"]
