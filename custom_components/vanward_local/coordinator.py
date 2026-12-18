"""State coordinator for the Vanward local integration."""

from __future__ import annotations

import logging
import time

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .client import VanwardLocalClient, build_short_array
from .const import (
    ACTIVITY_ANTIFREEZE,
    ACTIVITY_FAN,
    ACTIVITY_HEATING,
    ACTIVITY_TAP_DRAW,
    ACTIVITY_WATER_FLOW,
    AVAILABILITY_TIMEOUT,
    FLAG_ALL_DAY,
    FLAG_E_CRUISE,
    FLAG_JOG,
    FLAG_SINGLE_CRUISE,
    FLAG_WATER_BOOST,
    LONG_IDX_ACTIVITY,
    LONG_IDX_BURNER_FLAG,
    LONG_IDX_CRUISE_TEMP,
    LONG_IDX_FLAGS,
    LONG_IDX_FAN_RPM,
    LONG_IDX_FLOW_RATE,
    LONG_IDX_GAS_VALVE_RAW,
    LONG_IDX_INLET_TEMP,
    LONG_IDX_MODE,
    LONG_IDX_OUTLET_TEMP,
    LONG_IDX_POWER,
    LONG_IDX_RETURN_TEMP,
    LONG_IDX_SCHEDULE,
    LONG_IDX_SET_TEMP,
    LONG_IDX_TOTAL_GAS,
    LONG_IDX_TOTAL_WATER,
    QUERY_INTERVAL,
    SCHEDULE_AI,
    SCHEDULE_OFF,
    SCHEDULE_RESERVE,
    get_bit,
    set_bit,
    signal_update,
)

_LOGGER = logging.getLogger(__name__)


