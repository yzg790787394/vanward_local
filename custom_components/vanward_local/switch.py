"""Switch entities: power, water boost, E-cruise, single cruise."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import VanwardLocalCoordinator
from .entity import VanwardLocalEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: VanwardLocalCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            VanwardPowerSwitch(coordinator),
            VanwardWaterBoostSwitch(coordinator),
            VanwardECruiseSwitch(coordinator),
            VanwardSingleCruiseSwitch(coordinator),
        ]
    )


class VanwardPowerSwitch(VanwardLocalEntity, SwitchEntity):
    _attr_icon = "mdi:water-boiler"

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "power", "热水器开关")

    @property
    def is_on(self) -> bool:
        return self._coordinator.power == 1

    async def async_turn_on(self, **kwargs) -> None:
        await self._coordinator.set_power(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        await self._coordinator.set_power(False)
        self.async_write_ha_state()


class VanwardWaterBoostSwitch(VanwardLocalEntity, SwitchEntity):
    _attr_icon = "mdi:water-pump"

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "water_boost", "水增压")

    @property
    def is_on(self) -> bool:
        return self._coordinator.water_boost

    async def async_turn_on(self, **kwargs) -> None:
        await self._coordinator.set_water_boost(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        await self._coordinator.set_water_boost(False)
        self.async_write_ha_state()


class VanwardECruiseSwitch(VanwardLocalEntity, SwitchEntity):
    _attr_icon = "mdi:leaf-circle-outline"

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "e_cruise", "E享巡航")

    @property
    def is_on(self) -> bool:
        return self._coordinator.e_cruise

    async def async_turn_on(self, **kwargs) -> None:
        await self._coordinator.set_e_cruise(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        await self._coordinator.set_e_cruise(False)
        self.async_write_ha_state()


class VanwardSingleCruiseSwitch(VanwardLocalEntity, SwitchEntity):
    """单次巡航：置位后设备运行一轮巡航，预期设备自行清位（以广播回读为准）."""

    _attr_icon = "mdi:refresh-auto"

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "single_cruise", "单巡航")

    @property
    def is_on(self) -> bool:
        return self._coordinator.single_cruise

    async def async_turn_on(self, **kwargs) -> None:
        await self._coordinator.set_single_cruise(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        await self._coordinator.set_single_cruise(False)
        self.async_write_ha_state()