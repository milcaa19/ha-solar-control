"""Plan switches: active, repeat daily."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity

from .const import DOMAIN
from .plan_entities import PlanEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coord = hass.data[DOMAIN][entry.entry_id]
    for sid in coord.devices:
        async_add_entities([PlanSwitch(coord, sid, "plan_active", "plan_active"),
                            PlanSwitch(coord, sid, "plan_repeat", "plan_repeat")], config_subentry_id=sid)


class PlanSwitch(PlanEntity, SwitchEntity):
    def __init__(self, coordinator, sid, key, field) -> None:
        super().__init__(coordinator, sid, key)
        self._field = field

    @property
    def is_on(self) -> bool:
        return bool(getattr(self.dev, self._field))

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last and last.state in ("on", "off"):
            setattr(self.dev, self._field, last.state == "on")

    async def async_turn_on(self, **kwargs) -> None:
        setattr(self.dev, self._field, True)
        await self._changed(restart_plan=self._field == "plan_active")

    async def async_turn_off(self, **kwargs) -> None:
        setattr(self.dev, self._field, False)
        await self._changed()
