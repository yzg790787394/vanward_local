"""Constants for the Vanward local UDP integration."""

DOMAIN = "vanward_local"

# 本地 UDP 协议（2026-12 实测破解，见 README）
UDP_PORT = 7799
CMD_SYNC = 0x00        # 状态同步/查询 -> 热水器回 0x02 + 回显令牌 + 全量状态
CMD_WRITE = 0x01       # 写入控制   -> 热水器回 0xC8(200) + 回显令牌，约0.5~1秒后执行
RESP_SYNC = 0x02
RESP_WRITE = 0xC8
FRAME_FLAG = 0x01      # 帧头第2字节，实测恒为 0x01

# 卫浴模式（idx6）：五种全部抓包实锤；App切换模式时联动写入预设温度
# 预设（设定/巡航保温）：普通47/43 浴缸47/43 洗漱42/38 儿童浴42/38 冷热浴42/38
BATH_MODES = {
    1: "普通",
    3: "浴缸",
    17: "洗漱",
    24: "儿童浴",
    27: "冷热浴",
}

# 功能标志位（长/短数组 idx2，MSB在前，与App开关状态实测吻合：48=水增压+E享）
FLAG_SINGLE_CRUISE = 0x80  # bit0 单巡航（✅ 抓包48→176→48）
FLAG_JOG = 0x40            # bit1 点动（✅ 单独抓包48→112→48，与idx34无关）
FLAG_WATER_BOOST = 0x20    # bit2 水增压
FLAG_E_CRUISE = 0x10       # bit3 E享巡航
FLAG_ALL_DAY = 0x01        # bit7 全天候（✅ 单独抓包48→49→48，与idx34无关）

# 巡航模式（idx34 预约位 + idx2 标志位组合，与云端协议一致）
SCHEDULE_OFF = 0
SCHEDULE_RESERVE = 1
SCHEDULE_AI = 2
CRUISE_MODE_OPTIONS = ["关闭", "全天候", "点动", "预约", "自学习"]

# 合法温度档位：35~48 每1℃，48以上跳档（47->48->50 已实测；下限沿用云端30℃）
ALLOWED_TEMPS = sorted(set(range(30, 49)) | {50, 55, 60, 65})
TEMP_MIN = 30
TEMP_MAX = 65

# 巡航保温温度（idx20）合法范围：App实测 34~43。
# v1.5.1：对应 number 实体已按用户要求移除——长数组直写实测（即使用
# "最新帧+单点修改"）仍触发热水器保护性关机，疑因整帧透传 idx25/27
# 等实时波动传感位被固件按控制值执行。仅保留范围常量供协议文档参考。
CRUISE_TEMP_MIN = 34
CRUISE_TEMP_MAX = 43

# 长数组（热水器广播）下标定义。
# v1.4.0 字节级校验：热水器广播实为 47 元素（UDP166-6字节头-54字节JSON固定开销
# =106字符，与47元素精确吻合，尾部补0）；48元素写入帧同样被接受（JSON按索引解析）。
# 旧文档记"48元素"系人工计数误差，索引 ≤29 与旧抓包完全对齐。
LONG_IDX_POWER = 1
LONG_IDX_FLAGS = 2         # 功能标志位（原"恒48"之谜，实为 水增压0x20+E享0x10）
LONG_IDX_SET_TEMP = 3
LONG_IDX_ACTIVITY = 4      # 运行状态位 1加热/2通水/4风扇/8防冻/16龙头用水（实测）
LONG_IDX_MODE = 6
LONG_IDX_OUTLET_TEMP = 10  # 出水温度℃（巡航/通水实测 23→48）
LONG_IDX_GAS_STAGES = 11   # 疑似燃烧阶段/火排级联（燃烧中0~3，龙头用水2~3，
                           # 全天候点火0~2；熄火归0）——待更多燃烧工况定位
