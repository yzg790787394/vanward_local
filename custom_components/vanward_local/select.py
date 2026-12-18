"""Select entities: bathroom mode and cruise mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import BATH_MODES, CRUISE_MODE_OPTIONS, DOMAIN
from .coordinator import VanwardLocalCoordinator
from .entity import VanwardLocalEntity

_NAME_TO_VALUE = {name: value for value, name in BATH_MODES.items()}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: VanwardLocalCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([VanwardModeSelect(coordinator), VanwardCruiseModeSelect(coordinator)])


class VanwardModeSelect(VanwardLocalEntity, SelectEntity):
    _attr_icon = "mdi:shower-head"
    _attr_options = list(BATH_MODES.values())

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "bath_mode", "卫浴模式")

    @property
    def current_option(self) -> str | None:
        return BATH_MODES.get(self._coordinator.mode)

    async def async_select_option(self, option: str) -> None:
        value = _NAME_TO_VALUE.get(option)
        if value is None:
            return
        await self._coordinator.set_mode(value)
        self.async_write_ha_state()


class VanwardCruiseModeSelect(VanwardLocalEntity, SelectEntity):
    """巡航模式：关闭/全天候/点动/预约/自学习（idx34 + idx2标志位组合）."""

    _attr_icon = "mdi:sync-circle"
    _attr_options = CRUISE_MODE_OPTIONS

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "cruise_mode", "巡航模式")

    @property
    def current_option(self) -> str:
        return self._coordinator.cruise_mode

    async def async_select_option(self, option: str) -> None:
        await self._coordinator.set_cruise_mode(option)
        self.async_write_ha_state()