"""Vanward local UDP client (pure LAN, no cloud).

实测协议（2026-12，万和燃气热水器 + 浴控）：
  帧 = [类型1B][标志1B=0x01][令牌2B大端][JSON长度2B大端] + JSON(UTF-8)
  类型 0x00 状态同步/查询 -> 热水器回 0x02 + 回显令牌 + 长数组
  类型 0x01 写入控制     -> 热水器回 0xC8(200) + 回显令牌，约0.5~1秒后执行
  控制用 9 元素短数组: [0, 开关, 48, 温度, 0, 0, 模式, 巡航预约, 0]
  状态读长数组实测 47 元素（尾部补0，索引≤29与旧48元素记录对齐）:
    [1]开关 [3]设定温度 [6]模式 [20]巡航保温 [34]巡航预约
  保温温度（idx20）短数组够不到，用长数组同号1:1直写（方案B，v1.4.0实测生效）：
  复制最新一帧广播、仅改 idx20 后经 0x01 写入；热水器先回一帧旧值再执行。
  注意：普通模式下写 idx20=35 曾触发滴滴滴三声保护性关机，见 README。

收发共用一个绑定 0.0.0.0:7799 的 UDP socket（源端口即 7799，与浴控一致）。
"""

from __future__ import annotations

import asyncio
import json
import logging
import queue
import random
import socket
import struct
import time
from typing import Any, Callable

from .const import (
    CMD_SYNC,
    CMD_WRITE,
    FRAME_FLAG,
    RESP_SYNC,
    UDP_PORT,
    WRITE_REPEAT,
    WRITE_REPEAT_DELAY,
)

_LOGGER = logging.getLogger(__name__)


def encode_frame(cmd: int, fid: str, short_arr_str: str) -> bytes:
    """Build a control/sync frame replicating the浴控 CRLF JSON format."""
    payload = ('{\r\n"fId":"%s",\r\n"Status":%s\r\n}' % (fid, short_arr_str)).encode("utf-8")
    token = random.randint(0, 0xFFFF)
    header = struct.pack(">BBHH", cmd, FRAME_FLAG, token, len(payload))
    return header + payload


def decode_frame(raw: bytes) -> tuple[int, int, dict[str, Any]] | None:
    """Parse a frame into (cmd, token, json_dict). Return None if malformed."""
    if len(raw) < 6:
        return None
    cmd, _flag, token, length = struct.unpack(">BBHH", raw[:6])
    body = raw[6 : 6 + length]
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return cmd, token, data


def arr_to_str(values: list[int]) -> str:
    """Serialize an int array to compact JSON array string (任意长度)."""
    return "[" + ",".join(str(int(v)) for v in values) + "]"


def build_short_array(power: int, temp: float, mode: int, schedule: int, flags: int = 0x30) -> str:
    """Compact 9-element control array string, temp forced to one decimal.

    [0, 开关, 功能标志位, 温度, 0, 0, 模式, 巡航预约, 0]
    """
    return "[0,%d,%d,%.1f,0,0,%d,%d,0]" % (
        int(power), int(flags), float(temp), int(mode), int(schedule)
    )


class _UdpProtocol(asyncio.DatagramProtocol):
    def __init__(self, on_datagram: Callable[[bytes, tuple], None]) -> None:
        self._on_datagram = on_datagram

    def datagram_received(self, data: bytes, addr: tuple) -> None:
        self._on_datagram(data, addr)

    def error_received(self, exc: Exception) -> None:  # noqa: D401
        _LOGGER.debug("Vanward local UDP error: %s", exc)


