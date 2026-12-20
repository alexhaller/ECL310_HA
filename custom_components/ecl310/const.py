"""Constants for the Danfoss ECL 310 integration."""

from __future__ import annotations

DOMAIN = "ecl310"

DEFAULT_PORT = 502
DEFAULT_SLAVE = 1

CONF_SLAVE = "slave_id"
CONF_ACTIVE_INTERVAL = "active_interval"
DEFAULT_ACTIVE_INTERVAL = 5
IDLE_INTERVAL_S = 30
SLOW_INTERVAL_S = 30

OPERATING_MODES: dict[int, str] = {
    0: "manual",
    1: "scheduled",
    2: "comfort",
    3: "setback",
    4: "frost_protection",
}

# Input register addresses
REG_OUTSIDE_TEMP = 10200
REG_OUTSIDE_MIN = 10499
REG_OUTSIDE_MAX = 10504
REG_HEATING_FLOW_TEMP = 10202

REG_SONOMETER_T_FLOW = 6005
REG_SONOMETER_VOLUME = 6011  # uint32 (2 registers)

# Holding register addresses
REG_HEATING_OP_MODE = 4200
REG_WARMWATER_OP_MODE = 4201
REG_HEATING_STATUS = 4210
REG_HEATING_COMFORT_TEMP = 11179
REG_HEATING_SAVING_TEMP = 11180
REG_WARMWATER_COMFORT_TEMP = 12189
REG_WARMWATER_SAVING_TEMP = 12190
