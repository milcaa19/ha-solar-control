from homeassistant.config_entries import ConfigSubentryData
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.solar_control.const import DOMAIN

SITE = {"name": "Dům", "grid_power_entity": "sensor.grid", "grid_invert": False,
        "residual_power": 100, "battery_priority_soc": 0}

COMMON = {"priority": 5, "start_delay": 0, "stop_delay": 0, "min_on": 0, "min_off": 0}


def wallbox(**kw):
    return {"name": "Garáž", "kind": "current", "load_power_entity": "sensor.wb_power",
            "connector_entity": "sensor.wb_connector", "connected_states": "connected,charging",
            "current_entity": "number.wb_current", "enable_entity": "select.wb_mode",
            "enable_on_option": "Fast", "enable_off_option": "Stop",
            "min_current": 6, "max_current": 16, "phases": 3, "voltage": 230, **COMMON, **kw}


def boiler(name="Bojler", sw="switch.boiler", power=2000, **kw):
    return {"name": name, "kind": "switch", "enable_entity": sw, "rated_power": power, **COMMON, **kw}


def sub(data):
    return ConfigSubentryData(data=data, subentry_type="device", title=data["name"],
                              unique_id=data["name"])


async def setup(hass, devices, site=None):
    entry = MockConfigEntry(domain=DOMAIN, data={**SITE, **(site or {})}, title="Dům",
                            subentries_data=[sub(d) for d in devices])
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def set_mode(hass, entry, name, mode):
    coord = hass.data[DOMAIN][entry.entry_id]
    next(d for d in coord.devices.values() if d.title == name).mode = mode
    await coord.async_refresh()
    await hass.async_block_till_done()


async def set_modes(hass, entry, modes: dict):
    coord = hass.data[DOMAIN][entry.entry_id]
    for d in coord.devices.values():
        if d.title in modes:
            d.mode = modes[d.title]
    await coord.async_refresh()
    await hass.async_block_till_done()


async def test_charger_fast_sets_current_and_select(hass):
    hass.states.async_set("sensor.grid", "0")
    hass.states.async_set("sensor.wb_connector", "connected")
    hass.states.async_set("sensor.wb_power", "0")
    cur = async_mock_service(hass, "number", "set_value")
    entry = await setup(hass, [wallbox()])
    sel_calls = async_mock_service(hass, "select", "select_option")
    await set_mode(hass, entry, "Garáž", "fast")
    assert cur[-1].data["value"] == 16
    assert sel_calls[-1].data["option"] == "Fast"


async def test_smart_follows_export(hass):
    hass.states.async_set("sensor.grid", "-5000")
    hass.states.async_set("sensor.wb_connector", "connected")
    hass.states.async_set("sensor.wb_power", "0")
    cur = async_mock_service(hass, "number", "set_value")
    entry = await setup(hass, [wallbox()])
    async_mock_service(hass, "select", "select_option")
    await set_mode(hass, entry, "Garáž", "smart")
    assert cur[-1].data["value"] == 7


async def test_two_devices_share_surplus_by_priority(hass):
    hass.states.async_set("sensor.grid", "-2500")  # room for ONE 2 kW boiler
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler("Vysoká", "switch.high", priority=9),
                               boiler("Nízká", "switch.low", priority=1)])
    await set_modes(hass, entry, {"Nízká": "smart", "Vysoká": "smart"})
    targets = {c.data["entity_id"] for c in on}
    assert targets == {"switch.high"}


async def test_second_device_starts_when_surplus_grows(hass):
    hass.states.async_set("sensor.grid", "-5000")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler("A", "switch.a", priority=9), boiler("B", "switch.b", priority=1)])
    await set_modes(hass, entry, {"A": "smart", "B": "smart"})
    assert {c.data["entity_id"] for c in on} == {"switch.a", "switch.b"}


async def test_battery_has_priority(hass):
    hass.states.async_set("sensor.grid", "-5000")
    hass.states.async_set("sensor.bat", "30")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()], site={"battery_soc_entity": "sensor.bat", "battery_priority_soc": 50})
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on
    hass.states.async_set("sensor.bat", "80")
    await set_mode(hass, entry, "Bojler", "smart")
    assert on


