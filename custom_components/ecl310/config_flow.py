"""Config flow for Danfoss ECL 310."""

from __future__ import annotations

import logging
from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from pymodbus.exceptions import ModbusException

from .const import (
    CONF_ACTIVE_INTERVAL,
    CONF_SLAVE,
    DEFAULT_ACTIVE_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_SLAVE,
    DOMAIN,
)
from .ecl310 import ECL310Device

_LOGGER = logging.getLogger(__name__)

STEP_USER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): str,
        probatio.Optional(CONF_PORT, default=DEFAULT_PORT): probatio.Coerce(int),
        probatio.Optional(CONF_SLAVE, default=DEFAULT_SLAVE): probatio.Coerce(int),
    }
)


class CannotConnect(HomeAssistantError):
    """Raised when connection to the device fails."""


class ECL310ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow for ECL 310."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ECL310OptionsFlow:
        return ECL310OptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            host: str = user_input[CONF_HOST].strip()
            port: int = user_input[CONF_PORT]
            slave: int = user_input[CONF_SLAVE]

            try:
                await _test_connection(host, port, slave)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error testing the connection")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(host)
                self._abort_if_unique_id_configured()
                # An entry moved to this host with Reconfigure keeps its old id
                self._async_abort_entries_match({CONF_HOST: host})
                return self.async_create_entry(
                    title=f"ECL 310 ({host})",
                    data={CONF_HOST: host, CONF_PORT: port, CONF_SLAVE: slave},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_SCHEMA,
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change host, port or slave ID without losing the entities.

        The entry's unique id is left alone: devices and entities are keyed on
        it, so they keep their IDs and history when the controller moves.
        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            host: str = user_input[CONF_HOST].strip()
            port: int = user_input[CONF_PORT]
            slave: int = user_input[CONF_SLAVE]

            try:
                await _test_connection(host, port, slave)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error testing the connection")
                errors["base"] = "unknown"
            else:
                if any(
                    host in (other.unique_id, other.data.get(CONF_HOST))
                    for other in self._async_current_entries(include_ignore=True)
                    if other.entry_id != entry.entry_id
                ):
                    return self.async_abort(reason="already_configured")
                return self.async_update_reload_and_abort(
                    entry,
                    title=f"ECL 310 ({host})",
                    data_updates={CONF_HOST: host, CONF_PORT: port, CONF_SLAVE: slave},
                )

        current = user_input or entry.data
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_HOST, default=current[CONF_HOST]): str,
                    probatio.Optional(
                        CONF_PORT, default=current[CONF_PORT]
                    ): probatio.Coerce(int),
                    probatio.Optional(
                        CONF_SLAVE, default=current[CONF_SLAVE]
                    ): probatio.Coerce(int),
                }
            ),
            errors=errors,
        )


class ECL310OptionsFlow(OptionsFlowWithReload):
    """Options flow for ECL 310; a changed option reloads the entry."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current = int(
            self.config_entry.options.get(CONF_ACTIVE_INTERVAL, DEFAULT_ACTIVE_INTERVAL)
        )
        schema = probatio.Schema(
            {
                probatio.Required(CONF_ACTIVE_INTERVAL, default=current): probatio.All(
                    probatio.Coerce(int), probatio.Range(min=2, max=30)
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)


async def _test_connection(host: str, port: int, slave: int) -> None:
    """Attempt a connection and a single register read."""
    device = ECL310Device(host=host, port=port, slave=slave)
    try:
        await device.async_probe()
    except (ModbusException, OSError) as err:
        raise CannotConnect from err
    finally:
        await device.async_close()
