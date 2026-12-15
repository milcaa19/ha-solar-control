"""Constants for Solar Control."""

DOMAIN = "solar_control"
SUBENTRY_DEVICE = "device"

# site (config entry)
CONF_GRID_POWER = "grid_power_entity"
CONF_GRID_INVERT = "grid_invert"
CONF_BATTERY_SOC = "battery_soc_entity"
CONF_BATTERY_PRIORITY_SOC = "battery_priority_soc"
CONF_RESIDUAL = "residual_power"
CONF_BATTERY_POWER = "battery_power_entity"
CONF_BATTERY_DISCHARGE_POSITIVE = "battery_discharge_positive"
CONF_PV_POWER = "pv_power_entity"
CONF_PV_AVAILABLE = "pv_available_entity"
CONF_PRICE_ENTITY = "price_entity"
CONF_CHEAP_LIMIT = "cheap_price_limit"

# device (subentry)
CONF_NAME = "name"
CONF_KIND = "kind"  # "current" | "switch"
CONF_PRIORITY = "priority"
CONF_LOAD_POWER = "load_power_entity"
CONF_CONNECTOR = "connector_entity"
CONF_CONNECTED_STATES = "connected_states"
CONF_ALLOW_ENTITY = "allow_entity"
CONF_CURRENT_ENTITY = "current_entity"
CONF_ENABLE_ENTITY = "enable_entity"
CONF_ENABLE_ON = "enable_on_option"
CONF_ENABLE_OFF = "enable_off_option"
CONF_MIN_CURRENT = "min_current"
CONF_MAX_CURRENT = "max_current"
CONF_VOLTAGE = "voltage"
CONF_PHASES = "phases"
CONF_RATED_POWER = "rated_power"
CONF_START_DELAY = "start_delay"
CONF_STOP_DELAY = "stop_delay"
CONF_MIN_ON = "min_on"
CONF_MIN_OFF = "min_off"
CONF_CHEAP = "cheap_enabled"

KIND_CURRENT = "current"
KIND_SWITCH = "switch"

MODE_OFF = "off"
MODE_SMART = "smart"
MODE_FAST = "fast"
MODES = [MODE_OFF, MODE_SMART, MODE_FAST]

DEFAULT_CONNECTED_STATES = "connected,charging,on,home"
DEFAULT_ENABLE_ON = "Fast"
DEFAULT_ENABLE_OFF = "Stop"
UPDATE_INTERVAL_SECONDS = 10
BATTERY_FULL_SOC = 95  # at or above this the battery takes no more, so a curtailing inverter may hold PV back
RECONCILE_GRACE_SECONDS = 30  # after a command, give the device this long before judging its state

PLAN_PLATFORMS = ["select", "sensor", "switch", "time", "number"]