async def test_unplugged_stays_off(hass):
    hass.states.async_set("sensor.grid", "-9000")
    hass.states.async_set("sensor.wb_connector", "disconnected")
    cur = async_mock_service(hass, "number", "set_value")
    entry = await setup(hass, [wallbox()])
    await set_mode(hass, entry, "Garáž", "smart")
    assert not cur


async def test_unavailable_grid_switches_boiler_off(hass):
    hass.states.async_set("sensor.grid", "-5000")
    async_mock_service(hass, "switch", "turn_on")
    off = async_mock_service(hass, "switch", "turn_off")
    entry = await setup(hass, [boiler()])
    await set_mode(hass, entry, "Bojler", "smart")
    hass.states.async_set("sensor.grid", "unavailable")
    await set_mode(hass, entry, "Bojler", "smart")
    assert off and off[-1].data["entity_id"] == "switch.boiler"


async def test_allow_condition_blocks(hass):
    hass.states.async_set("sensor.grid", "-5000")
    hass.states.async_set("binary_sensor.cold", "off")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler(allow_entity="binary_sensor.cold")])
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on
    hass.states.async_set("binary_sensor.cold", "on")
    await set_mode(hass, entry, "Bojler", "smart")
    assert on


async def test_cheap_price_forces_device_on(hass):
    hass.states.async_set("sensor.grid", "500")  # importing, no surplus at all
    hass.states.async_set("sensor.price", "1.2")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler(cheap_enabled=True)],
                        site={"price_entity": "sensor.price", "cheap_price_limit": 2.0})
    await set_mode(hass, entry, "Bojler", "smart")
    assert on
    coord = hass.data[DOMAIN][entry.entry_id]
    assert coord.data[next(iter(coord.devices))]["reason"] == "cheap grid"


async def test_expensive_price_does_not_force(hass):
    hass.states.async_set("sensor.grid", "500")
    hass.states.async_set("sensor.price", "5.0")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler(cheap_enabled=True)],
                        site={"price_entity": "sensor.price", "cheap_price_limit": 2.0})
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on


async def test_plan_forces_when_deadline_is_tight(hass):
    from datetime import timedelta
    from homeassistant.util import dt as dt_util
    hass.states.async_set("sensor.grid", "500")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()])
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    dev.mode = "smart"
    dev.plan_time = (dt_util.now() + timedelta(hours=1)).time()
    dev.plan_energy = 10.0  # 5 h of a 2 kW boiler, only 1 h left -> must start now
    dev.plan_active = True
    coord.activate_plan(dev)
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert on
    assert dev.plan_status == "charging"


async def test_plan_waits_when_there_is_time(hass):
    from datetime import timedelta
    from homeassistant.util import dt as dt_util
    hass.states.async_set("sensor.grid", "500")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()])
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    dev.mode = "smart"
    dev.plan_time = (dt_util.now() + timedelta(hours=10)).time()
    dev.plan_energy = 2.0  # 1 h needed, 10 h available, no prices -> last-minute window
    dev.plan_active = True
    coord.activate_plan(dev)
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert not on
    assert dev.plan_status == "scheduled"
    assert dev.plan_slots


async def test_plan_done_after_energy_delivered(hass):
    from datetime import timedelta
    from homeassistant.util import dt as dt_util
    hass.states.async_set("sensor.grid", "500")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()])
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    dev.mode = "smart"
    dev.plan_time = (dt_util.now() + timedelta(hours=1)).time()
    dev.plan_energy = 10.0
    dev.plan_active = True
    coord.activate_plan(dev)
    dev.plan_delivered = 10.0
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert dev.plan_status == "done"
    assert not on


async def test_sidebar_panel_registered_and_removed(hass):
    entry = await setup(hass, [boiler()])
    assert hass.data.get(f"{DOMAIN}_panel") is True
    assert "solar-control" in hass.data["frontend_panels"]
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert "solar-control" not in hass.data["frontend_panels"]


def _number_id(hass, unique_suffix):
    from homeassistant.helpers import entity_registry as er
    reg = er.async_get(hass)
    return next(e.entity_id for e in reg.entities.values()
                if e.platform == DOMAIN and e.domain == "number" and e.unique_id.endswith(unique_suffix))