class VanwardLocalCoordinator:
    """Holds heater state, syncs from broadcasts, issues 0x01 writes."""

    def __init__(self, hass: HomeAssistant, client: VanwardLocalClient) -> None:
        self.hass = hass
        self.client = client
        self.fid = client.fid
        self.raw: list[int] = []
        # 控制面当前值（乐观更新 + 广播回读校正）
        self.power: int = 1
        self.temperature: float = 47.0
        self.mode: int = 1
        self.schedule: int = SCHEDULE_AI
        self.flags: int = FLAG_WATER_BOOST | FLAG_E_CRUISE
        self.cruise_temp: int | None = None
        self.inlet_temp: int | None = None
        self.outlet_temp: int | None = None
        self.return_temp: int | None = None
        self.fan_rpm: int | None = None
        self.flow_rate: float | None = None
        self.burner_flag: int | None = None
        self.gas_valve_raw: int | None = None
        self.activity: int = 0
        self.total_water: float | None = None
        self.total_gas: float | None = None
        self._last_query: float = 0.0

    # ------------------------------------------------------------ state in
    @callback
    def handle_state(self, status: list[int], cmd: int) -> None:
        self.raw = [int(x) if isinstance(x, (int, float)) else 0 for x in status]
        n = len(self.raw)
        if n > LONG_IDX_SET_TEMP:
            self.power = self.raw[LONG_IDX_POWER]
            self.flags = self.raw[LONG_IDX_FLAGS]
            self.temperature = float(self.raw[LONG_IDX_SET_TEMP])
        if n > LONG_IDX_MODE:
            self.mode = self.raw[LONG_IDX_MODE]
        if n > LONG_IDX_ACTIVITY:
            self.activity = self.raw[LONG_IDX_ACTIVITY]
        if n > LONG_IDX_OUTLET_TEMP:
            self.outlet_temp = self.raw[LONG_IDX_OUTLET_TEMP]
        if n > LONG_IDX_FLOW_RATE:
            self.flow_rate = round(0.1 * self.raw[LONG_IDX_FLOW_RATE], 1)
        if n > LONG_IDX_INLET_TEMP:
            self.inlet_temp = self.raw[LONG_IDX_INLET_TEMP]
        if n > LONG_IDX_FAN_RPM:
            self.fan_rpm = self.raw[LONG_IDX_FAN_RPM]
        if n > LONG_IDX_TOTAL_GAS:
            self.total_water = round(0.1 * self.raw[LONG_IDX_TOTAL_WATER], 1)
            self.total_gas = round(0.1 * self.raw[LONG_IDX_TOTAL_GAS], 1)
        if n > LONG_IDX_CRUISE_TEMP:
            self.cruise_temp = self.raw[LONG_IDX_CRUISE_TEMP]
        if n > LONG_IDX_BURNER_FLAG:
            self.burner_flag = self.raw[LONG_IDX_BURNER_FLAG]
        if n > LONG_IDX_RETURN_TEMP:
            self.return_temp = self.raw[LONG_IDX_RETURN_TEMP]
        if n > LONG_IDX_GAS_VALVE_RAW:
            self.gas_valve_raw = self.raw[LONG_IDX_GAS_VALVE_RAW]
        if n > LONG_IDX_SCHEDULE and self.raw[LONG_IDX_SCHEDULE] in (0, 1, 2):
            self.schedule = self.raw[LONG_IDX_SCHEDULE]
        async_dispatcher_send(self.hass, signal_update(self.fid))

    # ----------------------------------------------------------- state out
    def _short(self, **override) -> str:
        return build_short_array(
            override.get("power", self.power),
            override.get("temp", self.temperature),
            override.get("mode", self.mode),
            override.get("schedule", self.schedule),
            override.get("flags", self.flags),
        )

    async def set_power(self, on: bool) -> None:
        self.power = 1 if on else 0
        await self.client.send_control(self._short(power=self.power))

    async def set_temperature(self, value: float) -> None:
        self.temperature = float(value)
        await self.client.send_control(self._short(temp=self.temperature))

    async def set_mode(self, value: int) -> None:
        self.mode = int(value)
        await self.client.send_control(self._short(mode=self.mode))

    async def _set_flag(self, index: int, on: bool) -> None:
        self.flags = set_bit(self.flags, index, on)
        await self.client.send_control(self._short(flags=self.flags))

    async def set_water_boost(self, on: bool) -> None:
        await self._set_flag(2, on)

    async def set_e_cruise(self, on: bool) -> None:
        await self._set_flag(3, on)

    async def set_single_cruise(self, on: bool) -> None:
        await self._set_flag(0, on)

    # v1.5.1：set_cruise_temp（长数组直写 idx20）已移除。
    # 实测教训：长数组 0x01 写入帧会整帧透传 idx25/27 等**实时波动传感位**
    # （idx27 燃气阀开度每秒变化），固件疑似将整帧按控制值执行，触发保护性
    # 关机（滴滴声）。"最新帧+单点修改"仍不够安全，详见 README。

    async def set_cruise_mode(self, mode: str) -> None:
        flags = self.flags
        schedule = self.schedule
        if mode == "关闭":
            flags = set_bit(set_bit(flags, 1, False), 7, False)
            schedule = SCHEDULE_OFF
        elif mode == "全天候":
            flags = set_bit(set_bit(flags, 1, False), 7, True)
            schedule = SCHEDULE_OFF
        elif mode == "点动":
            flags = set_bit(set_bit(flags, 1, True), 7, False)
            schedule = SCHEDULE_OFF
        elif mode == "预约":
            flags = set_bit(set_bit(flags, 1, False), 7, False)
            schedule = SCHEDULE_RESERVE
        elif mode == "自学习":
            flags = set_bit(set_bit(flags, 1, False), 7, False)
            schedule = SCHEDULE_AI
        else:
            return
        self.flags = flags
        self.schedule = schedule
        await self.client.send_control(self._short(flags=flags, schedule=schedule))

    # ------------------------------------------------------------ read bits
    @property
    def heating(self) -> bool:
        return bool(self.activity & ACTIVITY_HEATING)

    @property
    def water_flowing(self) -> bool:
        return bool(self.activity & ACTIVITY_WATER_FLOW)

    @property
    def fan_running(self) -> bool:
        return bool(self.activity & ACTIVITY_FAN)

    @property
    def antifreeze(self) -> bool:
        return bool(self.activity & ACTIVITY_ANTIFREEZE)

    @property
    def tap_draw(self) -> bool:
        return bool(self.activity & ACTIVITY_TAP_DRAW)

    @property
    def water_boost(self) -> bool:
        return get_bit(self.flags, 2)

    @property
    def e_cruise(self) -> bool:
        return get_bit(self.flags, 3)

    @property
    def single_cruise(self) -> bool:
        return get_bit(self.flags, 0)

    @property
    def cruise_mode(self) -> str:
        if self.schedule == SCHEDULE_RESERVE:
            return "预约"
        if self.schedule == SCHEDULE_AI:
            return "自学习"
        if get_bit(self.flags, 1):
            return "点动"
        if get_bit(self.flags, 7):
            return "全天候"
        return "关闭"

    # ---------------------------------------------------------- availability
    @property
    def available(self) -> bool:
        return (
            self.client.last_rx > 0
            and time.monotonic() - self.client.last_rx < AVAILABILITY_TIMEOUT
        )

    async def async_tick(self) -> None:
        """由 __init__ 的定时器每10秒调用：静默补查询 + 刷新可用性.

        v1.5.2：收不到任何报文时同时发**单播+广播**查询——Docker bridge
        等收不到局域网广播的网络环境下，单播应答仍可维持集成在线。
        """
        now = time.monotonic()
        offline = self.client.last_rx == 0 or now - self.client.last_rx > QUERY_INTERVAL
        if offline and now - self._last_query > 10:
            self._last_query = now
            short = self._short()
            self.client.send_sync(short)
            self.client.send_sync_unicast(short)
        async_dispatcher_send(self.hass, signal_update(self.fid))