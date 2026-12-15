"""Departure time of the charging plan."""
from __future__ import annotations

from datetime import time as dtime

from homeassistant.components.time import TimeEntity

from .const import DOMAIN
from .plan_entities import PlanEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coord = hass.data[DOMAIN][entry.entry_id]
    for sid in coord.devices:
        async_add_entities([PlanTime(coord, sid, "plan_departure")], config_subentry_id=sid)


class PlanTime(PlanEntity, TimeEntity):
    @property
    def native_value(self):
        return self.dev.plan_time

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last and last.state not in ("unknown", "unavailable"):
            try:
                self.dev.plan_time = dtime.fromisoformat(last.state)
            except ValueError:
                pass

    async def async_set_value(self, value: dtime) -> None:
        self.dev.plan_time = value
        await self._changed(restart_plan=True)
