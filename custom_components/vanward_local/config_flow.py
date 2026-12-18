"""Config flow: heater IP + auto-discovered fId."""

from __future__ import annotations

import ipaddress
import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .client import discover_fid
from .const import CONF_BROADCAST, CONF_FID, CONF_HEATER_IP, DOMAIN

_LOGGER = logging.getLogger(__name__)


class VanwardLocalConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._heater_ip: str = ""
        self._broadcast: str = ""

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            ip = user_input[CONF_HEATER_IP].strip()
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                errors[CONF_HEATER_IP] = "invalid_ip"
            if not errors:
                self._heater_ip = ip
                self._broadcast = (
                    user_input.get(CONF_BROADCAST, "").strip()
                    or ip.rsplit(".", 1)[0] + ".255"
                )
                fid = user_input.get(CONF_FID, "").strip()
                if not fid:
                    fid = await discover_fid(ip) or ""
                if fid:
                    return await self._create_entry(fid)
                errors["base"] = "no_broadcast"
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HEATER_IP, default="192.168.1.11"): str,
                    vol.Optional(CONF_FID, default=""): str,
                    vol.Optional(CONF_BROADCAST, default=""): str,
                }
            ),
            errors=errors,
        )

    async def _create_entry(self, fid: str) -> ConfigFlowResult:
        await self.async_set_unique_id(fid)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=f"万和热水器 {self._heater_ip}",
            data={
                CONF_HEATER_IP: self._heater_ip,
                CONF_FID: fid,
                CONF_BROADCAST: self._broadcast,
            },
        )