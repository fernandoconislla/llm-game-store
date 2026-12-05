FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8100 SQLITE_PATH=/data/llm-game-store.sqlite
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY orchestrator ./orchestrator
COPY main.py ./main.py
COPY public ./public
RUN mkdir -p /data
EXPOSE 8100
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port \"$PORT\" --workers 1"]
