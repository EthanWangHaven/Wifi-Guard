#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
wifi_auto_reconnect.py —— Windows 下 WiFi 掉线自动重连守护脚本

功能
  1. 定时探测"是否真的能上网"(TCP 探测, 不依赖 ICMP/ping, 不怕禁 ping)
  2. WiFi 断开             -> 自动扫描并连接首选 SSID
  3. WiFi 显示已连接但无网 -> 判定为"假连接", 断开后重连
  4. 重连失败按指数退避重试, 可选"重启 WLAN AutoConfig 服务"兜底
  5. 单实例运行 + 滚动日志, 可前台跑、pythonw 后台跑或挂计划任务

依赖: 只用标准库 + Windows 自带的 netsh, 无需 pip 安装任何东西。

常用命令
  py src\wifi_auto_reconnect.py --status                 # 只看状态, 不改动任何东西
  py src\wifi_auto_reconnect.py --ssid MyWiFi -v         # 守护模式(前台)
  py src\wifi_auto_reconnect.py --ssid MyWiFi --once     # 只检查修复一次(适合计划任务)
  py src\wifi_auto_reconnect.py --ssid A --ssid B        # 多个首选, 按优先级依次尝试
  py src\wifi_auto_reconnect.py --elevate --ssid MyWiFi  # 自动弹 UAC 以管理员身份运行
  py src\wifi_auto_reconnect.py --ssid 家里WiFi --profile 家里WiFi=TPLINK_5G
                                                     # SSID 与 WLAN 配置文件名不同时

Windows 11 提示: netsh 查询/连接 WLAN 可能要求 ①管理员权限 ②系统"位置服务"开启。
  报 "requires elevation" -> 加 --elevate 或用管理员终端运行
  报 "Location services"  -> 设置 > 隐私和安全性 > 位置, 打开"位置服务"
                             (或运行: start ms-settings:privacy-location)
