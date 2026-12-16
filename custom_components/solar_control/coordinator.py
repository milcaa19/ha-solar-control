"""Site coordinator: reads HA states, shares the surplus between devices by priority."""
from __future__ import annotations

import logging
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from homeassistant.util import dt as dt_util

from . import controller as ctl
from . import planner
from .const import (
    CONF_ALLOW_ENTITY, CONF_CHEAP, CONF_CHEAP_LIMIT, CONF_PRICE_ENTITY, CONF_BATTERY_PRIORITY_SOC, CONF_BATTERY_SOC, CONF_CONNECTED_STATES,
    CONF_CONNECTOR, CONF_CURRENT_ENTITY, CONF_ENABLE_ENTITY, CONF_ENABLE_OFF, CONF_ENABLE_ON,
    CONF_GRID_INVERT, CONF_GRID_POWER, CONF_KIND, CONF_LOAD_POWER, CONF_MAX_CURRENT,
    CONF_MIN_CURRENT, CONF_MIN_OFF, CONF_MIN_ON, CONF_PHASES, CONF_PRIORITY, CONF_RATED_POWER,
    CONF_RESIDUAL, CONF_START_DELAY, CONF_STOP_DELAY, CONF_VOLTAGE, DEFAULT_CONNECTED_STATES,
    DEFAULT_ENABLE_OFF, DEFAULT_ENABLE_ON, DOMAIN, KIND_CURRENT, KIND_SWITCH, MODE_FAST, MODE_OFF,
    MODE_SMART, UPDATE_INTERVAL_SECONDS, CONF_BATTERY_DISCHARGE_POSITIVE, CONF_BATTERY_POWER,
    CONF_PV_POWER, RECONCILE_GRACE_SECONDS, CONF_PV_AVAILABLE, BATTERY_FULL_SOC,
)

_LOGGER = logging.getLogger(__name__)
_BAD = ("unknown", "unavailable", "none", "")


@dataclass
class Device:
    subentry_id: str
    title: str
    c: dict
    controller: ctl.Controller
    mode: str = MODE_OFF
    last_applied: tuple | None = None
    last_apply_ts: float = 0.0        # monotonic time of our last command
    last_error: str | None = None
    # charging plan (energy by departure)
    plan_active: bool = False
    plan_repeat: bool = False
    plan_time: dtime | None = None
    plan_energy: float = 0.0          # kWh still to deliver when the plan was set
    plan_departure: float | None = None  # epoch of the next departure
    plan_delivered: float = 0.0       # kWh delivered since the plan started
    plan_slots: list = field(default_factory=list)
    plan_status: str = "inactive"
    last_ts: float | None = None
    priority: int = 5                 # runtime value (number entity); the config value is the default
    hvac_mode: str = "heat"           # climate devices: what to switch on (select entity)
    target_temp: float | None = None  # climate devices: temperature to set when started
    test_minutes: int = 5             # length of the consumption measurement
    test: dict | None = None          # running measurement
    last_test: dict | None = None     # result of the last measurement
    solar_share: int = 100            # % of the power that must come from surplus; the rest may come from the battery


def _controller(c: dict) -> ctl.Controller:
    return ctl.Controller(ctl.Config(
        kind=c[CONF_KIND],
        min_current=c.get(CONF_MIN_CURRENT, 6), max_current=c.get(CONF_MAX_CURRENT, 16),
        voltage=c.get(CONF_VOLTAGE, 230), phases=int(c.get(CONF_PHASES, 3)),
        rated_power=c.get(CONF_RATED_POWER, 0),
        start_delay=c.get(CONF_START_DELAY, 120), stop_delay=c.get(CONF_STOP_DELAY, 300),
        min_on=c.get(CONF_MIN_ON, 0), min_off=c.get(CONF_MIN_OFF, 0),
    ))