class VanwardLocalClient:
    """Single-socket UDP listener + commander for one heater."""

    def __init__(
        self,
        heater_ip: str,
        fid: str,
        broadcast: str,
        on_state: Callable[[list[int], int], None],
    ) -> None:
        self._heater_ip = heater_ip
        self._fid = fid
        self._broadcast = broadcast
        self._on_state = on_state
        self._transport: asyncio.DatagramTransport | None = None
        self.last_rx: float = 0.0
        # v1.5.2：socket 回调线程只做纯解析+入队，绝不触碰任何 HA API；
        # 事件循环上的 _poll_loop 任务取出后回调，状态链路线程绝对干净。
        self._rx: "queue.Queue[tuple[list[int], int]]" = queue.Queue(maxsize=256)
        self._poll_task: asyncio.Task | None = None

    @property
    def fid(self) -> str:
        return self._fid

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind(("0.0.0.0", UDP_PORT))
        sock.setblocking(False)
        self._transport, _ = await loop.create_datagram_endpoint(
            lambda: _UdpProtocol(self._on_datagram), sock=sock
        )
        _LOGGER.info(
            "Vanward local listening on :%d, heater=%s broadcast=%s",
            UDP_PORT, self._heater_ip, self._broadcast,
        )
        self._poll_task = asyncio.create_task(self._poll_loop(), name="vanward_local_poll")
        # 主动查询一次，尽快拿到首帧状态
        self.send_sync()

    async def _poll_loop(self) -> None:
        """事件循环任务：把 socket 线程入队的帧搬到 HA 状态链路（v1.5.2）."""
        while True:
            try:
                status, cmd = self._rx.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.5)
                continue
            try:
                self._on_state(status, cmd)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Vanward local state callback failed")
            while not self._rx.empty():  # 积压一次性清空，减少延迟
                try:
                    status, cmd = self._rx.get_nowait()
                    self._on_state(status, cmd)
                except queue.Empty:
                    break
                except Exception:  # noqa: BLE001
                    _LOGGER.exception("Vanward local state callback failed")

    async def stop(self) -> None:
        if self._poll_task is not None:
            self._poll_task.cancel()
            self._poll_task = None
        if self._transport is not None:
            self._transport.close()
            self._transport = None

    def _on_datagram(self, data: bytes, addr: tuple) -> None:
        # 可能在任意线程执行：只做纯解析与入队，禁止触碰 HA 对象
        if addr[0] != self._heater_ip:
            return
        parsed = decode_frame(data)
        if parsed is None:
            return
        cmd, _token, body = parsed
        if body.get("fId") != self._fid:
            return
        status = body.get("Status")
        if not isinstance(status, list) or len(status) < 20:
            return  # 只认热水器的长数组；浴控短数组/心跳忽略
        self.last_rx = time.monotonic()
        # 0xC8 写入应答携带的是"执行前"的旧状态，只用于保活，
        # 状态一律以 0x02 周期广播/查询应答为准，避免实体状态回跳
        if cmd == RESP_SYNC:
            try:
                self._rx.put_nowait((status, cmd))
            except queue.Full:
                pass  # 消费不及则丢帧，下一广播即覆盖

    def _send(self, cmd: int, short_arr_str: str, dest: str | None = None) -> None:
        if self._transport is None:
            _LOGGER.warning("Vanward local transport not ready")
            return
        frame = encode_frame(cmd, self._fid, short_arr_str)
        for _ in range(WRITE_REPEAT if cmd == CMD_WRITE else 1):
            self._transport.sendto(frame, (dest or self._broadcast, UDP_PORT))

    def send_sync(self, short_arr_str: str | None = None) -> None:
        """Query current state (type 0x00, 实测不会被执行，仅触发热水器回状态)."""
        self._send(CMD_SYNC, short_arr_str or build_short_array(1, 47.0, 1, 2))

    def send_sync_unicast(self, short_arr_str: str | None = None) -> None:
        """单播查询兜底：Docker bridge 等收不到广播的网络下仍可取状态."""
        self._send(
            CMD_SYNC, short_arr_str or build_short_array(1, 47.0, 1, 2),
            dest=self._heater_ip,
        )

    async def send_control(self, short_arr_str: str) -> None:
        """Write control (type 0x01) with repeats, yielding between sends."""
        if self._transport is None:
            return
        frame = encode_frame(CMD_WRITE, self._fid, short_arr_str)
        for i in range(WRITE_REPEAT):
            self._transport.sendto(frame, (self._broadcast, UDP_PORT))
            if i < WRITE_REPEAT - 1:
                await asyncio.sleep(WRITE_REPEAT_DELAY)
        _LOGGER.debug("Vanward local sent control: %s", short_arr_str)

    async def send_long_control(self, values: list[int]) -> None:
        """长数组直写（方案B）：帧格式与短数组写入完全相同，仅Status更长.

        热水器按索引解析JSON数组，47/48元素均接受（v1.4.0抓包实测）。
        ⚠️ v1.5.1 警示：实测整帧透传 idx25/27 等实时波动传感位会触发热水器
        保护性关机，本方法保留仅供逆向研究，集成实体不再调用。
        未来若重试：数组应只保留控制位（idx1/2/3/6/20/34），
        其余全部置 0，绝不透传广播里的实时传感值。
        """
        await self.send_control(arr_to_str(values))


async def discover_fid(heater_ip: str, timeout: float = 16.0) -> str | None:
    """Discover the heater fId: passive listen + active queries.

    v1.5.2：除被动等广播外，还主动向热水器发单播+广播 0x00 查询——
    Docker bridge 等收不到广播的网络里，单播应答也能拿到 fId。
    """
    loop = asyncio.get_running_loop()
    found: asyncio.Future[str] = loop.create_future()

    def _cb(data: bytes, addr: tuple) -> None:
        if addr[0] != heater_ip or found.done():
            return
        parsed = decode_frame(data)
        fid = parsed[2].get("fId") if parsed else None
        if isinstance(fid, str) and fid:  # 空 fId（探测帧回显）不采纳
            found.set_result(fid)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        sock.bind(("0.0.0.0", UDP_PORT))
    except OSError:
        _LOGGER.warning("discover_fid: UDP %d port busy", UDP_PORT)
        sock.close()
        return None
    sock.setblocking(False)
    transport, _ = await loop.create_datagram_endpoint(lambda: _UdpProtocol(_cb), sock=sock)
    probe = encode_frame(CMD_SYNC, "", build_short_array(1, 47.0, 1, 2))
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            transport.sendto(probe, (heater_ip, UDP_PORT))
            transport.sendto(probe, (heater_ip.rsplit(".", 1)[0] + ".255", UDP_PORT))
            try:
                return await asyncio.wait_for(
                    asyncio.shield(found), max(0.5, deadline - time.monotonic())
                )
            except asyncio.TimeoutError:
                continue
        return None
    finally:
        transport.close()