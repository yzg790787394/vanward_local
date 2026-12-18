"""Base entity for the Vanward local integration."""

from __future__ import annotations

from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo, Entity

from .const import DOMAIN, signal_update
from .coordinator import VanwardLocalCoordinator


class VanwardLocalEntity(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, coordinator: VanwardLocalCoordinator, key: str, name: str) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{coordinator.fid}_{key}"
        self._attr_name = name

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._coordinator.fid)},
            name="万和燃气热水器（本地）",
            manufacturer="Vanward 万和",
            model="本地UDP直连",
        )

    @property
    def available(self) -> bool:
        return self._coordinator.available

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, signal_update(self._coordinator.fid), self._handle_update
            )
        )

    def _handle_update(self) -> None:
        # v1.5.2：schedule_update_ha_state 是 HA 官方线程安全入口——
        # 无论分发来自事件循环还是任意其他线程，状态写入都被调度回
        # hass.loop 上执行，彻底规避 frame.py 的 verify_event_loop_thread
        # 校验（async_write_ha_state 在错误线程会直接抛 RuntimeError）。
        self.schedule_update_ha_state()