"""Solar Control: share solar surplus between chargers, boilers, heat pumps and sockets."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .coordinator import SolarControlCoordinator

PLATFORMS = ["select", "sensor", "switch", "time", "number"]
CARD_URL = f"/{DOMAIN}/solar-control-card.js"


async def _register_card(hass: HomeAssistant) -> None:
    """Serve the dashboard card and load it in the frontend, once."""
    if hass.data.get(f"{DOMAIN}_card") or getattr(hass, "http", None) is None:
        return
    from pathlib import Path

    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    path = Path(__file__).parent / "www" / "solar-control-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(path), False)])
    add_extra_js_url(hass, CARD_URL)
    hass.data[f"{DOMAIN}_card"] = True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    try:
        await _register_card(hass)
    except Exception:  # the card is optional; control must work without it
        import logging
        logging.getLogger(__name__).warning("Could not register dashboard card", exc_info=True)
    coordinator = SolarControlCoordinator(hass, entry)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    await coordinator.async_config_entry_first_refresh()
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        coordinator: SolarControlCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown_safe()
    return ok
