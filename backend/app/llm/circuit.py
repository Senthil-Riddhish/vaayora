"""Circuit breaker: after repeated 429/5xx a model is skipped for a while."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

FAILURES_TO_OPEN = 3
COOLDOWN_S = 300.0


@dataclass
class CircuitBreaker:
    failures_to_open: int = FAILURES_TO_OPEN
    cooldown_s: float = COOLDOWN_S
    clock: Callable[[], float] = time.monotonic
    _failures: dict[str, int] = field(default_factory=dict)
    _open_until: dict[str, float] = field(default_factory=dict)

    def is_open(self, name: str) -> bool:
        until = self._open_until.get(name)
        if until is None:
            return False
        if self.clock() >= until:
            # Half-open: allow the next call; one more failure re-opens it at once.
            del self._open_until[name]
            self._failures[name] = self.failures_to_open - 1
            return False
        return True

    def record_success(self, name: str) -> None:
        self._failures.pop(name, None)
        self._open_until.pop(name, None)

    def record_failure(self, name: str) -> None:
        count = self._failures.get(name, 0) + 1
        self._failures[name] = count
        if count >= self.failures_to_open:
            self._open_until[name] = self.clock() + self.cooldown_s
