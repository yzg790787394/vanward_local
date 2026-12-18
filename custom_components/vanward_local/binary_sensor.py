"""Binary sensors: heating / water flow / fan / antifreeze (idx4 activity bits)."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
            VanwardHeatingSensor(coordinator),
            VanwardWaterFlowSensor(coordinator),
            VanwardFanSensor(coordinator),
            VanwardAntifreezeSensor(coordinator),
            VanwardTapDrawSensor(coordinator),
        ]
    )


class VanwardHeatingSensor(VanwardLocalEntity, BinarySensorEntity):
    _attr_icon = "mdi:fire"
    _attr_device_class = BinarySensorDeviceClass.HEAT

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "heating", "加热状态")

    @property
    def is_on(self) -> bool:
        return self._coordinator.heating


class VanwardWaterFlowSensor(VanwardLocalEntity, BinarySensorEntity):
    _attr_icon = "mdi:water"

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "water_flow", "通水状态")

    @property
    def is_on(self) -> bool:
        return self._coordinator.water_flowing


class VanwardFanSensor(VanwardLocalEntity, BinarySensorEntity):
    _attr_icon = "mdi:fan"

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "fan", "风扇状态")

    @property
    def is_on(self) -> bool:
        return self._coordinator.fan_running


class VanwardAntifreezeSensor(VanwardLocalEntity, BinarySensorEntity):
    _attr_icon = "mdi:snowflake"

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "antifreeze", "防冻功能")

    @property
    def is_on(self) -> bool:
        return self._coordinator.antifreeze


class VanwardTapDrawSensor(VanwardLocalEntity, BinarySensorEntity):
    """龙头热水使用（idx4 bit4）：开龙头时置位，巡航加热不置位，可区分洗澡/巡航."""

    _attr_icon = "mdi:shower-head"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "tap_draw", "龙头热水使用")

    @property
    def is_on(self) -> bool:
        return self._coordinator.tap_draw