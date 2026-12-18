"""Number entity: target temperature with real device step validation."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import ALLOWED_TEMPS, DOMAIN, TEMP_MAX, TEMP_MIN
from .coordinator import VanwardLocalCoordinator
from .entity import VanwardLocalEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: VanwardLocalCoordinator = hass.data[DOMAIN][entry.entry_id]
    # v1.5.1：巡航保温温度实体已按用户要求移除（长数组直写 idx20 实测
    # 透传实时传感位会触发热水器保护性关机，风险大于收益，见 README）
    async_add_entities([VanwardTemperatureNumber(coordinator)])


class VanwardTemperatureNumber(VanwardLocalEntity, NumberEntity):
    _attr_icon = "mdi:thermometer"
    _attr_native_min_value = TEMP_MIN
    _attr_native_max_value = TEMP_MAX
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "temperature", "设定温度")

    @property
    def native_value(self) -> float:
        return self._coordinator.temperature

    async def async_set_native_value(self, value: float) -> None:
        v = int(value)
        if v not in ALLOWED_TEMPS:
            raise ServiceValidationError(
                f"{v}℃ 不是该机型的合法档位（30~48每1℃，之后50/55/60/65），"
                "非法值会被热水器静默拒绝"
            )
        await self._coordinator.set_temperature(v)
        self.schedule_update_ha_state()