async def test_changing_priority_number_changes_who_goes_first(hass):
    hass.states.async_set("sensor.grid", "-2500")  # room for ONE boiler
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler("A", "switch.a", priority=9), boiler("B", "switch.b", priority=1)])
    coord = hass.data[DOMAIN][entry.entry_id]
    b = next(d for d in coord.devices.values() if d.title == "B")
    await hass.services.async_call("number", "set_value",
                                   {"entity_id": _number_id(hass, f"{b.subentry_id}_priority"), "value": 10},
                                   blocking=True)
    await set_modes(hass, entry, {"A": "smart", "B": "smart"})
    assert {c.data["entity_id"] for c in on} == {"switch.b"}


async def test_battery_priority_slider_takes_effect(hass):
    hass.states.async_set("sensor.grid", "-5000")
    hass.states.async_set("sensor.bat", "30")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()], site={"battery_soc_entity": "sensor.bat", "battery_priority_soc": 0})
    await set_mode(hass, entry, "Bojler", "smart")
    assert on                                   # no battery priority: boiler starts
    on.clear()
    off = async_mock_service(hass, "switch", "turn_off")
    await hass.services.async_call("number", "set_value",
                                   {"entity_id": _number_id(hass, "battery_priority_soc"), "value": 60},
                                   blocking=True)
    await hass.async_block_till_done()
    assert hass.data[DOMAIN][entry.entry_id].data["site"]["battery_first"] is True


async def test_external_switch_off_is_corrected(hass):
    hass.states.async_set("sensor.grid", "-5000")
    hass.states.async_set("switch.boiler", "off")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()])
    await set_mode(hass, entry, "Bojler", "smart")
    assert len(on) == 1
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    await coord.async_refresh()
    assert len(on) == 1                      # state still lags right after our command: do not repeat
    dev.last_apply_ts -= 100                 # the switch is still off a minute later: someone switched it
    await coord.async_refresh()
    assert len(on) == 2


async def test_off_mode_is_not_enforced_every_cycle(hass):
    hass.states.async_set("sensor.grid", "-5000")
    hass.states.async_set("switch.boiler", "on")
    off = async_mock_service(hass, "switch", "turn_off")
    entry = await setup(hass, [boiler()])
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    n = len(off)
    dev.last_apply_ts -= 100
    await coord.async_refresh()
    assert len(off) == n


async def test_battery_discharge_is_not_surplus(hass):
    hass.states.async_set("sensor.grid", "-2500")   # looks like 2.5 kW export ...
    hass.states.async_set("sensor.batp", "1000")    # ... but 1 kW of it comes from the battery
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()], site={"battery_power_entity": "sensor.batp"})
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on
    hass.states.async_set("sensor.batp", "0")
    await set_mode(hass, entry, "Bojler", "smart")
    assert on


async def test_discharge_sign_can_be_flipped(hass):
    hass.states.async_set("sensor.grid", "-2500")
    hass.states.async_set("sensor.batp", "-1000")   # this meter: negative = discharging
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()], site={"battery_power_entity": "sensor.batp",
                                                 "battery_discharge_positive": False})
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on


async def test_surplus_never_exceeds_pv_production(hass):
    hass.states.async_set("sensor.grid", "-5000")
    hass.states.async_set("sensor.pv", "0")          # night: nothing to share
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()], site={"pv_power_entity": "sensor.pv"})
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on
    hass.states.async_set("sensor.pv", "6000")
    await set_mode(hass, entry, "Bojler", "smart")
    assert on


async def test_unavailable_battery_power_is_safe(hass):
    hass.states.async_set("sensor.grid", "-5000")
    hass.states.async_set("sensor.batp", "unavailable")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()], site={"battery_power_entity": "sensor.batp"})
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on


BAT = {"battery_power_entity": "sensor.batp", "battery_soc_entity": "sensor.soc"}


async def test_zero_export_battery_charge_is_available_above_priority_soc(hass):
    hass.states.async_set("sensor.grid", "0")        # export is blocked: grid stays at zero
    hass.states.async_set("sensor.batp", "-2500")    # the surplus goes into the battery (2.5 kW)
    hass.states.async_set("sensor.soc", "80")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()], site={**BAT, "battery_priority_soc": 50})
    await set_mode(hass, entry, "Bojler", "smart")
    assert on


