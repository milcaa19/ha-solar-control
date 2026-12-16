"""Config flow: one site (grid meter, battery) plus any number of devices as subentries."""
from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigSubentryFlow, SubentryFlowResult
from homeassistant.helpers import selector as sel

from .const import (
    CONF_BATTERY_DISCHARGE_POSITIVE, CONF_BATTERY_POWER, CONF_PV_AVAILABLE, CONF_PV_POWER,
    CONF_ALLOW_ENTITY, CONF_CHEAP, CONF_CHEAP_LIMIT, CONF_PRICE_ENTITY, CONF_BATTERY_PRIORITY_SOC, CONF_BATTERY_SOC, CONF_CONNECTED_STATES,
    CONF_CONNECTOR, CONF_CURRENT_ENTITY, CONF_ENABLE_ENTITY, CONF_ENABLE_OFF, CONF_ENABLE_ON,
    CONF_GRID_INVERT, CONF_GRID_POWER, CONF_KIND, CONF_LOAD_POWER, CONF_MAX_CURRENT,
    CONF_MIN_CURRENT, CONF_MIN_OFF, CONF_MIN_ON, CONF_NAME, CONF_PHASES, CONF_PRIORITY,
    CONF_RATED_POWER, CONF_RESIDUAL, CONF_START_DELAY, CONF_STOP_DELAY, CONF_VOLTAGE,
    DEFAULT_CONNECTED_STATES, DEFAULT_ENABLE_OFF, DEFAULT_ENABLE_ON, DOMAIN, KIND_CURRENT,
    KIND_SWITCH, SUBENTRY_DEVICE,
)


def _ent(domains):
    return sel.EntitySelector(sel.EntitySelectorConfig(domain=domains))


def _num(minv, maxv, unit=None, step=1):
    cfg = {"min": minv, "max": maxv, "step": step, "mode": "box"}
    if unit:
        cfg["unit_of_measurement"] = unit
    return sel.NumberSelector(sel.NumberSelectorConfig(**cfg))


class SolarControlFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required(CONF_NAME, default="Solar Control"): str,
            vol.Required(CONF_GRID_POWER): _ent(["sensor"]),
            vol.Required(CONF_GRID_INVERT, default=False): bool,
            vol.Optional(CONF_BATTERY_SOC): _ent(["sensor"]),
            vol.Optional(CONF_BATTERY_POWER): _ent(["sensor"]),
            vol.Required(CONF_BATTERY_DISCHARGE_POSITIVE, default=True): bool,
            vol.Optional(CONF_PV_POWER): _ent(["sensor"]),
            vol.Optional(CONF_PV_AVAILABLE): _ent(["sensor"]),
            vol.Required(CONF_BATTERY_PRIORITY_SOC, default=0): _num(0, 100, "%"),
            vol.Required(CONF_RESIDUAL, default=100): _num(0, 2000, "W"),
            vol.Optional(CONF_PRICE_ENTITY): _ent(["sensor"]),
            vol.Optional(CONF_CHEAP_LIMIT): _num(-1000, 100000, step=0.01),
        }))

    @classmethod
    def async_get_supported_subentry_types(cls, config_entry):
        return {SUBENTRY_DEVICE: DeviceSubentryFlow}

    @staticmethod
    def async_get_options_flow(entry):
        return SiteOptionsFlow()


class SiteOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        d = {**self.config_entry.data, **self.config_entry.options}
        opt = {}
        if d.get(CONF_PRICE_ENTITY):
            opt[vol.Optional(CONF_PRICE_ENTITY, description={"suggested_value": d[CONF_PRICE_ENTITY]})] = _ent(["sensor"])
        else:
            opt[vol.Optional(CONF_PRICE_ENTITY)] = _ent(["sensor"])
        opt[vol.Optional(CONF_CHEAP_LIMIT, description={"suggested_value": d.get(CONF_CHEAP_LIMIT)})] = _num(-1000, 100000, step=0.01)
        for key in (CONF_BATTERY_POWER, CONF_PV_POWER, CONF_PV_AVAILABLE):
            opt[vol.Optional(key, description={"suggested_value": d.get(key)})] = _ent(["sensor"])
        return self.async_show_form(step_id="init", data_schema=vol.Schema({
            **opt,
            vol.Required(CONF_BATTERY_PRIORITY_SOC, default=d.get(CONF_BATTERY_PRIORITY_SOC, 0)): _num(0, 100, "%"),
            vol.Required(CONF_RESIDUAL, default=d.get(CONF_RESIDUAL, 100)): _num(0, 2000, "W"),
            vol.Required(CONF_GRID_INVERT, default=d.get(CONF_GRID_INVERT, False)): bool,
            vol.Required(CONF_BATTERY_DISCHARGE_POSITIVE,
                         default=d.get(CONF_BATTERY_DISCHARGE_POSITIVE, True)): bool,
        }))


