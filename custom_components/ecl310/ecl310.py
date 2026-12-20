"""Danfoss ECL 310 Modbus TCP device."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable
from typing import Any

from homeassistant.exceptions import HomeAssistantError
from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ModbusException

from .const import (
    REG_HEATING_COMFORT_TEMP,
    REG_HEATING_FLOW_TEMP,
    REG_HEATING_OP_MODE,
    REG_HEATING_STATUS,
    REG_OUTSIDE_MAX,
    REG_OUTSIDE_MIN,
    REG_OUTSIDE_TEMP,
    REG_SONOMETER_T_FLOW,
    REG_SONOMETER_VOLUME,
    REG_WARMWATER_COMFORT_TEMP,
)

_LOGGER = logging.getLogger(__name__)


def _s16(value: int) -> int:
    """Convert an unsigned 16-bit register value to signed."""
    return value if value < 32768 else value - 65536


def _u32(high: int, low: int) -> int:
    """Combine two 16-bit registers into an unsigned 32-bit value."""
    return (high << 16) | low


def _temp(raw: int, scale: float = 0.01, decimals: int = 1) -> float | None:
    """Convert a raw register value to °C, returning None for sentinel/error values."""
    v = round(_s16(raw) * scale, decimals)
    return v if -40.0 <= v <= 130.0 else None


class ECL310Device:
    """Communicates with the ECL 310 via Modbus TCP."""

    def __init__(self, host: str, port: int, slave: int) -> None:
        self._host = host
        self._port = port
        self._slave = slave
        self._client: AsyncModbusTcpClient | None = None
        # Both coordinators and the entity writes share the one connection
        self._lock = asyncio.Lock()
        # Register blocks whose last read the controller answered with an error
        self._failed_blocks: set[str] = set()
        # Whether the controller answered any block of the poll that is running
        self._poll_answered = False

        # Input register values
        self.outside_temp: float | None = None
        self.outside_temp_min: float | None = None
        self.outside_temp_max: float | None = None
        self.heating_flow_temp: float | None = None
        self.heating_return_temp: float | None = None
        self.warmwater_flow_temp: float | None = None
        self.warmwater_return_temp: float | None = None

        # Sonometer
        self.sonometer_t_flow: float | None = None
        self.sonometer_t_return: float | None = None
        self.sonometer_flow: float | None = None
        self.sonometer_power: float | None = None
        self.sonometer_volume: float | None = None
        self.sonometer_energy: float | None = None

        # Holding register values
        self.heating_op_mode: int | None = None
        self.warmwater_op_mode: int | None = None
        self.heating_status: int | None = None
        self.warmwater_status: int | None = None
        self.heating_comfort_temp: float | None = None
        self.heating_saving_temp: float | None = None
        self.warmwater_comfort_temp: float | None = None
        self.warmwater_saving_temp: float | None = None

    @property
    def failed_blocks(self) -> frozenset[str]:
        """Register blocks the controller currently refuses to read."""
        return frozenset(self._failed_blocks)

    async def _connect(self) -> None:
        """Open and verify the Modbus TCP connection; the caller holds the lock."""
        if self._client is None:
            self._client = AsyncModbusTcpClient(host=self._host, port=self._port)
        if not self._client.connected:
            await self._client.connect()
            if not self._client.connected:
                raise ConnectionError(
                    f"Cannot connect to ECL310 at {self._host}:{self._port}"
                )

    async def async_probe(self) -> None:
        """Connect and read the outside temperature, a register every unit has.

        Raises ConnectionError if the controller is unreachable or does not
        answer the read with a value.
        """
        async with self._lock:
            await self._connect()
            assert self._client is not None
            try:
                result = await self._client.read_input_registers(
                    REG_OUTSIDE_TEMP, count=1, device_id=self._slave
                )
            except ModbusException as err:
                raise ConnectionError(f"Modbus read error: {err}") from err
        if result.isError():
            raise ConnectionError(f"ECL 310 refused the test read: {result}")

    async def async_close(self) -> None:
        """Close the Modbus TCP connection."""
        if self._client is not None:
            self._client.close()
            self._client = None

    async def async_update_slow(self) -> None:
        """Read slow registers: outside temp, min/max, status, sonometer totals."""
        async with self._lock:
            await self._connect()
            client = self._client
            assert client is not None
            slave = self._slave
            self._poll_answered = False
            try:
                await self._read_outside_temp(client, slave)
                await self._read_outside_minmax(client, slave)
                await self._read_holding_status(client, slave)
                await self._read_sonometer_totals(client, slave)
            except ModbusException as err:
                raise ConnectionError(f"Modbus read error: {err}") from err
            self._raise_if_nothing_answered()

    async def async_update_fast(self) -> None:
        """Read fast registers: circuit temps, op modes, setpoints, sonometer live."""
        async with self._lock:
            await self._connect()
            client = self._client
            assert client is not None
            slave = self._slave
            self._poll_answered = False
            try:
                await self._read_sonometer_live(client, slave)
                await self._read_circuit_temperatures(client, slave)
                await self._read_holding_modes(client, slave)
                await self._read_holding_heating_setpoints(client, slave)
                await self._read_holding_warmwater_setpoints(client, slave)
            except ModbusException as err:
                raise ConnectionError(f"Modbus read error: {err}") from err
            self._raise_if_nothing_answered()

    def _raise_if_nothing_answered(self) -> None:
        """Fail a poll whose every block the controller refused.

        Single refused blocks are normal, e.g. without a Sonometer; a poll
        without any answer is a controller that cannot be read.
        """
        if not self._poll_answered:
            raise ConnectionError("ECL 310 refused every register block of the poll")

    async def _read(
        self, block: str, request: Awaitable[Any], *fields: str
    ) -> list[int] | None:
        """Return the registers of one block, or None if the controller refused it.

        A refused block must not keep showing its last values as if they were
        current, so its fields are cleared. It is reported once when it starts
        failing and once when it is back, not on every poll.
        """
        result = await request
        if result.isError():
            for field in fields:
                setattr(self, field, None)
            if block not in self._failed_blocks:
                self._failed_blocks.add(block)
                _LOGGER.warning(
                    "%s read failed, its values are unavailable until it recovers: %s",
                    block,
                    result,
                )
            return None
        if block in self._failed_blocks:
            self._failed_blocks.discard(block)
            _LOGGER.info("%s read works again", block)
        self._poll_answered = True
        registers: list[int] = result.registers
        return registers

    async def _read_outside_temp(
        self, client: AsyncModbusTcpClient, slave: int
    ) -> None:
        r = await self._read(
            "Outside temperature",
            client.read_input_registers(REG_OUTSIDE_TEMP, count=1, device_id=slave),
            "outside_temp",
        )
        if r is not None:
            self.outside_temp = _temp(r[0])

    async def _read_circuit_temperatures(
        self, client: AsyncModbusTcpClient, slave: int
    ) -> None:
        # 10202–10205: heat_flow(0), ww_flow(1), heat_ret(2), ww_ret(3)
        r = await self._read(
            "Circuit temperature",
            client.read_input_registers(
                REG_HEATING_FLOW_TEMP, count=4, device_id=slave
            ),
            "heating_flow_temp",
            "warmwater_flow_temp",
            "heating_return_temp",
            "warmwater_return_temp",
        )
        if r is not None:
            self.heating_flow_temp = _temp(r[0])
            self.warmwater_flow_temp = _temp(r[1])
            self.heating_return_temp = _temp(r[2])
            self.warmwater_return_temp = _temp(r[3])

    async def _read_sonometer_live(
        self, client: AsyncModbusTcpClient, slave: int
    ) -> None:
        # 6005–6010: t_flow(0), t_return(1), flow uint32(2-3), power uint32(4-5)
        r = await self._read(
            "Sonometer live",
            client.read_input_registers(REG_SONOMETER_T_FLOW, count=6, device_id=slave),
            "sonometer_t_flow",
            "sonometer_t_return",
            "sonometer_flow",
            "sonometer_power",
        )
        if r is not None:
            self.sonometer_t_flow = _temp(r[0], decimals=2)
            self.sonometer_t_return = _temp(r[1], decimals=2)
            self.sonometer_flow = round(_u32(r[2], r[3]) * 0.1, 1)
            self.sonometer_power = round(_u32(r[4], r[5]) * 0.1, 1)

    async def _read_sonometer_totals(
        self, client: AsyncModbusTcpClient, slave: int
    ) -> None:
        # 6011–6014: volume uint32(0-1), energy uint32(2-3)
        r = await self._read(
            "Sonometer totals",
            client.read_input_registers(REG_SONOMETER_VOLUME, count=4, device_id=slave),
            "sonometer_volume",
            "sonometer_energy",
        )
        if r is not None:
            self.sonometer_volume = round(_u32(r[0], r[1]) * 0.1, 1)
            self.sonometer_energy = round(_u32(r[2], r[3]) * 0.1, 0)

    async def _read_outside_minmax(
        self, client: AsyncModbusTcpClient, slave: int
    ) -> None:
        r = await self._read(
            "Outside temperature min",
            client.read_input_registers(REG_OUTSIDE_MIN, count=1, device_id=slave),
            "outside_temp_min",
        )
        if r is not None:
            self.outside_temp_min = _temp(r[0])

        r = await self._read(
            "Outside temperature max",
            client.read_input_registers(REG_OUTSIDE_MAX, count=1, device_id=slave),
            "outside_temp_max",
        )
        if r is not None:
            self.outside_temp_max = _temp(r[0])

    async def _read_holding_modes(
        self, client: AsyncModbusTcpClient, slave: int
    ) -> None:
        r = await self._read(
            "Operating mode",
            client.read_holding_registers(
                REG_HEATING_OP_MODE, count=2, device_id=slave
            ),
            "heating_op_mode",
            "warmwater_op_mode",
        )
        if r is not None:
            self.heating_op_mode = r[0]
            self.warmwater_op_mode = r[1]

    async def _read_holding_status(
        self, client: AsyncModbusTcpClient, slave: int
    ) -> None:
        r = await self._read(
            "Status",
            client.read_holding_registers(REG_HEATING_STATUS, count=2, device_id=slave),
            "heating_status",
            "warmwater_status",
        )
        if r is not None:
            self.heating_status = r[0]
            self.warmwater_status = r[1]

    async def _read_holding_heating_setpoints(
        self, client: AsyncModbusTcpClient, slave: int
    ) -> None:
        r = await self._read(
            "Heating setpoint",
            client.read_holding_registers(
                REG_HEATING_COMFORT_TEMP, count=2, device_id=slave
            ),
            "heating_comfort_temp",
            "heating_saving_temp",
        )
        if r is not None:
            self.heating_comfort_temp = round(_s16(r[0]) * 0.1, 1)
            self.heating_saving_temp = round(_s16(r[1]) * 0.1, 1)

    async def _read_holding_warmwater_setpoints(
        self, client: AsyncModbusTcpClient, slave: int
    ) -> None:
        r = await self._read(
            "Warm water setpoint",
            client.read_holding_registers(
                REG_WARMWATER_COMFORT_TEMP, count=2, device_id=slave
            ),
            "warmwater_comfort_temp",
            "warmwater_saving_temp",
        )
        if r is not None:
            self.warmwater_comfort_temp = round(_s16(r[0]) * 0.1, 1)
            self.warmwater_saving_temp = round(_s16(r[1]) * 0.1, 1)

    async def _write(self, address: int, raw: int, what: str) -> None:
        """Write one holding register and turn every failure into a clear error."""
        try:
            async with self._lock:
                await self._connect()
                assert self._client is not None
                result = await self._client.write_register(
                    address, raw, device_id=self._slave
                )
        except (ModbusException, OSError) as err:
            raise HomeAssistantError(
                f"Cannot reach the ECL 310 to write register {address}: {err}"
            ) from err
        if result.isError():
            raise HomeAssistantError(
                f"ECL 310 rejected {what} for register {address}: {result}"
            )

    async def async_set_operating_mode(self, address: int, mode: int) -> None:
        """Write an operating mode to a holding register."""
        await self._write(address, mode, f"operating mode {mode}")

    async def async_set_temperature(
        self, address: int, value: float, scale: float
    ) -> None:
        """Write a scaled temperature to a holding register."""
        raw = round(value / scale)
        await self._write(address, raw, f"{value} (raw {raw})")