class SolarControlCoordinator(DataUpdateCoordinator):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN,
                         update_interval=timedelta(seconds=UPDATE_INTERVAL_SECONDS))
        self.entry = entry
        self.site = {**entry.data, **entry.options}
        self.devices: dict[str, Device] = {}
        for sid, sub in entry.subentries.items():
            data = dict(sub.data)
            self.devices[sid] = Device(sid, sub.title, data, _controller(data),
                                       priority=int(data.get(CONF_PRIORITY, 5)))
        self._load_hist: deque = deque(maxlen=18)   # (monotonic ts, house load W), about 3 minutes
        self.battery_priority_soc: float = float(self.site.get(CONF_BATTERY_PRIORITY_SOC) or 0)

    # -- state helpers ---------------------------------------------------
    def _float(self, entity_id: str | None) -> float | None:
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        if st is None or str(st.state).lower() in _BAD:
            return None
        try:
            return float(st.state)
        except ValueError:
            return None

    def _connected(self, dev: Device) -> bool:
        ent = dev.c.get(CONF_CONNECTOR)
        if not ent:
            return True
        st = self.hass.states.get(ent)
        if st is None:
            return False
        wanted = {s.strip().lower()
                  for s in dev.c.get(CONF_CONNECTED_STATES, DEFAULT_CONNECTED_STATES).split(",")}
        return str(st.state).lower() in wanted

    def _allowed(self, dev: Device) -> bool:
        ent = dev.c.get(CONF_ALLOW_ENTITY)
        if not ent:
            return True
        st = self.hass.states.get(ent)
        return st is not None and str(st.state).lower() == "on"

    def _own_power(self, dev: Device) -> float:
        measured = self._float(dev.c.get(CONF_LOAD_POWER))
        if measured is not None:
            return max(measured, 0.0)
        last = dev.last_applied
        if not last or not last[0]:
            return 0.0
        cfg = dev.controller.cfg
        return last[1] * cfg.voltage * cfg.phases if cfg.kind == KIND_CURRENT else cfg.rated_power

    # -- tariff and plan --------------------------------------------------
    def _price_slots(self) -> tuple[float | None, list]:
        ent = self.site.get(CONF_PRICE_ENTITY)
        if not ent:
            return None, []
        st = self.hass.states.get(ent)
        if st is None:
            return None, []
        today = dt_util.start_of_local_day().timestamp()
        slots = planner.parse_prices(dict(st.attributes), today)
        try:
            price = float(st.state)
        except (TypeError, ValueError):
            price = None
        if price is None and slots:
            now = time.time()
            price = next((p for s0, e0, p in slots if s0 <= now < e0), None)
        return price, slots

    def activate_plan(self, dev: Device) -> None:
        """(Re)start counting a plan: next departure, zero delivered energy."""
        dev.plan_delivered = 0.0
        dev.plan_departure = self._next_departure(dev.plan_time) if dev.plan_time else None

    @staticmethod
    def _next_departure(t: dtime) -> float:
        now = dt_util.now()
        cand = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
        if cand <= now:
            cand += timedelta(days=1)
        return cand.timestamp()

    def _plan_forced(self, dev: Device, now_ts: float, own_w: float, slots: list) -> bool:
        """Advance the plan and say whether this cycle is inside a planned charging window."""
        if dev.last_ts is not None and dev.plan_active:
            dev.plan_delivered += own_w * max(now_ts - dev.last_ts, 0.0) / 3_600_000.0
        dev.last_ts = now_ts
        dev.plan_slots = []
        if not dev.plan_active:
            dev.plan_status = "inactive"
            return False
        if dev.plan_time is None or dev.plan_energy <= 0:
            dev.plan_status = "incomplete"
            return False
        if dev.plan_departure is None:
            self.activate_plan(dev)
        if now_ts >= dev.plan_departure:  # departure passed
            if dev.plan_repeat:
                dev.plan_delivered = 0.0
                dev.plan_departure = self._next_departure(dev.plan_time)
            else:
                dev.plan_active = False
                dev.plan_status = "finished"
                return False
        remaining = dev.plan_energy - dev.plan_delivered
        if remaining <= 0:
            dev.plan_status = "done"
            return False
        power = dev.controller.cfg.max_power
        dev.plan_slots = planner.select_slots(now_ts, dev.plan_departure, remaining, power, slots)
        if planner.active_in(now_ts, dev.plan_slots):
            dev.plan_status = "charging"
            return True
        dev.plan_status = "scheduled"
        return False

    # -- main loop -------------------------------------------------------
    async def _async_update_data(self) -> dict:
        now = time.monotonic()
        site = self.site
        grid = self._float(site[CONF_GRID_POWER])
        if grid is not None and site.get(CONF_GRID_INVERT):
            grid = -grid
        soc = self._float(site.get(CONF_BATTERY_SOC))
        prio_soc = self.battery_priority_soc
        battery_first = prio_soc > 0 and soc is not None and soc < prio_soc
        residual = float(site.get(CONF_RESIDUAL, 100))

        price, price_slots = self._price_slots()
        cheap_limit = site.get(CONF_CHEAP_LIMIT)
        cheap_now = price is not None and cheap_limit not in (None, "") and price <= float(cheap_limit)
        now_ts = time.time()
        forced: dict[str, str | None] = {}
        for dev in self.devices.values():
            reason = None
            if self._plan_forced(dev, now_ts, self._own_power(dev), price_slots) and dev.mode == MODE_SMART:
                reason = "plan"
            elif dev.mode == MODE_SMART and cheap_now and dev.c.get(CONF_CHEAP):
                reason = "cheap grid"
            forced[dev.subentry_id] = reason

        # Surplus.  Grid ~0 does not mean "no surplus" (export blocked: it sits in the battery or is
        # curtailed by the inverter) nor "surplus" (the battery may be feeding the house).
        bat_ent, pv_ent, pot_ent = site.get(CONF_BATTERY_POWER), site.get(CONF_PV_POWER), site.get(CONF_PV_AVAILABLE)
        bat = self._float(bat_ent) if bat_ent else 0.0           # + = discharging
        if bat is not None and not site.get(CONF_BATTERY_DISCHARGE_POSITIVE, True):
            bat = -bat
        discharge = None if bat is None else max(bat, 0.0)
        charge = 0.0 if bat is None else max(-bat, 0.0)
        pv = self._float(pv_ent) if pv_ent else None
        inputs_ok = discharge is not None and not (pv_ent and pv is None)
        load_now = (max(pv + discharge - charge + grid, 0.0)
                    if None not in (pv, grid, bat) else None)
        if load_now is not None:
            self._load_hist.append((now, load_now))
        for dev in self.devices.values():
            self._test_step(dev, now, load_now)

        pool = None
        calc: dict = {}
        headroom = 0.0
        if grid is not None and inputs_ok:
            own = sum(self._own_power(d) for d in self.devices.values() if d.controller.on)
            # above the priority level the battery's charging power is free for the devices too
            pool = -grid - residual - discharge + (0.0 if battery_first else charge) + own
            if pv is not None:
                pool = min(pool, max(pv, 0.0))   # nothing to share beyond what the panels make
                # export blocked and battery full: the inverter holds the panels back to the house
                # load; the sensor for what they could deliver says how much room there really is
                potential = self._float(pot_ent) if pot_ent else None
                # only while the panels really run and nothing is borrowed: no import, no discharge
                if (potential is not None and pv >= 100 and grid <= residual
                        and charge < 50 and discharge < 50
                        and (soc is None or soc >= BATTERY_FULL_SOC)):
                    headroom = max(potential - pv, 0.0)
                    pool += headroom
            calc = {"grid": -grid, "residual": -residual, "discharge": -discharge,
                    "charge": 0.0 if battery_first else charge, "own": own, "headroom": headroom,
                    "cap": pv if pv is not None else None}

        # manual fast first, then smart by priority (higher number first), then the rest
        def order(d: Device):
            rank = 0 if (d.mode == MODE_FAST or forced.get(d.subentry_id)) else 1 if d.mode == MODE_SMART else 2
            return (rank, -d.priority, d.title)

        out: dict = {}
        for dev in sorted(self.devices.values(), key=order):
            connected = self._connected(dev)
            allowed = self._allowed(dev)
            if pool is None:
                avail = None
            elif dev.mode == MODE_SMART and battery_first:
                avail = 0.0
            else:
                # share < 100: the device may start on that part of its power; the battery covers the rest
                avail = max(pool, 0.0) / max(dev.solar_share, 10) * 100.0
            d = dev.controller.decide(now, MODE_FAST if dev.test else dev.mode, connected, allowed, avail, forced.get(dev.subentry_id))
            if pool is not None and d.on:
                pool -= d.power * max(dev.solar_share, 10) / 100.0
            await self._apply(dev, d)
            out[dev.subentry_id] = {"on": d.on, "current": d.current,
                                    "reason": "measuring" if dev.test else d.reason,
                                    "test_remaining": round(dev.test["until"] - now) if dev.test else None,
                                    "last_test": dev.last_test,
                                    "connected": connected, "allowed": allowed,
                                    "plan_status": dev.plan_status, "plan_slots": dev.plan_slots,
                                    "plan_departure": dev.plan_departure,
                                    "plan_remaining": max(dev.plan_energy - dev.plan_delivered, 0.0)}
        out["site"] = {"surplus_w": None if pool is None else round(max(pool, 0.0)),
                       "grid_import_w": grid, "battery_soc": soc, "battery_discharge_w": discharge,
                       "pv_w": pv, "battery_first": battery_first,
                       "battery_charge_w": charge, "calc": calc,
                       # house load = what the panels and the battery give minus what goes to battery/grid
                       "load_w": None if (pv is None or grid is None or bat is None)
                       else max(pv + discharge - charge + grid, 0.0),
                       "price": price, "prices": [[a, b, c] for a, b, c in price_slots],
                       "cheap_limit": cheap_limit}
        return out

    # -- consumption measurement ------------------------------------------
    def toggle_test(self, dev: Device) -> None:
        """Button: start a measurement (device on for a few minutes), press again to cancel."""
        if dev.test:
            dev.test = None
        elif dev.controller.cfg.kind == KIND_SWITCH:
            now = time.monotonic()
            recent = [v for t, v in self._load_hist if now - t <= 90]
            dev.test = {"start": now, "until": now + max(dev.test_minutes, 1) * 60.0,
                        "baseline": sum(recent) / len(recent) if recent else None, "samples": []}
        self.async_update_listeners()
        self.hass.async_create_task(self.async_request_refresh())

    def _test_step(self, dev: Device, now: float, load_now: float | None) -> None:
        t = dev.test
        if not t:
            return
        if now >= t["until"]:
            dev.test = None
            if t["samples"]:
                # a compressor ramps up for minutes: judge only the second half of the run
                tail = t["samples"][len(t["samples"]) // 2:]
                value = sum(tail) / len(tail)
                method = "sensor" if dev.c.get(CONF_LOAD_POWER) else "balance"
                spread = max(tail) - min(tail)
                if value < 20:
                    dev.last_test = {"error": "no_load", "method": method}
                elif method == "balance" and spread > max(250.0, 0.35 * value):
                    # other consumers switched during the test: the house load says nothing reliable
                    dev.last_test = {"error": "unstable", "method": method, "estimate": round(value / 10) * 10}
                else:
                    value = round(value / 10) * 10
                    dev.controller.cfg.rated_power = float(value)
                    dev.last_test = {"power": value, "method": method}
            else:
                dev.last_test = {"error": "no_data", "method": None}
            self.async_update_listeners()
            return
        if now - t["start"] < min(60.0, (t["until"] - t["start"]) * 0.25):
            return                                   # let the appliance warm up
        measured = self._float(dev.c.get(CONF_LOAD_POWER))
        if measured is None and load_now is not None and t["baseline"] is not None:
            measured = load_now - t["baseline"]      # house load rise while it runs
        if measured is not None:
            t["samples"].append(max(measured, 0.0))

    # -- apply -----------------------------------------------------------
    async def _apply(self, dev: Device, d: ctl.Decision) -> None:
        is_climate = str(dev.c.get(CONF_ENABLE_ENTITY) or "").startswith("climate.")
        key = (d.on, round(d.current, 1), dev.hvac_mode if is_climate else None,
               dev.target_temp if is_climate else None)
        if key == dev.last_applied and not self._drifted(dev, d):
            return
        c = dev.c
        try:
            if c[CONF_KIND] == KIND_CURRENT and d.on and c.get(CONF_CURRENT_ENTITY):
                await self._call("number", "set_value", c[CONF_CURRENT_ENTITY], {"value": d.current})
            await self._set_enabled(dev, d.on)
            dev.last_applied = key
            dev.last_apply_ts = time.monotonic()
            dev.last_error = None
        except Exception as err:  # keep the loop alive; retry next cycle
            dev.last_error = str(err)
            _LOGGER.exception("Failed to apply %s to %s", d, dev.title)

    def _actual_on(self, dev: Device) -> bool | None:
        """What the start/stop entity really says right now; None when it cannot be told."""
        ent = dev.c.get(CONF_ENABLE_ENTITY)
        st = self.hass.states.get(ent) if ent else None
        if st is None:
            return None
        state = str(st.state).lower()
        if ent.startswith("climate."):
            return None if state in ("unavailable", "unknown") else state != "off"
        if ent.split(".", 1)[0] == "select":
            if state == str(dev.c.get(CONF_ENABLE_ON, DEFAULT_ENABLE_ON)).lower():
                return True
            if state == str(dev.c.get(CONF_ENABLE_OFF, DEFAULT_ENABLE_OFF)).lower():
                return False
            return None
        return True if state == "on" else False if state == "off" else None

    def _drifted(self, dev: Device, d: ctl.Decision) -> bool:
        """We believe the device is as commanded, but it is not (switched by hand, lost command).
        Only for devices we actively manage (Smart/Fast); Off is not enforced every cycle."""
        if dev.mode == MODE_OFF or time.monotonic() - dev.last_apply_ts < RECONCILE_GRACE_SECONDS:
            return False
        actual = self._actual_on(dev)
        if actual is None or actual == d.on:
            return False
        _LOGGER.warning("%s is %s but should be %s, sending the command again",
                        dev.title, "on" if actual else "off", "on" if d.on else "off")
        return True

    async def _set_enabled(self, dev: Device, on: bool) -> None:
        ent = dev.c.get(CONF_ENABLE_ENTITY)
        if not ent:
            return
        domain = ent.split(".", 1)[0]
        if domain == "climate":
            await self._call("climate", "set_hvac_mode", ent, {"hvac_mode": dev.hvac_mode if on else "off"})
            if on and dev.target_temp is not None and dev.hvac_mode != "fan_only":
                await self._call("climate", "set_temperature", ent, {"temperature": dev.target_temp})
        elif domain == "select":
            opt = (dev.c.get(CONF_ENABLE_ON, DEFAULT_ENABLE_ON) if on
                   else dev.c.get(CONF_ENABLE_OFF, DEFAULT_ENABLE_OFF))
            await self._call("select", "select_option", ent, {"option": opt})
        elif domain in ("switch", "input_boolean", "light", "fan"):
            await self._call(domain, "turn_on" if on else "turn_off", ent, {})
        else:
            _LOGGER.warning("Unsupported enable entity domain: %s", ent)

    async def _call(self, domain: str, service: str, entity_id: str, data: dict) -> None:
        await self.hass.services.async_call(
            domain, service, {"entity_id": entity_id, **data}, blocking=True)

    async def async_shutdown_safe(self) -> None:
        """On unload, do not leave devices running on our last setpoint."""
        for dev in self.devices.values():
            try:
                await self._set_enabled(dev, False)
            except Exception:
                _LOGGER.exception("Failed to switch off %s on unload", dev.title)
