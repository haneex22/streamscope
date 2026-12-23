import math
from collections import defaultdict

import numpy as np
from pydantic import BaseModel, ConfigDict, Field


class Event(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    service: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,31}$")
    ms: float = Field(ge=0, le=60000, allow_inf_nan=False)
    error: bool


def collapse(events, ts):
    groups = defaultdict(list)
    for e in events:
        groups[e.service].append(e)
    for service, rows in groups.items():
        yield (
            "api",
            service,
            ts,
            len(rows),
            sum(e.error for e in rows),
            math.fsum(e.ms for e in rows),
            max(e.ms for e in rows),
        )


def simulate(ts):
    rng = np.random.default_rng(ts)
    for i, service in enumerate(("gateway", "catalog", "orders", "payment")):
        n = int(
            (2100 - 300 * i) * (1 + 0.23 * math.sin(ts / 14 + i) + rng.normal(0, 0.05))
        )
        spike = (ts + i * 31) % 137 < 5
        mean = 67 + i * 22 + 14 * math.sin(ts / 9 + i) + rng.normal(0, 4)
        ms = rng.gamma(6, (mean + 260 * (spike and i % 2 == 0)) / 6, n)
        errors = rng.binomial(n, 0.085 if spike and i % 2 else 0.003 + i * 0.002)
        yield ("demo", service, ts, n, int(errors), float(ms.sum()), float(ms.max()))