LONG_IDX_GAS_VALVE_PCT = 12  # 疑似燃气比例阀开度档位（龙头用水3~6、全天候0~5，
                            # 与负载正相关；熄火归0）——App实时耗气1.2~1.5m³/h
                            # 经物理核算(流量×温升)无单一下标线性对应，疑为App派生值
LONG_IDX_FLOW_RATE = 13    # 实时水流量 ×0.1 L/min（✅ App对照实锤：
                           # idx13=64/65/73 ↔ App 6.4/6.5/7.3 L/min）
LONG_IDX_INLET_TEMP = 14   # 进水温度℃（App对照确认；通水时降至冷水温度）
LONG_IDX_FAN_RPM = 15      # 风机转速RPM（点火1487~2256/后清扫1830实测）
LONG_IDX_TOTAL_WATER = 16  # 总耗水量 ×0.1 m³（断电清零）
LONG_IDX_TOTAL_GAS = 17    # 总耗气量 ×0.1 m³（断电清零）
LONG_IDX_FAN_PWM = 19      # 疑似风机PWM/火焰电流（燃烧中0~15随负载波动；熄火归0）
LONG_IDX_CRUISE_TEMP = 20  # 巡航保温温度℃（App写入35对照；模式切换联动改写；
                           # v1.4.0 方案B实锤可写：0x01写入帧idx20 43→35，下一轮广播即生效）
LONG_IDX_BURNER_FLAG = 23  # 燃烧/恒温调节标志（燃烧中≈恒为1，点火前与熄火后=0；
                           # 龙头用水升温段曾短暂=0，中置信度，诊断用）
LONG_IDX_RETURN_TEMP = 25  # 疑似回水/换热器温度℃（用水期间21→31缓升且关水后保持，
                           # 巡航缓升、通水骤降；关机帧仍保留）
LONG_IDX_MODEL_CFG1 = 26   # 状态参数字段：早期开机会话=18，本轮抓包全程=0，
                           # 关机广播=0（idx28/29=16/12 关机仍保留）；不稳定，集成不要依赖
LONG_IDX_GAS_VALVE_RAW = 27  # 疑似燃气比例阀开度原始值：熄火=0，预扫风阶段=680，
                             # 燃烧调节段431~500，熄火后短暂残留一帧再归0
LONG_IDX_SCHEDULE = 34     # 巡航预约位 0关/1预约/2自学习（✅ 单独开关预约抓包
                           # 0→1→0，idx2 保持不变；与点动/全天候互相独立）

# 运行状态位掩码（idx4，LSB）
ACTIVITY_HEATING = 1
ACTIVITY_WATER_FLOW = 2
ACTIVITY_FAN = 4
ACTIVITY_ANTIFREEZE = 8
ACTIVITY_TAP_DRAW = 16     # bit4 龙头热水使用（仅开龙头时置位，巡航加热不置位）

CONF_HEATER_IP = "heater_ip"
CONF_FID = "f_id"
CONF_BROADCAST = "broadcast_addr"

SIGNAL_UPDATE = f"{DOMAIN}_update_{{}}"

QUERY_INTERVAL = 30      # 超过该秒数未收到热水器报文则主动查询
AVAILABILITY_TIMEOUT = 60  # 超过该秒数无报文判定离线
WRITE_REPEAT = 3         # 写入帧重发次数（浴控实测行为）
WRITE_REPEAT_DELAY = 0.5


def signal_update(fid: str) -> str:
    """Return the dispatcher signal for state updates."""
    return SIGNAL_UPDATE.format(fid)


def get_bit(value: int, index: int) -> bool:
    """MSB-first bit test (index 0 = 0x80), 与云端协议一致."""
    return bool((value >> (7 - index)) & 1)


def set_bit(value: int, index: int, on: bool) -> int:
    """MSB-first bit set/clear."""
    mask = 1 << (7 - index)
    return (value | mask) if on else (value & ~mask)