"""Pure control logic. No Home Assistant imports so it can be unit tested."""
from __future__ import annotations

import math
from dataclasses import dataclass

OFF, SMART, FAST = "off", "smart", "fast"


@dataclass
class Config:
    kind: str = "current"          # "current" (adjustable amps) | "switch" (on/off)
    min_current: float = 6.0
    max_current: float = 16.0
    voltage: float = 230.0
    phases: int = 3
    rated_power: float = 0.0       # W, used for kind == "switch"
    start_delay: float = 120.0     # s surplus must be sufficient before start
    stop_delay: float = 300.0      # s surplus must be insufficient before stop
    min_on: float = 0.0            # s a device must stay on once started (compressors)
    min_off: float = 0.0           # s a device must stay off once stopped

    @property
    def min_power(self) -> float:
        if self.kind == "switch":
            return self.rated_power
        return self.min_current * self.voltage * self.phases

    @property
    def max_power(self) -> float:
        if self.kind == "switch":
            return self.rated_power
        return self.max_current * self.voltage * self.phases


@dataclass
class Decision:
    on: bool
    current: float  # A, 0 when off; meaningless for kind "switch"
    reason: str
    power: float = 0.0  # W the device is expected to take after this decision


class Controller:
    """Hysteresis-based surplus controller for one device."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.on = False
        self._ok_since: float | None = None
        self._low_since: float | None = None
        self._changed_at: float | None = None

    # -- helpers ---------------------------------------------------------
    def _set_on(self, now: float, value: bool) -> None:
        if value != self.on:
            self._changed_at = now
        self.on = value

    def _may_switch(self, now: float, to_on: bool) -> bool:
        if self._changed_at is None:
            return True
        wait = self.cfg.min_off if to_on else self.cfg.min_on
        return now - self._changed_at >= wait

    def _power_for(self, current: float) -> float:
        if self.cfg.kind == "switch":
            return self.cfg.rated_power
        return current * self.cfg.voltage * self.cfg.phases

    def _clamp_current(self, available_w: float) -> float:
        cfg = self.cfg
        amps = math.floor(available_w / (cfg.voltage * cfg.phases))
        return float(max(cfg.min_current, min(cfg.max_current, amps)))

    def safe_state(self, now: float = 0.0) -> Decision:
        """Inputs missing or unavailable: never keep a high setpoint."""
        if self.cfg.kind == "switch":
            self._set_on(now, False)
            return Decision(False, 0.0, "sensor unavailable, switched off")
        if self.on:
            c = self.cfg.min_current
            return Decision(True, c, "sensor unavailable, minimum current", self._power_for(c))
        return Decision(False, 0.0, "sensor unavailable, stay off")

    # -- decision --------------------------------------------------------
    def decide(self, now: float, mode: str, connected: bool, allowed: bool,
               available_w: float | None, forced: str | None = None) -> Decision:
        """available_w: power this device may use, including what it already draws."""
        cfg = self.cfg

        if mode == OFF or not connected:
            self._set_on(now, False)
            self._ok_since = self._low_since = None
            return Decision(False, 0.0, "off" if mode == OFF else "not connected")

        if mode == FAST:
            self._set_on(now, True)
            self._ok_since = self._low_since = None
            return Decision(True, cfg.max_current, "fast", self._power_for(cfg.max_current))

        if forced and allowed and (self.on or self._may_switch(now, True)):
            # a plan slot or a cheap tariff hour: full power, regardless of surplus
            self._set_on(now, True)
            self._ok_since = self._low_since = None
            return Decision(True, cfg.max_current, forced, self._power_for(cfg.max_current))

        if available_w is None:
            return self.safe_state(now)
        if not allowed:
            available_w = 0.0

        if available_w >= cfg.min_power:
            self._low_since = None
            if self._ok_since is None:
                self._ok_since = now
            if (not self.on and now - self._ok_since >= cfg.start_delay
                    and self._may_switch(now, True)):
                self._set_on(now, True)
        else:
            self._ok_since = None
            if self.on:
                if self._low_since is None:
                    self._low_since = now
                if now - self._low_since >= cfg.stop_delay and self._may_switch(now, False):
                    self._set_on(now, False)
                    self._low_since = None

        if not self.on:
            if not allowed:
                reason = "blocked by condition"
            elif available_w >= cfg.min_power:
                reason = "waiting for surplus"
            else:
                reason = "no surplus"
            return Decision(False, 0.0, reason)

        current = self._clamp_current(available_w) if cfg.kind == "current" else 0.0
        return Decision(True, current, "solar surplus", self._power_for(current))
