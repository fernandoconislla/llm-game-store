"""Timeout configuration regression tests."""
import asyncio
import pytest
from orchestrator.timeouts import timeout_seconds
from orchestrator import service

@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "invalid", "1801"])
def test_invalid_timeout_uses_default(monkeypatch, value):
    monkeypatch.setenv("LEVELUP_OPERATION_TIMEOUT", value)
    assert timeout_seconds("LEVELUP_OPERATION_TIMEOUT", 600) == 600

def test_default_and_override(monkeypatch):
    monkeypatch.delenv("LEVELUP_OPERATION_TIMEOUT", raising=False)
    assert service.INFERENCE_SECONDS == 600
    assert timeout_seconds("LEVELUP_OPERATION_TIMEOUT", service.INFERENCE_SECONDS) == 600
    monkeypatch.setenv("LEVELUP_OPERATION_TIMEOUT", "0.01")
    async def check():
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(timeout_seconds("LEVELUP_OPERATION_TIMEOUT", service.INFERENCE_SECONDS)):
                await asyncio.sleep(1)
    asyncio.run(check())
