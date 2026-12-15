"""Mode selector per device (off / smart / fast)."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN, MODE_OFF, MODES


async def async_setup_entry(hass, entry, async_add_entities):
    coord = hass.data[DOMAIN][entry.entry_id]
    for sid, dev in coord.devices.items():
        async_add_entities([ModeSelect(coord, entry, sid)], config_subentry_id=sid)


class ModeSelect(RestoreEntity, SelectEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "mode"
    _attr_options = MODES

    def __init__(self, coordinator, entry, sid: str) -> None:
        self._coordinator = coordinator
        self._sid = sid
        self._attr_unique_id = f"{sid}_mode"
        self._attr_current_option = MODE_OFF
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sid)}, name=coordinator.devices[sid].title)

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last and last.state in MODES:
            self._attr_current_option = last.state
        self._coordinator.devices[self._sid].mode = self._attr_current_option

    async def async_select_option(self, option: str) -> None:
        self._attr_current_option = option
        self._coordinator.devices[self._sid].mode = option
        self.async_write_ha_state()
        await self._coordinator.async_request_refresh()