"""

from __future__ import annotations

import argparse
import ctypes
import json
import locale
import logging
import logging.handlers
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field

import project_paths as paths

LOG = logging.getLogger("wifi")

STATE_FILE_DEFAULT = ""
STOP_EXIT_CODE = 0


class _StopRequested(Exception):
    """内部信号: 收到停止文件或到达计划结束时间。"""


class Reporter:
    """把守护运行状态写成 JSON 心跳, 供图形界面实时读取。"""

    def __init__(self, path: str, deadline: float = 0.0, tag: str = "") -> None:
        self.path = path
        self.deadline = deadline
        self.tag = tag
        self.started = time.time()
        self.history: list[dict] = []
        self.state: dict = {}

    def event(self, kind: str, text: str) -> None:
        now = time.time()
        self.history.append({"ts": now, "kind": kind, "text": text})
        del self.history[:-40]
        self.state["last_action"] = text
        self.state["last_action_ts"] = now
        self.flush()

    def snapshot(self, **kw) -> None:
        self.state.update(kw)

    def flush(self, phase: str = "running") -> None:
        if not self.path:
            return
        data = dict(self.state)
        data.update({
            "ts": time.time(),
            "pid": os.getpid(),
            "phase": phase,
            "started": self.started,
            "deadline": self.deadline,
            "tag": self.tag,
            "history": self.history[-30:],
        })
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass


class _ReporterHandler(logging.Handler):
    """把 INFO/WARNING/ERROR 日志同步进心跳历史, 界面即可显示事件时间线。"""

    def __init__(self, reporter: Reporter) -> None:
        super().__init__(logging.INFO)
        self.reporter = reporter

    def emit(self, record: logging.LogRecord) -> None:  # pragma: no cover
        try:
            if getattr(record, "no_ui", False):
                return
            kind = "error" if record.levelno >= logging.ERROR else (
                "warn" if record.levelno >= logging.WARNING else "info")
            self.reporter.event(kind, record.getMessage())
        except Exception:
            pass

# 联网探测目标(任意一个 TCP 握手成功即认为有网)
DEFAULT_TARGETS: tuple[tuple[str, int], ...] = (
    ("223.5.5.5", 443),
    ("1.1.1.1", 443),
    ("114.114.114.114", 53),
    ("8.8.8.8", 53),
)

# netsh 输出是本地代码页(中文系统一般是 cp936), 解码顺序按兼容性排列
_ENCODINGS = tuple(
    dict.fromkeys([locale.getpreferredencoding(False) or "", "utf-8", "gbk", "mbcs"])
)

CREATE_NO_WINDOW = 0x08000000


# ---------------------------------------------------------------- 基础工具


def _decode(raw: bytes) -> str:
    for enc in _ENCODINGS:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace")


def _run(args, timeout: float = 15.0) -> tuple[int, str]:
    """执行命令, 返回 (returncode, 合并后的输出文本)。"""
    flags = CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        proc = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            creationflags=flags,
        )
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, ""
    return proc.returncode, _decode(proc.stdout or b"")


def netsh(*args, timeout: float = 15.0) -> tuple[int, str]:
    return _run(("netsh", "wlan", *args), timeout=timeout)


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except Exception:
        return False


def relaunch_elevated() -> bool:
    """以管理员身份重新启动本脚本(会弹出 UAC 确认框)。"""
    if os.name != "nt":
        return False
    if getattr(sys, "frozen", False):
        exe = sys.executable
        args = ["--daemon", *sys.argv[1:]]
        workdir = str(paths.APP_ROOT)
    else:
        exe = sys.executable
        args = [os.path.abspath(__file__), *sys.argv[1:]]
        workdir = os.path.dirname(os.path.abspath(__file__)) or None
    params = " ".join(f'"{a}"' if (" " in a or a == "") else a for a in args)
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, workdir, 1)
    except Exception as exc:  # pragma: no cover
        LOG.error("提权失败: %s", exc)
        return False
    if rc <= 32:
        LOG.error("提权被取消或失败(ShellExecuteW 返回 %s)", rc)
        return False
    return True


def acquire_single_instance(name: str = "Local\\WifiAutoReconnect") -> bool:
    """用命名互斥体保证只跑一个实例。"""
    if os.name != "nt":
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.CreateMutexW(None, False, name)
    if not handle:
        return True
    acquire_single_instance._handle = handle  # 防止句柄被回收
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


# ---------------------------------------------------------------- 状态解析


@dataclass
class WlanState:
    iface: str = ""
    state: str = ""
    ssid: str = ""
    signal: int | None = None
    profile: str = ""
    error: str = ""

    @property
    def connected(self) -> bool:
        s = self.state.strip().lower()
        if not s:
            return False
        if any(k in s for k in ("disconnect", "断开", "未连接", "not connected")):
            return False
        return any(k in s for k in ("connected", "已连接", "连接成功"))

    def describe(self) -> str:
        if not self.state:
            return "状态不可读(权限/位置服务?)" if self.error else "未发现无线网卡"
        parts = [f"网卡={self.iface or '?'}", f"状态={self.state}"]
        if self.ssid:
            parts.append(f"SSID={self.ssid}")
        if self.signal is not None:
            parts.append(f"信号={self.signal}%")
        return " ".join(parts)


_FIELDS: dict[str, tuple[str, ...]] = {
    "iface": ("name", "名称", "接口名称"),
    "state": ("state", "状态"),
    "ssid": ("ssid",),
    "signal": ("signal", "信号"),
    "profile": ("profile", "配置文件"),
}


def _field_of(raw_key: str) -> str | None:
    norm = re.sub(r"\s+", "", raw_key).lower()
    for name, labels in _FIELDS.items():
        if norm in labels:
            return name
    return None


def parse_interfaces(text: str) -> list[WlanState]:
    states: list[WlanState] = []
    cur = WlanState()
    has_data = False
    for line in text.splitlines():
        if not line.strip():
            continue
        m = re.match(r"^\s*([^:：]+?)\s*[:：]\s*(.*?)\s*$", line)
        if not m:
            continue
        fname = _field_of(m.group(1))
        if fname is None:
            continue
        val = m.group(2)
        if fname == "iface" and has_data:
            states.append(cur)
            cur, has_data = WlanState(), False
        if fname == "signal":
            num = re.search(r"(\d+)", val)
            cur.signal = int(num.group(1)) if num else None
        else:
            setattr(cur, fname, val)
        has_data = True
    if has_data:
        states.append(cur)
    return states


def parse_networks(text: str) -> list[dict]:
    out: list[dict] = []
    cur: dict | None = None
    for line in text.splitlines():
        m = re.match(r"^\s*SSID\s+(\d+)\s*[:：]\s*(.*)$", line, re.I)
        if m:
            cur = {"ssid": m.group(2).strip(), "signal": None}
            out.append(cur)
            continue
        m = re.match(r"^\s*(Signal|信号)\s*[:：]\s*(.*)$", line, re.I)
        if m and cur is not None:
            num = re.search(r"(\d+)", m.group(2))
            if num:
                val = int(num.group(1))
                cur["signal"] = val if cur["signal"] is None else max(cur["signal"], val)
    return [n for n in out if n["ssid"]]


def parse_profiles(text: str) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        m = re.match(r"^\s*([^:：]+?)\s*[:：]\s*(\S.*?)\s*$", line)
        if not m:
            continue
        key = m.group(1).lower()
        if "profile" in key or "配置文件" in key:
            out.append(m.group(2))
    return out


def error_hint(text: str) -> str:
    """把 netsh 的典型报错翻译成可操作的提示。"""
    t = (text or "").lower()
    if "location" in t or "位置" in t:
        return (
            "netsh 需要系统'位置服务'权限: 设置 > 隐私和安全性 > 位置 打开位置服务"
            "(或运行 start ms-settings:privacy-location), 然后重试。"
        )
    if any(k in t for k in ("requires elevation", "elevation", "error 5", "错误 5",
                              "需要提升", "提升", "拒绝访问", "access is denied", "管理员")):
        return "netsh 需要管理员权限: 请用管理员终端运行, 或加 --elevate 自动提权。"
    if "not running" in t or "服务" in t:
        return "WLAN AutoConfig(WlanSvc) 服务可能未运行: 运行 net start wlansvc 试试。"
    return ""


# ---------------------------------------------------------------- 实际动作


def read_state(interface: str = "") -> WlanState:
    _, text = netsh("show", "interfaces")
    states = parse_interfaces(text)
    if not states:
        return WlanState(error=text)
    if interface:
        for st in states:
            if st.iface.lower() == interface.lower():
                return st
    return states[0]


def available_networks() -> list[dict]:
    # mode=bssid 才会输出每个 SSID 的信号强度(默认输出没有该字段)
    _, text = netsh("show", "networks", "mode=bssid")
    return parse_networks(text)


def saved_profiles() -> list[str]:
    _, text = netsh("show", "profiles")
    return parse_profiles(text)


def has_internet(targets, timeout: float = 4.0) -> bool:
    for host, port in targets:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


@dataclass
class Config:
    ssids: list[str] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)   # 黑名单: 永不连接这些 SSID
    profile_map: dict[str, str] = field(default_factory=dict)
    interface: str = ""
    interval: float = 20.0
    retry_interval: float = 8.0
    fail_threshold: int = 3
    connect_wait: float = 15.0
    internet_wait: float = 20.0
    backoff_base: float = 10.0
    backoff_max: float = 300.0
    restart_service_after: int = 0
    max_attempts: int = 3
    targets: tuple[tuple[str, int], ...] = DEFAULT_TARGETS


def _iface_args(cfg: Config, state: WlanState) -> tuple[str, ...]:
    name = cfg.interface or state.iface
    return (f"interface={name}",) if name else ()


def pick_candidates(cfg: Config, state: WlanState) -> list[tuple[str, str]]:
    """返回 [(ssid, profile)] 候选列表, 已按优先级排序。"""
    profiles = {p.lower(): p for p in saved_profiles()}
    visible: dict[str, tuple[str, int]] = {}
    for net in available_networks():
        key = net["ssid"].lower()
        sig = net["signal"] or 0
        if key not in visible or sig > visible[key][1]:
            visible[key] = (net["ssid"], sig)

    cardinal = {s.lower() for s in cfg.ssids}

    def profile_of(ssid: str) -> str:
        return cfg.profile_map.get(ssid) or profiles.get(ssid.lower()) or ""

    ordered: list[str] = []
    if state.ssid and (not cfg.ssids or state.ssid.lower() in cardinal):
        ordered.append(state.ssid)
    if cfg.ssids:
        ordered += [s for s in cfg.ssids if s.lower() in visible]
        ordered += [s for s in cfg.ssids if s.lower() not in visible]
    else:
        ordered += [ssid for ssid, _ in sorted(visible.values(), key=lambda x: -x[1])]
        ordered += list(profiles.values())

    excluded = {s.lower() for s in cfg.excluded}

    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for ssid in ordered:
        key = ssid.lower()
        if key in seen or key in excluded:
            continue
        seen.add(key)
        prof = profile_of(ssid)
        if prof:
            out.append((ssid, prof))
    return out


def wait_connected(cfg: Config, state_ref: WlanState) -> WlanState | None:
    deadline = time.monotonic() + cfg.connect_wait
    while time.monotonic() < deadline:
        st = read_state(cfg.interface or state_ref.iface)
        if st.connected:
            return st
        time.sleep(1.5)
    return None


def wait_internet(cfg: Config, state_ref: WlanState) -> bool:
    deadline = time.monotonic() + cfg.internet_wait
    while time.monotonic() < deadline:
        st = read_state(cfg.interface or state_ref.iface)
        if st.connected and has_internet(cfg.targets):
            return True
        time.sleep(2.0)
    return False


def attempt_fix(cfg: Config, state: WlanState, hard: bool, dry_run: bool) -> bool:
    candidates = pick_candidates(cfg, state)
    if not candidates:
        LOG.error("没有可用候选: 未扫描到已保存配置的无线网络(是否要先手动连一次?)")
        hint = error_hint(state.error)
        if hint:
            LOG.error(hint)
        return False
    iface = _iface_args(cfg, state)
    for ssid, profile in candidates[: cfg.max_attempts]:
        if dry_run:
            LOG.info("[dry-run] 会%s连接 SSID=%s (profile=%s)",
                     "断开并重新" if hard else "", ssid, profile)
            continue
        if hard:
            LOG.info("先断开当前连接 ...")
            netsh("disconnect", *iface, timeout=10)
            time.sleep(1.0)
        LOG.info("连接 SSID=%s (profile=%s) ...", ssid, profile)
        rc, out = netsh("connect", f"name={profile}", f"ssid={ssid}", *iface)
        if rc != 0:
            LOG.warning("netsh 返回 %s: %s", rc, (out or "").strip()[:300])
            hint = error_hint(out)
            if hint:
                LOG.error(hint)
            continue
        st = wait_connected(cfg, state)
        if not st:
            LOG.warning("等待 %ss 仍未连上 %s", int(cfg.connect_wait), ssid)
            continue
        LOG.info("已连上 %s (信号 %s%%)", ssid, st.signal if st.signal is not None else "?")
        if wait_internet(cfg, st):
            LOG.info("联网恢复正常: SSID=%s", ssid)
            return True
        LOG.warning("已连上 %s 但仍无法访问外网", ssid)
    return False


def restart_wlan_service() -> bool:
    if not is_admin():
        LOG.error("重启 WLAN 服务需要管理员权限, 已跳过")
        return False
    LOG.warning("尝试重启 WLAN AutoConfig (WlanSvc) 服务 ...")
    _run(("net", "stop", "wlansvc", "/y"), timeout=40)
    time.sleep(2.0)
    _run(("net", "start", "wlansvc"), timeout=40)
    time.sleep(3.0)
    return True


def check_once(cfg: Config, dry_run: bool) -> bool:
    """检查 + 必要时修复一次。返回 True 表示最终能上网。"""
    state = read_state(cfg.interface)
    if has_internet(cfg.targets):
        LOG.debug("巡检: %s | 外网=通", state.describe())
        return True
    LOG.debug("巡检: %s | 外网=不通", state.describe())
    if not state.connected:
        LOG.warning("WiFi 未连接(%s), 尝试重连", state.state or "状态不可读")
        return attempt_fix(cfg, state, hard=False, dry_run=dry_run)
    LOG.warning("假连接: 已连 %s 但无外网, 尝试断开重连", state.ssid or "?")
    return attempt_fix(cfg, state, hard=True, dry_run=dry_run)


# ---------------------------------------------------------------- 主流程


def _publish(reporter: Reporter | None, cfg: Config, state: WlanState,
             online: bool | None, fails: int, next_check: float,
             phase: str = "running") -> None:
    if reporter is None:
        return
    reporter.snapshot(
        phase=phase,
        ssid=state.ssid,
        signal=state.signal,
        connected=state.connected,
        iface=state.iface,
        online=online,
        fails=fails,
        interval=cfg.interval,
        fail_threshold=cfg.fail_threshold,
        next_check_ts=next_check,
        ssids=list(cfg.ssids),
        excluded=list(cfg.excluded),
        error=state.error,
    )
    reporter.flush(phase)


def _sleep_guarded(seconds: float, reporter: Reporter | None, stop_file: str) -> None:
    """可被停止文件打断的睡眠; 期间每 5 秒刷新一次心跳(界面显示倒计时)。"""
    end = time.time() + max(0.0, seconds)
    while True:
        if stop_file and os.path.exists(stop_file):
            raise _StopRequested
        if reporter and reporter.deadline and time.time() >= reporter.deadline:
            raise _StopRequested
        left = end - time.time()
        if left <= 0:
            return
        time.sleep(min(5.0, left))
        if reporter:
            reporter.flush()


def run_forever(cfg: Config, dry_run: bool, reporter: Reporter | None = None,
                stop_file: str = "") -> None:
    LOG.info(
        "守护启动 | 首选=%s | 巡检间隔=%ss | 假连接阈值=%s 次 | dry-run=%s",
        cfg.ssids or ["(自动选信号最强的已保存网络)"],
        cfg.interval,
        cfg.fail_threshold,
        dry_run,
        extra={"no_ui": True},
    )
    fails = 0
    hinted = False
    try:
        while True:
            state = read_state(cfg.interface)
            if state.error and not hinted:
                hint = error_hint(state.error)
                if hint:
                    LOG.warning(hint)
                hinted = True
            online = has_internet(cfg.targets)
            LOG.debug("巡检: %s | 外网=%s", state.describe(), "通" if online else "不通")

            if online:
                if fails:
                    LOG.info("网络已恢复(此前连续失败 %s 次)", fails)
                fails = 0
                next_check = time.time() + cfg.interval
                _publish(reporter, cfg, state, True, fails, next_check)
                _sleep_guarded(cfg.interval, reporter, stop_file)
                continue

            fails += 1
            LOG.warning("第 %s 次探测无外网 | %s", fails, state.describe())
            if not state.connected or fails >= cfg.fail_threshold:
                hard = state.connected  # 连上了却上不了网 -> 断开重连
                next_check = time.time() + 1
                _publish(reporter, cfg, state, False, fails, next_check, "fixing")
                if attempt_fix(cfg, state, hard=hard, dry_run=dry_run):
                    fails = 0
                    st2 = read_state(cfg.interface)
                    next_check = time.time() + cfg.interval
                    _publish(reporter, cfg, st2, True, fails, next_check)
                    _sleep_guarded(cfg.interval, reporter, stop_file)
                    continue
                if cfg.restart_service_after and fails >= cfg.restart_service_after:
                    fails = 0
                    restart_wlan_service()
                    continue
                backoff = min(cfg.backoff_max, cfg.backoff_base * (2 ** (fails - 1)))
                LOG.info("%.0fs 后重试", backoff)
                next_check = time.time() + backoff
                _publish(reporter, cfg, state, False, fails, next_check)
                _sleep_guarded(backoff, reporter, stop_file)
            else:
                next_check = time.time() + cfg.retry_interval
                _publish(reporter, cfg, state, False, fails, next_check)
                _sleep_guarded(cfg.retry_interval, reporter, stop_file)
    except KeyboardInterrupt:
        LOG.info("收到 Ctrl+C, 退出")
    except _StopRequested:
        st = read_state(cfg.interface)
        if reporter and reporter.deadline and time.time() >= reporter.deadline:
            LOG.info("已到计划结束时间, 守护停止")
            _publish(reporter, cfg, st, None, fails, 0, "finished")
        else:
            LOG.info("收到界面停止指令, 守护停止")
            _publish(reporter, cfg, st, None, fails, 0, "stopped")


def print_status(cfg: Config) -> int:
    _, text = netsh("show", "interfaces")
    states = parse_interfaces(text)
    if not states:
        hint = error_hint(text)
        print("读不到网卡状态。")
        if hint:
            print(f"原因/处理: {hint}")
        else:
            print("netsh 无输出, 可能没有无线网卡。")
    for st in states:
        print(f"网卡名   : {st.iface}")
        print(f"连接状态 : {st.state}")
        print(f"SSID     : {st.ssid or '-'}")
        print(f"配置文件 : {st.profile or '-'}")
        print(f"信号     : {st.signal if st.signal is not None else '-'}%")
    print(f"外网可达 : {'是' if has_internet(cfg.targets) else '否'}")
    print(f"管理员   : {'是' if is_admin() else '否'}")

    profiles = saved_profiles()
    print(f"已保存配置({len(profiles)}): {', '.join(profiles) if profiles else '无'}")

    nets = sorted(available_networks(), key=lambda n: -(n["signal"] or 0))
    if nets:
        print("当前可见网络:")
        for n in nets[:15]:
            sig = n["signal"] if n["signal"] is not None else "?"
            print(f"  - {n['ssid']}  ({sig}%)")

    probe = states[0] if states else WlanState()
    cands = pick_candidates(cfg, probe)
    if cands:
        print("候选连接顺序:")
        for i, (ssid, prof) in enumerate(cands, 1):
            print(f"  {i}. {ssid}  ->  {prof}")
    else:
        print("没有可用候选: 需要已保存的 WLAN 配置(先手动连一次即可)。")
    return 0 if states else 2


def setup_logging(args) -> None:
    # 控制台代码页与中文日志不一致时不至于因编码异常而崩掉
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass
    LOG.setLevel(logging.DEBUG if args.verbose else logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.DEBUG if args.verbose else logging.INFO)
    console.setFormatter(fmt)
    LOG.addHandler(console)

    if not args.no_log_file:
        paths.ensure_runtime_dir()
        path = args.log or str(paths.LOG_PATH)
        try:
            fh = logging.handlers.RotatingFileHandler(
                path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            fh.setLevel(logging.DEBUG)
            fh.setFormatter(fmt)
            LOG.addHandler(fh)
        except OSError as exc:
            LOG.warning("无法写日志文件 %s: %s", path, exc)


def build_config(args) -> Config:
    profile_map: dict[str, str] = {}
    for item in args.profile:
        if "=" not in item:
            print(f"--profile 参数格式应为 SSID=配置文件, 收到: {item}", file=sys.stderr)
            raise SystemExit(2)
        ssid, prof = item.split("=", 1)
        profile_map[ssid.strip()] = prof.strip()

    targets: list[tuple[str, int]] = []
    for item in args.target:
        host, _, port = item.partition(":")
        targets.append((host.strip(), int(port or 443)))

    return Config(
        ssids=[s.strip() for s in args.ssid if s.strip()],
        excluded=[s.strip() for s in args.exclude if s.strip()],
        profile_map=profile_map,
        interface=args.interface.strip(),
        interval=args.interval,
        retry_interval=args.retry_interval,
        fail_threshold=max(1, args.fail_threshold),
        connect_wait=args.connect_wait,
        internet_wait=args.internet_wait,
        backoff_base=args.backoff_base,
        backoff_max=args.backoff_max,
        restart_service_after=max(0, args.restart_wlan_service),
        targets=tuple(targets) or DEFAULT_TARGETS,
    )


def main() -> int:
    paths.ensure_runtime_dir()
    parser = argparse.ArgumentParser(
        description="Windows WiFi 掉线自动重连守护脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--ssid", action="append", default=[], metavar="SSID",
                        help="首选 SSID, 可重复指定表示优先级")
    parser.add_argument("--exclude", action="append", default=[], metavar="SSID",
                        help="黑名单: 永不连接这些 SSID, 可重复指定")
    parser.add_argument("--profile", action="append", default=[], metavar="SSID=PROFILE",
                        help="SSID 与 WLAN 配置文件不同名时指定映射")
    parser.add_argument("--interface", default="", metavar="NAME",
                        help="无线网卡名(多网卡时使用), 默认取第一个")
    parser.add_argument("--interval", type=float, default=20.0, help="正常巡检间隔(秒), 默认 20")
    parser.add_argument("--retry-interval", type=float, default=8.0,
                        help="未达阈值时的复查间隔(秒), 默认 8")
    parser.add_argument("--fail-threshold", type=int, default=3,
                        help="连续探测失败多少次判定假连接并重连, 默认 3")
    parser.add_argument("--connect-wait", type=float, default=15.0, help="单次连接等待上限(秒)")
    parser.add_argument("--internet-wait", type=float, default=20.0,
                        help="连上后等外网恢复上限(秒)")
    parser.add_argument("--backoff-base", type=float, default=10.0, help="重试退避基数(秒)")
    parser.add_argument("--backoff-max", type=float, default=300.0, help="退避上限(秒)")
    parser.add_argument("--restart-wlan-service", type=int, default=0, metavar="N",
                        help="连续失败 N 次后重启 WlanSvc 服务(需管理员), 默认关闭")
    parser.add_argument("--target", action="append", default=[], metavar="HOST:PORT",
                        help="自定义联网探测目标, 可重复")
    parser.add_argument("--once", action="store_true", help="只检查修复一次后退出")
    parser.add_argument("--switch", action="store_true",
                        help="立即按规则(白/黑名单)断开并切换到最佳 WiFi 后退出")
    parser.add_argument("--status", action="store_true", help="打印当前状态后退出(只读)")
    parser.add_argument("--dry-run", action="store_true", help="只打印将要执行的动作, 不改网络")
    parser.add_argument("--elevate", action="store_true", help="不是管理员时自动弹 UAC 提权重启")
    parser.add_argument("--log", default="", metavar="FILE", help="日志文件路径")
    parser.add_argument("--no-log-file", action="store_true", help="不写日志文件")
    parser.add_argument("--state-file", default="", metavar="FILE",
                        help="把运行状态写成 JSON 心跳, 供图形界面读取")
    parser.add_argument("--deadline", type=float, default=0.0, metavar="EPOCH",
                        help="到达该 Unix 时间戳后自动退出(计划结束时间)")
    parser.add_argument("--stop-file", default="", metavar="FILE",
                        help="该文件出现时守护进程优雅退出")
    parser.add_argument("--tag", default="", metavar="TEXT", help="会话标记(仅用于界面显示)")
    parser.add_argument("-v", "--verbose", action="store_true", help="输出调试日志")
    args = parser.parse_args()

    if os.name != "nt":
        print("此脚本依赖 Windows 的 netsh, 仅支持 Windows。", file=sys.stderr)
        return 1

    setup_logging(args)

    if args.elevate and not is_admin():
        LOG.info("正在申请管理员权限 ...")
        relaunch_elevated()
        return 0

    cfg = build_config(args)

    reporter = None
    if args.state_file:
        reporter = Reporter(args.state_file, deadline=args.deadline, tag=args.tag)
        LOG.addHandler(_ReporterHandler(reporter))

    if args.status:
        return print_status(cfg)

    if not acquire_single_instance():
        LOG.error("已有一个实例在运行, 本次退出")
        return 3

    if args.switch:
        st = read_state(cfg.interface)
        LOG.info("按规则切换: 当前 %s, 候选=%s", st.ssid or "(未连接)",
                 [s for s, _ in pick_candidates(cfg, st)] or "(无)")
        ok = attempt_fix(cfg, st, hard=True, dry_run=args.dry_run)
        LOG.info("按规则切换%s", "成功" if ok else "失败(详见上方日志)")
        return 0 if ok else 1

    if args.once:
        ok = check_once(cfg, dry_run=args.dry_run)
        LOG.info("单次检查结束: %s", "网络正常" if ok else "未能恢复(详见上方日志)")
        if reporter:
            _publish(reporter, cfg, read_state(cfg.interface), ok, 0, 0,
                     "finished" if ok else "error")
        return 0 if ok else 1

    run_forever(cfg, dry_run=args.dry_run, reporter=reporter, stop_file=args.stop_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())