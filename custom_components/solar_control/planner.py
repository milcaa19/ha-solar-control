"""Pure planning and tariff helpers. No Home Assistant imports."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

Slot = tuple[float, float, float]  # start_epoch, end_epoch, price


def _epoch(v: Any) -> float | None:
    if isinstance(v, datetime):
        return v.timestamp()
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def _from_dicts(items: Iterable[Any]) -> list[Slot]:
    out: list[Slot] = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        start = _epoch(it.get("start") or it.get("start_time") or it.get("from") or it.get("datetime"))
        end = _epoch(it.get("end") or it.get("end_time") or it.get("till"))
        price = it.get("value", it.get("price", it.get("total")))
        if start is None or price is None:
            continue
        try:
            out.append((start, end if end is not None else start + 3600.0, float(price)))
        except (TypeError, ValueError):
            continue
    return out


def _from_numbers(values: list, day_start: float) -> list[Slot]:
    n = len(values)
    if n == 0:
        return []
    step = 86400.0 / (96 if n >= 96 else 48 if n >= 48 else 24)
    out = []
    for i, v in enumerate(values):
        try:
            out.append((day_start + i * step, day_start + (i + 1) * step, float(v)))
        except (TypeError, ValueError):
            pass
    return out


def parse_prices(attrs: dict, today_start: float) -> list[Slot]:
    """Understands Nordpool-like (raw_today/raw_tomorrow), dict lists and plain number lists."""
    slots: list[Slot] = []
    for key in ("raw_today", "raw_tomorrow", "prices", "forecast", "data"):
        v = attrs.get(key)
        if isinstance(v, list) and v and isinstance(v[0], dict):
            slots += _from_dicts(v)
    if not slots:
        for key, offset in (("today", 0.0), ("tomorrow", 86400.0)):
            v = attrs.get(key)
            if isinstance(v, list) and v:
                if isinstance(v[0], dict):
                    slots += _from_dicts(v)
                else:
                    slots += _from_numbers(v, today_start + offset)
    seen, out = set(), []
    for s in sorted(slots):
        if s[0] not in seen:
            seen.add(s[0])
            out.append(s)
    return out


def select_slots(now: float, departure: float, energy_kwh: float, power_w: float,
                 slots: list[Slot]) -> list[tuple[float, float]]:
    """Cheapest windows before departure that deliver energy_kwh at power_w.

    Time not covered by price data is planned last-minute ("standard" strategy): the car is
    warm at departure and the plan never depends on prices we do not know.
    """
    if energy_kwh <= 0 or power_w <= 0 or departure <= now:
        return []
    need = energy_kwh * 3_600_000.0 / power_w  # seconds
    cands: list[Slot] = []
    covered_end = now
    for s, e, p in slots:
        s2, e2 = max(s, now), min(e, departure)
        if e2 > s2:
            cands.append((s2, e2, p))
            covered_end = max(covered_end, e2)
    if covered_end < departure:
        cands.append((covered_end, departure, float("inf")))
    # cheapest first; among equal prices prefer later (battery warm, plans can still change)
    cands.sort(key=lambda c: (c[2], -c[0]))
    chosen: list[tuple[float, float]] = []
    left = need
    for s, e, _ in cands:
        if left <= 0:
            break
        take = min(e - s, left)
        chosen.append((e - take, e))  # use the end of a slot
        left -= take
    return sorted(chosen)


def active_in(now: float, chosen: list[tuple[float, float]]) -> bool:
    return any(s <= now < e for s, e in chosen)