async def test_zero_export_battery_first_below_priority_soc(hass):
    hass.states.async_set("sensor.grid", "0")
    hass.states.async_set("sensor.batp", "-2500")
    hass.states.async_set("sensor.soc", "30")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()], site={**BAT, "battery_priority_soc": 50})
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on


async def test_charging_does_not_count_without_battery_power_sensor(hass):
    hass.states.async_set("sensor.grid", "0")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()])
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on


async def test_curtailed_pv_headroom_when_battery_full(hass):
    hass.states.async_set("sensor.grid", "0")        # inverter holds production at the house load
    hass.states.async_set("sensor.batp", "0")
    hass.states.async_set("sensor.soc", "100")
    hass.states.async_set("sensor.pv", "1000")
    hass.states.async_set("sensor.pvmax", "4000")    # what the panels could deliver right now
    on = async_mock_service(hass, "switch", "turn_on")
    site = {**BAT, "pv_power_entity": "sensor.pv", "pv_available_entity": "sensor.pvmax"}
    entry = await setup(hass, [boiler()], site=site)
    await set_mode(hass, entry, "Bojler", "smart")
    assert on


async def test_no_headroom_while_battery_not_full(hass):
    hass.states.async_set("sensor.grid", "0")
    hass.states.async_set("sensor.batp", "0")
    hass.states.async_set("sensor.soc", "60")
    hass.states.async_set("sensor.pv", "1000")
    hass.states.async_set("sensor.pvmax", "4000")
    on = async_mock_service(hass, "switch", "turn_on")
    site = {**BAT, "pv_power_entity": "sensor.pv", "pv_available_entity": "sensor.pvmax"}
    entry = await setup(hass, [boiler()], site=site)
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on


async def test_no_headroom_while_importing_from_grid(hass):
    hass.states.async_set("sensor.grid", "800")      # importing: nothing is curtailed
    hass.states.async_set("sensor.batp", "0")
    hass.states.async_set("sensor.soc", "100")
    hass.states.async_set("sensor.pv", "1000")
    hass.states.async_set("sensor.pvmax", "4000")
    on = async_mock_service(hass, "switch", "turn_on")
    site = {**BAT, "pv_power_entity": "sensor.pv", "pv_available_entity": "sensor.pvmax"}
    entry = await setup(hass, [boiler()], site=site)
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on


async def test_no_headroom_at_night_with_constant_potential(hass):
    hass.states.async_set("sensor.grid", "0")
    hass.states.async_set("sensor.batp", "0")
    hass.states.async_set("sensor.soc", "100")
    hass.states.async_set("sensor.pv", "0")          # night
    hass.states.async_set("sensor.pvmax", "8000")    # a fixed "panel size" is not a forecast
    on = async_mock_service(hass, "switch", "turn_on")
    site = {**BAT, "pv_power_entity": "sensor.pv", "pv_available_entity": "sensor.pvmax"}
    entry = await setup(hass, [boiler()], site=site)
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on


async def test_headroom_ends_when_battery_has_to_help(hass):
    hass.states.async_set("sensor.grid", "0")
    hass.states.async_set("sensor.batp", "900")      # the heater runs and the battery covers it
    hass.states.async_set("sensor.soc", "100")
    hass.states.async_set("sensor.pv", "1000")
    hass.states.async_set("sensor.pvmax", "8000")
    on = async_mock_service(hass, "switch", "turn_on")
    site = {**BAT, "pv_power_entity": "sensor.pv", "pv_available_entity": "sensor.pvmax"}
    entry = await setup(hass, [boiler()], site=site)
    await set_mode(hass, entry, "Bojler", "smart")
    assert not on


async def _share_case(hass, share):
    hass.states.async_set("sensor.grid", "0")
    hass.states.async_set("sensor.batp", "-1300")    # 1.3 kW of surplus, the boiler needs 2 kW
    hass.states.async_set("sensor.soc", "80")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()], site={**BAT, "battery_priority_soc": 50})
    coord = hass.data[DOMAIN][entry.entry_id]
    next(iter(coord.devices.values())).solar_share = share
    await set_mode(hass, entry, "Bojler", "smart")
    return on


async def test_full_surplus_share_waits_for_whole_power(hass):
    assert not await _share_case(hass, 100)


