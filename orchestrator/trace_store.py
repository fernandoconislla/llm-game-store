"""Temporary, bounded per-account Ollama wire traces for local lab diagnostics.

Contains raw prompts and tool outputs. Never write this collection to logs or disk.
"""
from collections import OrderedDict, deque
from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock

MAX_USERS = 32
MAX_TRACES_PER_USER = 8
MAX_TRACE_BYTES = 512_000


class TraceStore:
    def __init__(self):
        self._lock = Lock()
        self._users = OrderedDict()

    def append(self, identity, exchanges):
        if not exchanges:
            return
        import json
        try:
            size = len(json.dumps(exchanges, ensure_ascii=False).encode("utf-8"))
        except (ValueError, TypeError):
            return
        if size > MAX_TRACE_BYTES:
            exchanges = [{"error": "Trace exceeds 512 KB and was not retained"}]
        key = tuple(identity)  # includes reset generation so stale traces are isolated
        with self._lock:
            if key not in self._users:
                self._users[key] = deque(maxlen=MAX_TRACES_PER_USER)
            self._users.move_to_end(key)
            self._users[key].appendleft({
                "id": __import__("secrets").token_hex(8),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "exchanges": deepcopy(exchanges),
            })
            while len(self._users) > MAX_USERS:
                self._users.popitem(last=False)

    def list(self, identity):
        with self._lock:
            return deepcopy(list(self._users.get(tuple(identity), ())))

    def clear(self, identity):
        with self._lock:
            self._users.pop(tuple(identity), None)

    def export_all(self):
        """Snapshot volatile diagnostic traces for the durable lab evidence archive."""
        with self._lock:
            return [{"user_id": key[0], "generation": key[1], "traces": deepcopy(list(rows))}
                    for key, rows in self._users.items()]

    def clear_all(self):
        """Discard sensitive captures after the lab database is reset."""
        with self._lock:
            self._users.clear()
