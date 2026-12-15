"""Energy to deliver by departure (kWh)."""
from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode

from .const import DOMAIN
from .plan_entities import PlanEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coord = hass.data[DOMAIN][entry.entry_id]
    for sid in coord.devices:
        async_add_entities([PlanEnergy(coord, sid, "plan_energy")], config_subentry_id=sid)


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
