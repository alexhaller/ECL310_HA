"""Setup, entities, devices and the adaptive poll interval of the ECL 310."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.components.number import NumberService, NumberServiceArgument
from homeassistant.components.select import SelectService, SelectServiceArgument
from homeassistant.components.sensor import ATTR_STATE_CLASS
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_ENTITY_ID,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pymodbus.pdu import ExceptionResponse
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ecl310.const import (
    DOMAIN,
    IDLE_INTERVAL_S,
    REG_HEATING_COMFORT_TEMP,
    REG_HEATING_OP_MODE,
)
from custom_components.ecl310.sensor import (
    ECL310_SENSORS,
    SONOMETER_SENSORS,
    ECL310SensorDescription,
)

from .conftest import HOST, FakeModbusClient

# What the register map of conftest decodes to, by sensor key
SENSOR_VALUES: dict[str, float] = {
    "outside_temp": -3.5,
    "outside_temp_min": -8.0,
    "outside_temp_max": 12.0,
    "heating_flow_temp": 45.0,
    "heating_return_temp": 35.0,
    "heating_status": 3,
    "warmwater_flow_temp": 52.0,
    "warmwater_return_temp": 30.0,
    "warmwater_status": 4,
    "heating_op_mode_status": 1,
    "warmwater_op_mode_status": 2,
    "sonometer_t_flow": 60.0,
    "sonometer_t_return": 40.0,
    "sonometer_flow": 0.0,
    "sonometer_power": 0.0,
    "sonometer_volume": 1234.5,
    "sonometer_energy": 6789.0,
}


def _entity_id(hass: HomeAssistant, platform: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{HOST}_{key}"
    )
    assert entity_id is not None, key
    return entity_id


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_creates_entities(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    outside = hass.states.get(_entity_id(hass, "sensor", "outside_temp"))
    assert outside is not None
    assert float(outside.state) == -3.5
    comfort = hass.states.get(_entity_id(hass, "number", "heating_comfort_temp"))
    assert comfort is not None
    assert float(comfort.state) == 21.5
    mode = hass.states.get(_entity_id(hass, "select", "heating_op_mode"))
    assert mode is not None
    assert mode.state == "scheduled"


@pytest.mark.parametrize(
    ("description", "sonometer"),
    [
        *(pytest.param(d, False, id=d.key) for d in ECL310_SENSORS),
        *(pytest.param(d, True, id=d.key) for d in SONOMETER_SENSORS),
    ],
)
async def test_sensor_state(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
    description: ECL310SensorDescription,
    sonometer: bool,
) -> None:
    await _setup(hass, config_entry)
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)

    key = f"sonometer_{description.key}" if sonometer else description.key
    registry_entry = entity_registry.async_get(_entity_id(hass, "sensor", key))
    assert registry_entry is not None
    assert registry_entry.translation_key == description.translation_key
    assert registry_entry.entity_category is description.entity_category

    state = hass.states.get(registry_entry.entity_id)
    assert state is not None
    assert float(state.state) == SENSOR_VALUES[description.key]
    assert (
        state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        == description.native_unit_of_measurement
    )
    assert state.attributes.get(ATTR_DEVICE_CLASS) == description.device_class
    assert state.attributes.get(ATTR_STATE_CLASS) == description.state_class

    controller = device_registry.async_get_device_by_identifier(
        (DOMAIN, HOST), config_entry.entry_id
    )
    assert controller is not None
    assert registry_entry.device_id is not None
    device = device_registry.async_get(registry_entry.device_id)
    assert device is not None
    if sonometer:
        assert device.identifiers == {(DOMAIN, f"{HOST}_sonometer")}
        assert device.name == "Sonometer 40"
        assert device.via_device_id == controller.id
    else:
        assert device.id == controller.id
        assert device.via_device_id is None


async def test_sonometer_is_a_device_behind_the_controller(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)

    registry = dr.async_get(hass)
    controller = registry.async_get_device_by_identifier(
        (DOMAIN, HOST), config_entry.entry_id
    )
    sonometer = registry.async_get_device_by_identifier(
        (DOMAIN, f"{HOST}_sonometer"), config_entry.entry_id
    )
    assert controller is not None
    assert sonometer is not None
    assert sonometer.via_device_id == controller.id


async def test_number_writes_scaled_value(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)
    entity_id = _entity_id(hass, "number", "heating_comfort_temp")

    await hass.services.async_call(
        "number",
        NumberService.SET_VALUE,
        {ATTR_ENTITY_ID: entity_id, NumberServiceArgument.VALUE: 22.0},
        blocking=True,
    )

    assert (REG_HEATING_COMFORT_TEMP, 220) in modbus.instances[0].writes
    assert float(hass.states.get(entity_id).state) == 22.0


async def test_select_writes_mode(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)

    await hass.services.async_call(
        "select",
        SelectService.SELECT_OPTION,
        {
            ATTR_ENTITY_ID: _entity_id(hass, "select", "heating_op_mode"),
            SelectServiceArgument.OPTION: "comfort",
        },
        blocking=True,
    )

    assert (REG_HEATING_OP_MODE, 2) in modbus.instances[0].writes
    # The status sensor reads the same register, so the same refresh updates it
    status = hass.states.get(_entity_id(hass, "sensor", "heating_op_mode_status"))
    assert status is not None
    assert status.state == "2"


async def test_poll_speeds_up_while_heat_flows(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)
    coordinator = config_entry.runtime_data.coordinator
    assert coordinator.update_interval == timedelta(seconds=IDLE_INTERVAL_S)

    modbus.instances[0].input[6008] = 125  # flow 12.5
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(seconds=5)

    modbus.instances[0].input[6008] = 0
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(seconds=IDLE_INTERVAL_S)


async def test_unload_closes_the_connection(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)
    assert modbus.instances[0].connected

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    assert not modbus.instances[0].connected


async def test_failed_setup_closes_the_connection(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    """Every retry builds a new client; a failed one must not stay behind."""
    with patch.object(FakeModbusClient, "close", autospec=True) as close:
        with patch.object(
            FakeModbusClient, "connect", autospec=True, return_value=False
        ):
            config_entry.add_to_hass(hass)
            await hass.config_entries.async_setup(config_entry.entry_id)
            await hass.async_block_till_done()

        assert config_entry.state is ConfigEntryState.SETUP_RETRY
        assert close.call_count == len(modbus.instances) >= 1


async def test_setup_is_retried_when_the_controller_refuses_every_read(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    with (
        patch.object(
            FakeModbusClient,
            "read_input_registers",
            autospec=True,
            return_value=ExceptionResponse(4, exception_code=2),
        ),
        patch.object(
            FakeModbusClient,
            "read_holding_registers",
            autospec=True,
            return_value=ExceptionResponse(3, exception_code=2),
        ),
    ):
        config_entry.add_to_hass(hass)
        await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert not modbus.instances[0].connected


async def test_entities_are_unavailable_while_every_read_is_refused(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)
    coordinator = config_entry.runtime_data.coordinator
    entity_id = _entity_id(hass, "sensor", "heating_flow_temp")

    modbus.instances[0].refuse_reads = {6005, 10202, 4200, 11179, 12189}
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert not coordinator.last_update_success
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    # Only the Sonometer is missing: the poll counts again
    modbus.instances[0].refuse_reads = {6005}
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert coordinator.last_update_success
    assert float(hass.states.get(entity_id).state) == 45.0


async def test_diagnostics(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    from custom_components.ecl310.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    await _setup(hass, config_entry)

    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)

    assert diagnostics["entry"]["data"]["host"] == HOST
    assert diagnostics["values"]["outside_temp"] == -3.5
    assert diagnostics["failed_register_blocks"] == []
    assert set(diagnostics["coordinators"]) == {"ecl310_adaptive", "ecl310_slow"}
