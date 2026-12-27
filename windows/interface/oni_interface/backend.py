"""The hook a separate adapter implements. See ADAPTER.md."""
from __future__ import annotations

from abc import ABC, abstractmethod


class BackendError(Exception):
    """An expected failure. The code and message are shown to the caller."""
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class Backend(ABC):
    # Any of: dig, ladder, tile, cancel, advance, reset
    capabilities = frozenset()

    @abstractmethod
    def describe(self):
        """{'source': str, 'synthetic': bool, 'timeModel': str}.

        Optional: 'camera': [x, y] to start at, and 'details': a dict that get_status shows
        as it is. Put only player-visible facts in details.
        """

    @abstractmethod
    def observe(self):
        """The current Observation of what the player can see."""

    @abstractmethod
    def submit(self, orders):
        """Place checked orders in the given order. Returns one Receipt per order."""

    def order_states(self):
        """{order_id: {'state': planned|in_progress|completed|cancelled, 'blocked': dict|None}}.

        Leave empty to have every state derived from observe().
        """
        return {}

    def cancel(self, order_ids):
        """Returns one Receipt per order, with status cancelled or rejected."""
        raise BackendError('not_supported', 'This source cannot cancel orders.')

    def pause(self):
        """Pause if needed. Returns the pause state after the call."""
        return self.observe().paused

    def advance(self, seconds, until):
        """Run, then pause. Returns {'elapsedSeconds', 'stopReason', 'events': [...]}."""
        raise BackendError('not_supported', 'This source cannot advance time.')

    def reset(self):
        raise BackendError('not_supported', 'This source cannot be reset.')

    def close(self):
        pass
