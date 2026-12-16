"""Button: measure how much an appliance draws (runs it for a few minutes)."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity

from .const import DOMAIN
from .plan_entities import PlanEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coord = hass.data[DOMAIN][entry.entry_id]
    for sid, dev in coord.devices.items():
        if dev.controller.cfg.kind == "switch":
            async_add_entities([MeasureButton(coord, sid, "measure")], config_subentry_id=sid)


class MeasureButton(PlanEntity, ButtonEntity):
    async def async_press(self) -> None:
        self._coordinator.toggle_test(self.dev)