async def test_partial_share_starts_on_part_of_surplus(hass):
    assert await _share_case(hass, 50)    # 1.3 kW >= 50 % of 2 kW, the battery covers the rest


async def test_solar_share_number_entity_exists(hass):
    hass.states.async_set("sensor.grid", "0")
    await setup(hass, [boiler()])
    from homeassistant.helpers import entity_registry as er
    assert [e for e in er.async_get(hass).entities.values() if e.unique_id.endswith("_solar_share")]


async def _climate_setup(hass, mode_state="off"):
    hass.states.async_set("sensor.grid", "-3000")   # 3 kW export
    hass.states.async_set("climate.ac", mode_state, {"hvac_modes": ["auto", "cool", "heat", "off"]})
    calls = async_mock_service(hass, "climate", "set_hvac_mode")
    entry = await setup(hass, [boiler("Klima", "climate.ac", 1200)])
    return entry, calls


async def test_climate_starts_in_heat_by_default(hass):
    entry, calls = await _climate_setup(hass)
    await set_mode(hass, entry, "Klima", "smart")
    assert calls and calls[-1].data["hvac_mode"] == "heat"


async def test_climate_uses_selected_mode_and_follows_changes(hass):
    entry, calls = await _climate_setup(hass)
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    dev.hvac_mode = "cool"
    await set_mode(hass, entry, "Klima", "smart")
    assert calls[-1].data["hvac_mode"] == "cool"
    hass.states.async_set("climate.ac", "cool")
    dev.hvac_mode = "heat"
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert calls[-1].data["hvac_mode"] == "heat"


async def test_climate_off_state_means_not_running(hass):
    entry, calls = await _climate_setup(hass)
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    assert coord._actual_on(dev) is False
    hass.states.async_set("climate.ac", "heat")
    assert coord._actual_on(dev) is True


async def test_hvac_mode_select_lists_climate_modes(hass):
    await _climate_setup(hass)
    from homeassistant.helpers import entity_registry as er
    ent = next(e for e in er.async_get(hass).entities.values() if e.unique_id.endswith("_hvac_mode"))
    assert hass.states.get(ent.entity_id).attributes["options"] == ["auto", "cool", "heat"]


async def test_measure_button_runs_device_and_stores_power_from_sensor(hass):
    import time
    hass.states.async_set("sensor.grid", "0")
    hass.states.async_set("sensor.dev_power", "1496")
    on = async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler("Bojler", "switch.boiler", 500, load_power_entity="sensor.dev_power")])
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    coord.toggle_test(dev)                           # mode is Off, the test still runs it
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert on and dev.test
    now = time.monotonic()
    dev.test["start"], dev.test["until"] = now - 200, now + 100
    await coord.async_refresh()                      # warm-up over: one sample is taken
    dev.test["until"] = now - 1
    await coord.async_refresh()
    assert dev.test is None
    assert dev.controller.cfg.rated_power == 1500    # rounded to 10 W
    assert dev.last_test["method"] == "sensor"


async def test_measure_without_power_sensor_uses_house_load_rise(hass):
    import time
    hass.states.async_set("sensor.grid", "300")      # house takes 300 W from the grid before the test
    hass.states.async_set("sensor.batp", "0")
    hass.states.async_set("sensor.pv", "0")
    entry = await setup(hass, [boiler("Bojler", "switch.boiler", 500)],
                        site={**BAT, "pv_power_entity": "sensor.pv"})
    async_mock_service(hass, "switch", "turn_on")
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    await coord.async_refresh()                      # baseline 300 W
    coord.toggle_test(dev)
    hass.states.async_set("sensor.grid", "1100")     # the appliance adds 800 W
    now = time.monotonic()
    dev.test["start"], dev.test["until"] = now - 200, now + 100
    await coord.async_refresh()
    dev.test["until"] = now - 1
    await coord.async_refresh()
    assert dev.controller.cfg.rated_power == 800
    assert dev.last_test["method"] == "balance"


async def test_measure_can_be_cancelled(hass):
    hass.states.async_set("sensor.grid", "0")
    async_mock_service(hass, "switch", "turn_on")
    entry = await setup(hass, [boiler()])
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    coord.toggle_test(dev)
    assert dev.test
    coord.toggle_test(dev)
    assert dev.test is None


