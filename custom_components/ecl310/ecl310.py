"""Danfoss ECL 310 Modbus TCP device."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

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


def _temp(raw: int, decimals: int = 1) -> float | None:
    """Convert a raw register value to °C, returning None for sentinel/error values."""
    v = round(_s16(raw) * 0.01, decimals)
    return v if -40.0 <= v <= 130.0 else None


def _raw(registers: Sequence[int], offset: int) -> int:
    """An unscaled register, e.g. an operating mode."""
    return registers[offset]


def _temperature(registers: Sequence[int], offset: int) -> float | None:
    """A measured temperature in 0.01 °C."""
    return _temp(registers[offset])


def _temperature_2(registers: Sequence[int], offset: int) -> float | None:
    """A measured temperature in 0.01 °C, kept at both decimals."""
    return _temp(registers[offset], decimals=2)


def _setpoint(registers: Sequence[int], offset: int) -> float:
    """A temperature setpoint in 0.1 °C."""
    return round(_s16(registers[offset]) * 0.1, 1)


def _tenths(registers: Sequence[int], offset: int) -> float:
    """An unsigned 32-bit value in tenths, spanning two registers."""
    return round(_u32(registers[offset], registers[offset + 1]) * 0.1, 1)


def _tenths_rounded(registers: Sequence[int], offset: int) -> float:
    """An unsigned 32-bit value in tenths, rounded to a whole number."""
    return round(_u32(registers[offset], registers[offset + 1]) * 0.1, 0)


@dataclass(frozen=True)
class _Value:
    """One value of a block: the device attribute it sets and how to decode it."""

    attribute: str
    offset: int
    decode: Callable[[Sequence[int], int], float | None]


@dataclass(frozen=True)
class _Block:
    """One read request and the values it carries."""

    name: str
    start: int
    count: int
    values: tuple[_Value, ...]
    holding: bool = False


_SLOW_BLOCKS: tuple[_Block, ...] = (
    _Block(
        "Outside temperature",
        REG_OUTSIDE_TEMP,
        1,
        (_Value("outside_temp", 0, _temperature),),
    ),
    _Block(
        "Outside temperature min",
        REG_OUTSIDE_MIN,
        1,
        (_Value("outside_temp_min", 0, _temperature),),
    ),
    _Block(
        "Outside temperature max",
        REG_OUTSIDE_MAX,
        1,
        (_Value("outside_temp_max", 0, _temperature),),
    ),
    _Block(
        "Status",
        REG_HEATING_STATUS,
        2,
        (
            _Value("heating_status", 0, _raw),
            _Value("warmwater_status", 1, _raw),
        ),
        holding=True,
    ),
    _Block(
        "Sonometer totals",
        REG_SONOMETER_VOLUME,
        4,
        (
            _Value("sonometer_volume", 0, _tenths),
            _Value("sonometer_energy", 2, _tenths_rounded),
        ),
    ),
)

_FAST_BLOCKS: tuple[_Block, ...] = (
    _Block(
        "Sonometer live",
        REG_SONOMETER_T_FLOW,
        6,
        (
            _Value("sonometer_t_flow", 0, _temperature_2),
            _Value("sonometer_t_return", 1, _temperature_2),
            _Value("sonometer_flow", 2, _tenths),
            _Value("sonometer_power", 4, _tenths),
        ),
    ),
    _Block(
        "Circuit temperature",
        REG_HEATING_FLOW_TEMP,
        4,
        (
            _Value("heating_flow_temp", 0, _temperature),
            _Value("warmwater_flow_temp", 1, _temperature),
            _Value("heating_return_temp", 2, _temperature),
            _Value("warmwater_return_temp", 3, _temperature),
        ),
    ),
    _Block(
        "Operating mode",
        REG_HEATING_OP_MODE,
        2,
        (
            _Value("heating_op_mode", 0, _raw),
            _Value("warmwater_op_mode", 1, _raw),
        ),
        holding=True,
    ),
    _Block(
        "Heating setpoint",
        REG_HEATING_COMFORT_TEMP,
        2,
        (
            _Value("heating_comfort_temp", 0, _setpoint),
            _Value("heating_saving_temp", 1, _setpoint),
        ),
        holding=True,
    ),
    _Block(
        "Warm water setpoint",
        REG_WARMWATER_COMFORT_TEMP,
        2,
        (
            _Value("warmwater_comfort_temp", 0, _setpoint),
            _Value("warmwater_saving_temp", 1, _setpoint),
        ),
        holding=True,
    ),
)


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
        await self._poll(_SLOW_BLOCKS)

    async def async_update_fast(self) -> None:
        """Read fast registers: circuit temps, op modes, setpoints, sonometer live."""
        await self._poll(_FAST_BLOCKS)

    async def _poll(self, blocks: tuple[_Block, ...]) -> None:
        """Read the blocks of one poll in order.

        Single refused blocks are normal, e.g. without a Sonometer; a poll
        without any answer is a controller that cannot be read.
        """
        async with self._lock:
            await self._connect()
            assert self._client is not None
            answered = False
            try:
                for block in blocks:
                    if await self._read_block(self._client, block):
                        answered = True
            except ModbusException as err:
                raise ConnectionError(f"Modbus read error: {err}") from err
            if not answered:
                raise ConnectionError(
                    "ECL 310 refused every register block of the poll"
                )

    async def _read_block(self, client: AsyncModbusTcpClient, block: _Block) -> bool:
        """Read one block into its attributes; False if the controller refused it.

        A refused block must not keep showing its last values as if they were
        current, so its attributes are cleared. It is reported once when it
        starts failing and once when it is back, not on every poll.
        """
        read = (
            client.read_holding_registers
            if block.holding
            else client.read_input_registers
        )
        result = await read(block.start, count=block.count, device_id=self._slave)
        if result.isError():
            for value in block.values:
                setattr(self, value.attribute, None)
            if block.name not in self._failed_blocks:
                self._failed_blocks.add(block.name)
                _LOGGER.warning(
                    "%s read failed, its values are unavailable until it recovers: %s",
                    block.name,
                    result,
                )
            return False
        if block.name in self._failed_blocks:
            self._failed_blocks.discard(block.name)
            _LOGGER.info("%s read works again", block.name)
        for value in block.values:
            setattr(self, value.attribute, value.decode(result.registers, value.offset))
        return True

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