KIND_CLIMATE = "climate"   # only a choice in the form; stored as a switched device

COMMON = {
    vol.Required(CONF_PRIORITY, default=5): _num(1, 10),
    vol.Required(CONF_START_DELAY, default=120): _num(0, 3600, "s"),
    vol.Required(CONF_STOP_DELAY, default=300): _num(0, 3600, "s"),
    vol.Required(CONF_MIN_ON, default=0): _num(0, 7200, "s"),
    vol.Required(CONF_MIN_OFF, default=0): _num(0, 7200, "s"),
    vol.Optional(CONF_ALLOW_ENTITY): _ent(["binary_sensor", "input_boolean", "switch"]),
    vol.Required(CONF_CHEAP, default=False): bool,
}


class DeviceSubentryFlow(ConfigSubentryFlow):
    def __init__(self) -> None:
        self._data: dict = {}

    async def async_step_user(self, user_input=None) -> SubentryFlowResult:
        if user_input is not None:
            self._data.update(user_input)
            if user_input[CONF_KIND] == KIND_CLIMATE:
                self._data[CONF_KIND] = KIND_SWITCH      # an air conditioner is a switched device
                return await self.async_step_climate()
            return await (self.async_step_charger() if user_input[CONF_KIND] == KIND_CURRENT
                          else self.async_step_switch())
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required(CONF_NAME): str,
            vol.Required(CONF_KIND, default=KIND_CURRENT): sel.SelectSelector(sel.SelectSelectorConfig(
                options=[KIND_CURRENT, KIND_SWITCH, KIND_CLIMATE], translation_key="kind")),
        }))

    async def async_step_charger(self, user_input=None) -> SubentryFlowResult:
        if user_input is not None:
            self._data.update(user_input)
            return self.async_create_entry(title=self._data[CONF_NAME], data=self._data)
        return self.async_show_form(step_id="charger", data_schema=vol.Schema({
            vol.Optional(CONF_LOAD_POWER): _ent(["sensor"]),
            vol.Optional(CONF_CONNECTOR): _ent(["sensor", "binary_sensor"]),
            vol.Optional(CONF_CONNECTED_STATES, default=DEFAULT_CONNECTED_STATES): str,
            vol.Optional(CONF_CURRENT_ENTITY): _ent(["number", "input_number"]),
            vol.Optional(CONF_ENABLE_ENTITY): _ent(["switch", "select", "input_boolean"]),
            vol.Optional(CONF_ENABLE_ON, default=DEFAULT_ENABLE_ON): str,
            vol.Optional(CONF_ENABLE_OFF, default=DEFAULT_ENABLE_OFF): str,
            vol.Required(CONF_MIN_CURRENT, default=6): _num(1, 32, "A"),
            vol.Required(CONF_MAX_CURRENT, default=16): _num(1, 80, "A"),
            vol.Required(CONF_PHASES, default=3): _num(1, 3),
            vol.Required(CONF_VOLTAGE, default=230): _num(100, 260, "V"),
            **COMMON,
        }))

    async def async_step_climate(self, user_input=None) -> SubentryFlowResult:
        if user_input is not None:
            self._data.update(user_input)
            return self.async_create_entry(title=self._data[CONF_NAME], data=self._data)
        common = {k: v for k, v in COMMON.items() if k.schema not in (CONF_MIN_ON, CONF_MIN_OFF)}
        return self.async_show_form(step_id="climate", data_schema=vol.Schema({
            vol.Required(CONF_ENABLE_ENTITY): _ent(["climate"]),
            vol.Required(CONF_RATED_POWER, default=1200): _num(50, 50000, "W"),
            vol.Optional(CONF_LOAD_POWER): _ent(["sensor"]),
            vol.Required(CONF_MIN_ON, default=300): _num(0, 7200, "s"),   # protect the compressor
            vol.Required(CONF_MIN_OFF, default=300): _num(0, 7200, "s"),
            **common,
        }))

    async def async_step_switch(self, user_input=None) -> SubentryFlowResult:
        if user_input is not None:
            self._data.update(user_input)
            return self.async_create_entry(title=self._data[CONF_NAME], data=self._data)
        return self.async_show_form(step_id="switch", data_schema=vol.Schema({
            vol.Required(CONF_ENABLE_ENTITY): _ent(["switch", "input_boolean", "light", "fan", "climate"]),
            vol.Required(CONF_RATED_POWER, default=1000): _num(50, 50000, "W"),
            vol.Optional(CONF_LOAD_POWER): _ent(["sensor"]),
            **COMMON,
        }))
