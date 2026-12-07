"""Bounded, process-local admission for expensive LevelUp requests."""
from collections import deque
from time import monotonic

from .ollama import InferenceError


class InferenceBudget:
    """A rolling budget shared across one account's conversations.

    Called only from the event loop under the existing single-flight lock.
    Entries expire, and saturation never evicts an active account's budget.
    """
    def __init__(self, *, limit=8, window=60, max_accounts=512, clock=monotonic):
        self.limit = limit
        self.window = window
        self.max_accounts = max_accounts
        self.clock = clock
        self.events = deque()
        self.counts = {}

    def charge(self, account_id):
        now = self.clock()
        while self.events and self.events[0][0] + self.window <= now:
            _, expired = self.events.popleft()
            remaining = self.counts[expired] - 1
            if remaining:
                self.counts[expired] = remaining
            else:
                del self.counts[expired]

        count = self.counts.get(account_id, 0)
        if count >= self.limit or (not count and len(self.counts) >= self.max_accounts):
            # One conservative fixed retry value avoids an additional scan.
            raise InferenceError(
                429, "AI_RATE_LIMIT", "LevelUp's request limit was reached. Try again shortly.",
                retry_after=self.window,
            )
        self.counts[account_id] = count + 1
        self.events.append((now, account_id))
