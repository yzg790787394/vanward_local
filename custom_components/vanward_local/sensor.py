"""Sensors: inlet/outlet temperature, water/gas totals, raw array (diagnostic)."""

from __future__ import annotations

import json

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature, UnitOfVolume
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
            VanwardInletTempSensor(coordinator),
            VanwardOutletTempSensor(coordinator),
            VanwardTotalWaterSensor(coordinator),
            VanwardTotalGasSensor(coordinator),
            VanwardFanRpmSensor(coordinator),
            VanwardFlowRateSensor(coordinator),
            VanwardBurnerFlagSensor(coordinator),
            VanwardGasValveSensor(coordinator),
            VanwardReturnTempSensor(coordinator),
            VanwardRawStatusSensor(coordinator),
        ]
    )


class VanwardInletTempSensor(VanwardLocalEntity, SensorEntity):
    _attr_icon = "mdi:thermometer-low"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "inlet_temp", "进水温度")

    @property
    def native_value(self) -> int | None:
        return self._coordinator.inlet_temp


class VanwardOutletTempSensor(VanwardLocalEntity, SensorEntity):
    _attr_icon = "mdi:thermometer-high"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "outlet_temp", "出水温度")

    @property
    def native_value(self) -> int | None:
        return self._coordinator.outlet_temp


# v1.4.0：巡航保温温度（idx20）已实锤可写，只读传感器迁移为
# number 实体"巡航保温温度"（见 number.py），此处不再重复建 sensor。


class VanwardTotalWaterSensor(VanwardLocalEntity, SensorEntity):
    """总耗水量 m³（×0.1原始值）。App注明断电清零，用TOTAL_INCREASING兼容重置."""

    _attr_icon = "mdi:water-outline"
    _attr_device_class = SensorDeviceClass.WATER
    _attr_native_unit_of_measurement = UnitOfVolume.CUBIC_METERS
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "total_water", "总耗水量")

    @property
    def native_value(self) -> float | None:
        return self._coordinator.total_water


class VanwardTotalGasSensor(VanwardLocalEntity, SensorEntity):
    """总耗气量 m³（×0.1原始值）。App注明断电清零，用TOTAL_INCREASING兼容重置."""

    _attr_icon = "mdi:fire-circle"
    _attr_device_class = SensorDeviceClass.GAS
    _attr_native_unit_of_measurement = UnitOfVolume.CUBIC_METERS
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "total_gas", "总耗气量")

    @property
    def native_value(self) -> float | None:
        return self._coordinator.total_gas


class VanwardFanRpmSensor(VanwardLocalEntity, SensorEntity):
    """风机转速RPM（点火/燃烧/后清扫全过程实测），诊断用."""

    _attr_icon = "mdi:fan-speed-1"
    _attr_native_unit_of_measurement = "RPM"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "fan_rpm", "风机转速")

    @property
    def native_value(self) -> int | None:
        return self._coordinator.fan_rpm


class VanwardFlowRateSensor(VanwardLocalEntity, SensorEntity):
    """实时水流量 L/min（idx13×0.1）.

    ✅ App对照实锤（2026-12）：idx13=64/65/73 ↔ App实时产水 6.4/6.5/7.3 L/min.
    """

    _attr_icon = "mdi:water-pump"
    _attr_native_unit_of_measurement = "L/min"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "flow_rate", "实时水流量")

    @property
    def native_value(self) -> float | None:
        return self._coordinator.flow_rate


class VanwardBurnerFlagSensor(VanwardLocalEntity, SensorEntity):
    """燃烧标志（idx23原始值0/1），诊断用.

    2026-12 抓包：燃烧调节段≈恒为1，点火前/熄火后=0；
    龙头用水升温段曾短暂=0，故保留原始值不折算为布尔.
    """

    _attr_icon = "mdi:fire"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "burner_flag", "燃烧标志")

    @property
    def native_value(self) -> int | None:
        return self._coordinator.burner_flag


class VanwardGasValveSensor(VanwardLocalEntity, SensorEntity):
    """疑似燃气比例阀开度原始值（idx27），诊断用.

    2026-12 抓包特征：熄火=0 → 预扫风阶段=680 → 燃烧调节段431~500 →
    熄火后短暂残留一帧再归0。App"实时耗气"经物理核算疑为派生值，无单一下标
    线性对应，本实体仅供继续逆向对照.
    """

    _attr_icon = "mdi:gauge"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "gas_valve", "燃气阀开度(原始)")

    @property
    def native_value(self) -> int | None:
        return self._coordinator.gas_valve_raw


class VanwardReturnTempSensor(VanwardLocalEntity, SensorEntity):
    """疑似回水/换热器温度（巡航循环及用水期间缓升、关水后保持），诊断用，待进一步验证."""

    _attr_icon = "mdi:thermometer-chevron-up"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "return_temp", "回水温度")

    @property
    def native_value(self) -> int | None:
        return self._coordinator.return_temp


class VanwardRawStatusSensor(VanwardLocalEntity, SensorEntity):
    """原始状态数组（实测47元素），供继续逆向其余字段用（默认禁用）."""

    _attr_icon = "mdi:code-json"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: VanwardLocalCoordinator) -> None:
        super().__init__(coordinator, "raw_status", "原始状态数组")

    @property
    def native_value(self) -> str | None:
        if not self._coordinator.raw:
            return None
        return json.dumps(self._coordinator.raw, separators=(",", ":"))