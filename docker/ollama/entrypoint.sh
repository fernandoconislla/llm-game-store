#!/bin/sh
# Start the local Ollama daemon and provision only the configured missing model.
set -eu
export OLLAMA_HOST=0.0.0.0:11434
model=${OLLAMA_MODEL:-mistral:7b}
ready=/tmp/llm-game-store-model-ready
rm -f "$ready"
ollama serve &
server=$!
worker=
shutdown() {
    trap - TERM INT
    if [ -n "$worker" ]; then kill "$worker" 2>/dev/null || true; fi
    kill "$server" 2>/dev/null || true
    wait "$server" 2>/dev/null || true
    rm -f "$ready"
    exit 0
}
trap shutdown TERM INT
# Client must connect to loopback, not the wildcard listening address.
export OLLAMA_HOST=127.0.0.1:11434
attempt=0
until ollama list >/dev/null 2>&1; do
    kill -0 "$server" 2>/dev/null || exit 1
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 60 ]; then echo "Ollama startup timed out" >&2; kill "$server"; wait "$server" || true; exit 1; fi
    sleep 1
done
if ! ollama show "$model" >/dev/null 2>&1; then
    echo "Provisioning local model: $model"
    ollama pull "$model" &
    worker=$!
    if ! wait "$worker"; then
        echo "Model provisioning failed; restart Ollama to retry." >&2
        kill "$server" 2>/dev/null || true
        wait "$server" || true
        exit 1
    fi
    worker=
fi
if ! ollama show "$model" >/dev/null 2>&1; then
    kill "$server" 2>/dev/null || true
    wait "$server" || true
    exit 1
fi
touch "$ready"
echo "Local model available: $model"
wait "$server"
