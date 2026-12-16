"""Numbers: energy to deliver by departure, device priority, battery priority threshold."""
from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .plan_entities import PlanEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coord = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([BatteryPrioritySoc(coord, entry)])
    for sid in coord.devices:
        ents = [PlanEnergy(coord, sid, "plan_energy"), DevicePriority(coord, sid, "priority"),
                DeviceSolarShare(coord, sid, "solar_share")]
        dev = coord.devices[sid]
        if dev.controller.cfg.kind == "switch":
            ents += [DeviceRatedPower(coord, sid, "rated_power"), TestMinutes(coord, sid, "test_minutes")]
            ent = str(dev.c.get("enable_entity") or "")
            if ent.startswith("climate."):
                ents.append(DeviceTargetTemp(coord, hass, sid, "target_temp", ent))
        async_add_entities(ents, config_subentry_id=sid)


class PlanEnergy(PlanEntity, NumberEntity):
    _attr_native_unit_of_measurement = "kWh"
    _attr_device_class = NumberDeviceClass.ENERGY
    _attr_native_min_value = 0
    _attr_native_max_value = 200
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self):
        return self.dev.plan_energy

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last and last.state not in ("unknown", "unavailable"):
            try:
                self.dev.plan_energy = float(last.state)
            except ValueError:
                pass

    async def async_set_native_value(self, value: float) -> None:
        self.dev.plan_energy = float(value)
        await self._changed(restart_plan=True)


class DevicePriority(PlanEntity, NumberEntity):
    """Who gets the surplus first: 10 = first.  The last value set here wins over the setup value."""
    _attr_native_min_value = 1
    _attr_native_max_value = 10
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self):
        return self.dev.priority

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last and last.state not in ("unknown", "unavailable"):
            try:
                self.dev.priority = int(float(last.state))
            except ValueError:
                pass

    async def async_set_native_value(self, value: float) -> None:
        self.dev.priority = int(value)
        await self._changed()


class DeviceSolarShare(PlanEntity, NumberEntity):
    """Share of the device's power that has to come from surplus; the rest may come from the battery."""
    _attr_native_unit_of_measurement = "%"
    _attr_native_min_value = 10
    _attr_native_max_value = 100
    _attr_native_step = 10
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self):
        return self.dev.solar_share

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last and last.state not in ("unknown", "unavailable"):
            try:
                self.dev.solar_share = int(float(last.state))
            except ValueError:
                pass

    async def async_set_native_value(self, value: float) -> None:
        self.dev.solar_share = int(value)
        await self._changed()


class _Listening:
    """Refresh the shown value when the coordinator changes it (measurement result)."""
    async def _listen(self) -> None:
        self.async_on_remove(self._coordinator.async_add_listener(self.async_write_ha_state))


class DeviceRatedPower(_Listening, PlanEntity, NumberEntity):
    """How much the appliance draws; set by hand or by the measurement button."""
    _attr_native_unit_of_measurement = "W"
    _attr_native_min_value = 10
    _attr_native_max_value = 50000
    _attr_native_step = 10
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self):
        return self.dev.controller.cfg.rated_power

    async def async_added_to_hass(self) -> None:
        await self._listen()
        last = await self.async_get_last_state()
        if last and last.state not in ("unknown", "unavailable"):
            try:
                self.dev.controller.cfg.rated_power = float(last.state)
            except ValueError:
                pass

    async def async_set_native_value(self, value: float) -> None:
        self.dev.controller.cfg.rated_power = float(value)
        await self._changed()


class TestMinutes(PlanEntity, NumberEntity):
    """Length of the consumption measurement."""
    _attr_native_unit_of_measurement = "min"
    _attr_native_min_value = 2
    _attr_native_max_value = 15
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self):
        return self.dev.test_minutes

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last and last.state not in ("unknown", "unavailable"):
            try:
                self.dev.test_minutes = int(float(last.state))
            except ValueError:
                pass

    async def async_set_native_value(self, value: float) -> None:
        self.dev.test_minutes = int(value)
        await self._changed()


class DeviceTargetTemp(PlanEntity, NumberEntity):
    """Air conditioner: temperature set when the surplus starts it."""
    _attr_native_unit_of_measurement = "°C"
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator, hass, sid: str, key: str, climate: str) -> None:
        super().__init__(coordinator, sid, key)
        a = (hass.states.get(climate).attributes if hass.states.get(climate) else {})
        self._attr_native_min_value = float(a.get("min_temp", 16))
        self._attr_native_max_value = float(a.get("max_temp", 30))
        self._attr_native_step = float(a.get("target_temp_step") or 1)
        want = a.get("temperature")
        self.dev.target_temp = min(max(float(want if want is not None else 22),
                                       self._attr_native_min_value), self._attr_native_max_value)

    @property
    def native_value(self):
        return self.dev.target_temp

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last and last.state not in ("unknown", "unavailable"):
            try:
                self.dev.target_temp = float(last.state)
            except ValueError:
                pass

    async def async_set_native_value(self, value: float) -> None:
        self.dev.target_temp = float(value)
        await self._changed()


class BatteryPrioritySoc(RestoreEntity, NumberEntity):
    """Below this battery level the battery is filled before the devices (0 = never)."""
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "battery_priority_soc"
    _attr_native_unit_of_measurement = "%"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator, entry) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_battery_priority_soc"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title)

    @property
    def native_value(self):
        return self._coordinator.battery_priority_soc

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last and last.state not in ("unknown", "unavailable"):
            try:
                self._coordinator.battery_priority_soc = float(last.state)
            except ValueError:
                pass

    async def async_set_native_value(self, value: float) -> None:
        self._coordinator.battery_priority_soc = float(value)
        self.async_write_ha_state()
        await self._coordinator.async_request_refresh()
