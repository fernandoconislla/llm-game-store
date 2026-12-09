"""Bounded operator-configured inference timing."""
import math
import os

def timeout_seconds(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except ValueError:
        return default
    return value if math.isfinite(value) and 0 < value <= 1800 else default
