"""Status sensors per device plus a site surplus sensor."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, KIND_CURRENT


async def async_setup_entry(hass, entry, async_add_entities):
    coord = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SurplusSensor(coord, entry)])
    for sid, dev in coord.devices.items():
        ents = [StatusSensor(coord, sid), PlanStatusSensor(coord, sid)]
        if dev.c["kind"] == KIND_CURRENT:
            ents.append(TargetCurrentSensor(coord, sid))
        async_add_entities(ents, config_subentry_id=sid)


class _DeviceBase(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, sid: str, key: str) -> None:
        super().__init__(coordinator)
        self._sid = sid
        self._attr_unique_id = f"{sid}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sid)}, name=coordinator.devices[sid].title)

    @property
    def _d(self) -> dict:
        return (self.coordinator.data or {}).get(self._sid, {})


class StatusSensor(_DeviceBase):
    def __init__(self, coordinator, sid) -> None:
        super().__init__(coordinator, sid, "status")

    @property
    def native_value(self):
        return self._d.get("reason")

    @property
    def extra_state_attributes(self):
        return {k: self._d.get(k) for k in ("on", "connected", "allowed", "test_remaining", "last_test")} | {
            "last_error": self.coordinator.devices[self._sid].last_error}


class PlanStatusSensor(_DeviceBase):
    _unrecorded_attributes = frozenset({"slots"})

    def __init__(self, coordinator, sid) -> None:
        super().__init__(coordinator, sid, "plan_status")

    @property
    def native_value(self):
        return self._d.get("plan_status")

    @property
    def extra_state_attributes(self):
        from datetime import datetime
        dep = self._d.get("plan_departure")
        return {
            "departure": datetime.fromtimestamp(dep).astimezone().isoformat() if dep else None,
            "remaining_kwh": round(self._d.get("plan_remaining") or 0, 2),
            "slots": [[a, b] for a, b in (self._d.get("plan_slots") or [])],
        }


class TargetCurrentSensor(_DeviceBase):
    _attr_native_unit_of_measurement = "A"
    _attr_device_class = "current"

    def __init__(self, coordinator, sid) -> None:
        super().__init__(coordinator, sid, "target_current")

    @property
    def native_value(self):
        return self._d.get("current")


class SurplusSensor(CoordinatorEntity, SensorEntity):
    _unrecorded_attributes = frozenset({"devices", "prices"})
    _attr_has_entity_name = True
    _attr_translation_key = "surplus"
    _attr_native_unit_of_measurement = "W"
    _attr_device_class = "power"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_surplus"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title)

    @property
    def native_value(self):
        return ((self.coordinator.data or {}).get("site") or {}).get("surplus_w")

    @property
    def extra_state_attributes(self):
        s = (self.coordinator.data or {}).get("site") or {}
        reg = er.async_get(self.hass)
        devices = []
        for sid, dev in self.coordinator.devices.items():
            def eid(platform, key):
                return reg.async_get_entity_id(platform, DOMAIN, f"{sid}_{key}")
            devices.append({
                "name": dev.title, "kind": dev.c["kind"],
                "mode_entity": eid("select", "mode"),
                "status_entity": eid("sensor", "status"),
                "plan_status_entity": eid("sensor", "plan_status"),
                "plan_active_entity": eid("switch", "plan_active"),
                "plan_repeat_entity": eid("switch", "plan_repeat"),
                "plan_time_entity": eid("time", "plan_departure"),
                "plan_energy_entity": eid("number", "plan_energy"),
                "current_entity": eid("sensor", "target_current"),
                "power_entity": dev.c.get("load_power_entity"),
                "rated_power": dev.c.get("rated_power"),
                "priority": dev.priority,
                "priority_entity": eid("number", "priority"),
                "solar_share": dev.solar_share,
                "hvac_mode_entity": eid("select", "hvac_mode"),
                "target_temp_entity": eid("number", "target_temp"),
                "rated_power_entity": eid("number", "rated_power"),
                "test_minutes_entity": eid("number", "test_minutes"),
                "measure_entity": eid("button", "measure"),
                "solar_share_entity": eid("number", "solar_share"),
            })
        devices.sort(key=lambda d: -int(d["priority"]))
        out = {k: s.get(k) for k in ("grid_import_w", "battery_soc", "battery_first")}
        for k in ("pv_w", "load_w", "battery_discharge_w", "battery_charge_w", "calc"):
            out[k] = s.get(k)
        out["battery_priority_soc"] = self.coordinator.battery_priority_soc
        out["battery_priority_entity"] = er.async_get(self.hass).async_get_entity_id(
            "number", DOMAIN, f"{self.coordinator.entry.entry_id}_battery_priority_soc")
        out["devices"] = devices
        out["price"] = s.get("price")
        out["cheap_limit"] = s.get("cheap_limit")
        out["prices"] = s.get("prices") or []
        return out
