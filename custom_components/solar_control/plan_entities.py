"""Shared base for the per-device plan entities (switches, time, number)."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN


class PlanEntity(RestoreEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator, sid: str, key: str) -> None:
        self._coordinator = coordinator
        self._sid = sid
        self._attr_unique_id = f"{sid}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sid)}, name=coordinator.devices[sid].title)

    @property
    def dev(self):
        return self._coordinator.devices[self._sid]

    async def _changed(self, restart_plan: bool = False) -> None:
        if restart_plan:
            self._coordinator.activate_plan(self.dev)
        self.async_write_ha_state()
        await self._coordinator.async_request_refresh()
