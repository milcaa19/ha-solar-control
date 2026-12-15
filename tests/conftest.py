import pytest
from homeassistant.setup import async_setup_component

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True)
async def core_platforms(hass):
    """Load the platform components first so test mocks of their services are not overwritten."""
    for domain in ("switch", "number", "select", "time", "sensor"):
        assert await async_setup_component(hass, domain, {})
    await hass.async_block_till_done()
