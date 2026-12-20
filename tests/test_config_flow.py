"""Config and options flow of the ECL 310 integration."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from pymodbus.exceptions import ModbusIOException
from pymodbus.pdu import ExceptionResponse
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ecl310.const import (
    CONF_ACTIVE_INTERVAL,
    CONF_SLAVE,
    DOMAIN,
    REG_OUTSIDE_TEMP,
)

from .conftest import ENTRY_DATA, HOST, FakeModbusClient


async def _submit(hass: HomeAssistant, user_input: dict) -> dict:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(result["flow_id"], user_input)


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("modbus")
async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    result = await _submit(hass, {"host": f"  {HOST} "})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"ECL 310 ({HOST})"
    assert result["data"] == ENTRY_DATA
    assert result["result"].unique_id == HOST


@pytest.mark.parametrize("host", ["ecl310", "fd00::1"])
@pytest.mark.usefixtures("modbus")
async def test_any_host_that_connects_is_accepted(
    hass: HomeAssistant, host: str
) -> None:
    result = await _submit(hass, {"host": host})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == host


@pytest.mark.usefixtures("modbus")
async def test_cannot_connect(hass: HomeAssistant) -> None:
    with patch.object(FakeModbusClient, "connect", autospec=True, return_value=False):
        result = await _submit(hass, {"host": HOST})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


@pytest.mark.parametrize(
    "answer",
    [
        {"return_value": ExceptionResponse(4, exception_code=2)},
        {"side_effect": ModbusIOException("no reply")},
    ],
    ids=["refused", "no reply"],
)
async def test_cannot_connect_when_the_test_read_fails(
    hass: HomeAssistant, modbus: type[FakeModbusClient], answer: dict
) -> None:
    """A port that accepts the connection is not yet a controller that answers."""
    with patch.object(
        FakeModbusClient, "read_input_registers", autospec=True, **answer
    ) as read:
        result = await _submit(hass, {"host": HOST, "port": 502, CONF_SLAVE: 9})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    assert read.await_args.kwargs == {"count": 1, "device_id": 9}
    assert read.await_args.args[1] == REG_OUTSIDE_TEMP
    assert not modbus.instances[0].connected


async def test_unexpected_error_is_unknown_and_logged(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """A bug must not be passed off as a controller that cannot be reached."""
    with patch(
        "custom_components.ecl310.config_flow.ECL310Device.async_probe",
        side_effect=RuntimeError("boom"),
    ):
        result = await _submit(hass, {"host": HOST})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unknown"}
    assert "Unexpected error testing the connection" in caplog.text
    assert "RuntimeError: boom" in caplog.text


@pytest.mark.usefixtures("modbus")
async def test_already_configured(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)

    result = await _submit(hass, {"host": HOST, "port": 502, CONF_SLAVE: 1})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.usefixtures("modbus")
async def test_options_flow_bounds_the_active_interval(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(config_entry.entry_id)

    with pytest.raises(InvalidData, match=CONF_ACTIVE_INTERVAL):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_ACTIVE_INTERVAL: 60}
        )

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ACTIVE_INTERVAL: 10}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {CONF_ACTIVE_INTERVAL: 10}


async def test_options_change_reloads_once_and_applies_the_interval(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)
    assert len(modbus.instances) == 1

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ACTIVE_INTERVAL: 10}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.state is ConfigEntryState.LOADED
    # Every setup builds one client, so a second reload would leave a third
    assert len(modbus.instances) == 2
    assert not modbus.instances[0].connected
    assert modbus.instances[1].connected

    coordinator = config_entry.runtime_data.coordinator
    modbus.instances[1].input[6008] = 125  # flow 12.5
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(seconds=10)


async def test_reconfigure_reloads_once(
    hass: HomeAssistant,
    modbus: type[FakeModbusClient],
    config_entry: MockConfigEntry,
) -> None:
    await _setup(hass, config_entry)
    result = await config_entry.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.168.1.99", "port": 1502, CONF_SLAVE: 2}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.state is ConfigEntryState.LOADED
    # The setup, the connection test of the flow, and one client for the one reload
    assert [client.host for client in modbus.instances] == [
        HOST,
        "192.168.1.99",
        "192.168.1.99",
    ]
    assert not modbus.instances[0].connected
    assert modbus.instances[2].port == 1502
    assert modbus.instances[2].connected


@pytest.mark.usefixtures("modbus")
async def test_reconfigure_moves_the_host_and_keeps_the_identity(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """Entities are keyed on the unique id, so it must survive a new host."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.168.1.99", "port": 1502, CONF_SLAVE: 2}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data == {"host": "192.168.1.99", "port": 1502, CONF_SLAVE: 2}
    assert config_entry.unique_id == HOST
    assert config_entry.title == "ECL 310 (192.168.1.99)"


@pytest.mark.usefixtures("modbus")
async def test_reconfigure_shows_the_error_of_a_failed_connection_test(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)

    with patch.object(FakeModbusClient, "connect", autospec=True, return_value=False):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": "192.168.1.99", "port": 1502, CONF_SLAVE: 2}
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert result["errors"] == {"base": "cannot_connect"}
    assert config_entry.data == ENTRY_DATA


@pytest.mark.usefixtures("modbus")
async def test_reconfigure_refuses_the_host_of_another_entry(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)
    MockConfigEntry(
        domain=DOMAIN,
        unique_id="192.168.1.99",
        data={**ENTRY_DATA, "host": "192.168.1.99"},
    ).add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.168.1.99", "port": 502, CONF_SLAVE: 1}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert config_entry.data == ENTRY_DATA


@pytest.mark.usefixtures("modbus")
async def test_user_flow_refuses_a_host_an_entry_was_moved_to(
    hass: HomeAssistant,
) -> None:
    MockConfigEntry(
        domain=DOMAIN, unique_id="192.168.1.2", data={**ENTRY_DATA, "host": HOST}
    ).add_to_hass(hass)

    result = await _submit(hass, {"host": HOST})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