async def test_climate_sets_target_temperature_on_start(hass):
    hass.states.async_set("sensor.grid", "-3000")
    hass.states.async_set("climate.ac", "off", {"hvac_modes": ["cool", "heat", "off"], "temperature": 23,
                                                "min_temp": 16, "max_temp": 30})
    async_mock_service(hass, "climate", "set_hvac_mode")
    temps = async_mock_service(hass, "climate", "set_temperature")
    entry = await setup(hass, [boiler("Klima", "climate.ac", 1200)])
    coord = hass.data[DOMAIN][entry.entry_id]
    next(iter(coord.devices.values())).target_temp = 25
    await set_mode(hass, entry, "Klima", "smart")
    assert temps and temps[-1].data["temperature"] == 25


async def test_every_entity_has_a_translated_name(hass):
    hass.states.async_set("sensor.grid", "0")
    hass.states.async_set("climate.ac", "off", {"hvac_modes": ["cool", "heat", "off"]})
    await setup(hass, [boiler(), boiler("Klima", "climate.ac", 1200)])
    from homeassistant.helpers import entity_registry as er
    nameless = [e.translation_key for e in er.async_get(hass).entities.values()
                if e.platform == "solar_control" and e.translation_key and not e.original_name]
    assert not nameless


async def test_add_air_conditioner_through_the_flow(hass):
    from homeassistant.config_entries import SOURCE_USER
    hass.states.async_set("sensor.grid", "0")
    hass.states.async_set("climate.ac", "off", {"hvac_modes": ["cool", "heat", "off"]})
    entry = await setup(hass, [])
    r = await hass.config_entries.subentries.async_init((entry.entry_id, "device"), context={"source": SOURCE_USER})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"name": "Klima", "kind": "climate"})
    assert r["step_id"] == "climate"
    r = await hass.config_entries.subentries.async_configure(
        r["flow_id"], {"enable_entity": "climate.ac", "rated_power": 1200, "min_on": 300, "min_off": 300,
                       "priority": 5, "start_delay": 120, "stop_delay": 300, "cheap_enabled": False})
    assert r["type"] == "create_entry"
    sub = next(iter(entry.subentries.values()))
    assert sub.data["kind"] == "switch" and sub.data["enable_entity"] == "climate.ac"


async def test_measure_by_house_load_is_rejected_when_load_swings(hass):
    import time
    hass.states.async_set("sensor.grid", "300")
    hass.states.async_set("sensor.batp", "0")
    hass.states.async_set("sensor.pv", "0")
    entry = await setup(hass, [boiler("Bojler", "switch.boiler", 500)],
                        site={**BAT, "pv_power_entity": "sensor.pv"})
    async_mock_service(hass, "switch", "turn_on")
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    await coord.async_refresh()
    coord.toggle_test(dev)
    now = time.monotonic()
    dev.test["start"], dev.test["until"] = now - 200, now + 100
    for grid in ("1500", "300", "1500"):             # something else switches on and off
        hass.states.async_set("sensor.grid", grid)
        await coord.async_refresh()
    dev.test["until"] = now - 1
    await coord.async_refresh()
    assert dev.last_test["error"] == "unstable"
    assert dev.controller.cfg.rated_power == 500     # the old value stays


async def test_measure_by_house_load_ignores_the_ramp_up(hass):
    import time
    hass.states.async_set("sensor.grid", "500")
    hass.states.async_set("sensor.batp", "0")
    hass.states.async_set("sensor.pv", "0")
    entry = await setup(hass, [boiler("Klima", "switch.boiler", 1200)],
                        site={**BAT, "pv_power_entity": "sensor.pv"})
    async_mock_service(hass, "switch", "turn_on")
    coord = hass.data[DOMAIN][entry.entry_id]
    dev = next(iter(coord.devices.values()))
    await coord.async_refresh()
    coord.toggle_test(dev)
    now = time.monotonic()
    dev.test["start"], dev.test["until"] = now - 200, now + 100
    for grid in ("700", "900", "1040", "1050", "1060", "1050"):   # compressor ramps, then settles
        hass.states.async_set("sensor.grid", grid)
        await coord.async_refresh()
    dev.test["until"] = now - 1
    await coord.async_refresh()
    assert dev.last_test.get("power") == 550
