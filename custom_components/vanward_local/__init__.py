"""Vanward local UDP integration entry point."""

from __future__ import annotations

import asyncio
import logging
import threading

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.event import async_track_time_interval

from datetime import timedelta

from .client import VanwardLocalClient
from .const import CONF_BROADCAST, CONF_FID, CONF_HEATER_IP, DOMAIN
from .coordinator import VanwardLocalCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})

    # v1.5.2 诊断：记录事件循环线程与 HA 校验线程是否一致（排查
    # frame.py "thread other than the event loop" 误报用）
    _LOGGER.info(
        "vanward_local setup: loop_thread_id=%s current_thread=%s uvloop=%s",
        getattr(hass, "loop_thread_id", "n/a"),
        threading.get_ident(),
        type(asyncio.get_running_loop()).__name__,
    )

    coordinator_holder: dict = {}

    def _dispatch(coord, status, cmd) -> None:
        # 运行在事件循环线程上（由 _on_state 经 call_soon_threadsafe 调度），
        # 实体 async_write_ha_state 必须在此线程调用，HA 会强校验。
        try:
            coord.handle_state(status, cmd)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Vanward local state dispatch failed")

    def _on_state(status: list[int], cmd: int) -> None:
        # UDP 回调线程安全入口：绝不在此线程直接触碰实体状态，
        # 一律切回 HA 事件循环再分发（否则 frame.py 报
        # "calls async_write_ha_state from a thread other than the event loop"）。
        coord = coordinator_holder.get("coord")
        if coord is None:
            return
        try:
            hass.loop.call_soon_threadsafe(_dispatch, coord, status, cmd)
        except RuntimeError:
            pass  # loop 已关闭（卸载中）

    client = VanwardLocalClient(
        entry.data[CONF_HEATER_IP],
        entry.data[CONF_FID],
        entry.data[CONF_BROADCAST],
        _on_state,
    )
    coordinator = VanwardLocalCoordinator(hass, client)
    coordinator_holder["coord"] = coordinator

    try:
        await client.start()
    except OSError as err:
        raise ConfigEntryNotReady(f"无法绑定UDP 7799端口: {err}") from err

    async def _tick(_now) -> None:
        await coordinator.async_tick()

    entry.async_on_unload(async_track_time_interval(hass, _tick, timedelta(seconds=10)))
    entry.async_on_unload(client.stop)

    hass.data[DOMAIN][entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok