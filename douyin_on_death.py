#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CS 阵亡自动打开抖音

监听 Counter-Strike 2 / CS:GO 的 Game State Integration (GSI) 数据，
检测到玩家血量从大于 0 变为 0（阵亡）时，自动在默认浏览器打开抖音。

只使用 Python 标准库，无需安装任何第三方依赖。

用法：
    python douyin_on_death.py
    python douyin_on_death.py --url "https://www.bilibili.com/"
    python douyin_on_death.py --dry-run
"""

import argparse
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_PORT = 35577
DEFAULT_URL = "https://www.douyin.com/"

if getattr(sys, "frozen", False):
    # PyInstaller 打包成 exe 后，__file__ 指向临时解包目录；改用 exe 所在目录，
    # 这样 config.json / log.txt 才能和 exe 放在一起正常读取。
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
LOCK_PATH = os.path.join(BASE_DIR, "plugin.lock")
LOG_PATH = os.path.join(BASE_DIR, "log.txt")
OLD_LOG_PATH = os.path.join(BASE_DIR, "log.old.txt")
LOG_MAX_BYTES = 2 * 1024 * 1024

_last_hwnd = None
_last_hwnd_lock = threading.Lock()
_game_hwnd = None
_game_hwnd_lock = threading.Lock()


def as_int(value, default=None):
    """CS2 有时会把数字字段发成字符串，这里统一转成 int。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def load_config():
    """读取同目录下的 config.json（可选），只读取 url 配置。"""
    if not os.path.isfile(CONFIG_PATH):
        return {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_lock(port):
    """把当前实例的 PID 写入锁文件，供 manage.bat 区分“当前实例”和“残留进程”。"""
    try:
        with open(LOCK_PATH, "w", encoding="utf-8") as fh:
            json.dump({"pid": os.getpid(), "port": port, "started": time.time()}, fh)
    except OSError:
        pass


def clear_lock():
    try:
        if os.path.isfile(LOCK_PATH):
            os.remove(LOCK_PATH)
    except OSError:
        pass


def _rotate_log_if_needed():
    """日志超过 2MB 时转成 log.old.txt，避免无限增长。"""
    try:
        if os.path.isfile(LOG_PATH) and os.path.getsize(LOG_PATH) > LOG_MAX_BYTES:
            if os.path.isfile(OLD_LOG_PATH):
                os.remove(OLD_LOG_PATH)
            os.replace(LOG_PATH, OLD_LOG_PATH)
    except OSError:
        pass


def log(msg, file=None):
    """同时输出到控制台和 log.txt，并带时间戳。"""
    if file is None:
        file = sys.stdout
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, file=file, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


class DeathTracker:
    """记录存活状态，只在“存活 -> 阵亡”的边沿触发一次，避免重复打开。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._me = None
        self._seen_alive = False
        self._handled = False
        self._connected = False
        self._was_dead = False

    def note_connected(self):
        with self._lock:
            if not self._connected:
                self._connected = True
                return True
        return False

    def process(self, payload):
        provider = payload.get("provider") or {}
        player = payload.get("player") or {}

        with self._lock:
            # provider.steamid 永远是本地玩家自己的 SteamID。
            if isinstance(provider, dict) and provider.get("steamid"):
                self._me = str(provider["steamid"])

            if not isinstance(player, dict):
                return None

            # 阵亡后观战队友时，player 会切换成队友的数据（队友是 BOT 时 steamid 可能为空），
            # 这里严格按 SteamID 过滤，只有“自己”的数据才参与判定。
            if self._me is not None:
                current = str(player.get("steamid") or "")
                if current != self._me:
                    return None

            activity = str(player.get("activity") or "").lower()
            health = as_int((player.get("state") or {}).get("health"))

            # 只有正在对局中的本地玩家才参与判断；观战/菜单状态下忽略。
            if activity != "playing" or health is None:
                return None

            if health > 0:
                # 新回合复活，重置阵亡标记
                was_dead = self._was_dead
                self._seen_alive = True
                self._handled = False
                self._was_dead = False
                if was_dead and health == 100:
                    return "respawn"
                return None

            # health == 0 且正在对局 => 阵亡
            if self._seen_alive and not self._handled:
                self._handled = True
                self._was_dead = True
                return "death"
        return None


class SingleInstanceHTTPServer(ThreadingHTTPServer):
    # 禁止端口复用：如果已经有实例在监听同一个端口，第二个实例会直接报错退出，
    # 而不是像之前那样悄悄叠出多个进程互相抢数据。
    allow_reuse_address = False


class GSIHandler(BaseHTTPRequestHandler):
    tracker = None
    url = DEFAULT_URL
    dry_run = False
    debug = False
    focus_keyword = "抖音"
    cooldown = 0.0
    last_open = 0.0
    switch_back_on_respawn = True
    pause_media_on_respawn = True

    def do_GET(self):
        self._debug("GET %s" % self.path)
        self.send_response(200)
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b""
        self._debug("POST %s Content-Length=%d" % (self.path, length))

        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

        if not raw:
            self._debug("empty body")
            return
        if self.debug:
            self._debug("body: %s" % raw[:300].decode("utf-8", "replace"))
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._debug("body is not valid JSON")
            return

        if self.tracker.note_connected():
            log("[状态] 已收到游戏数据，开始监听阵亡。")

        result = self.tracker.process(payload)
        if result == "death":
            log("[抖音] 检测到阵亡：%s" % self.url)
            if not self.dry_run:
                self._trigger()
        elif result == "respawn":
            log("[状态] 检测到血量回到 100，切回 CS2。")
            if not self.dry_run and self.switch_back_on_respawn:
                if self.pause_media_on_respawn:
                    pause_media()
                restore_game()

    def _trigger(self):
        global _last_hwnd
        global _game_hwnd

        # 先判断当前前台是不是 CS2：如果是，最小化游戏，让浏览器能真正弹到前台。
        game_hwnd = current_foreground_hwnd()
        if game_hwnd and _window_process_name(game_hwnd) == "cs2.exe":
            minimize_hwnd(game_hwnd)
            with _game_hwnd_lock:
                _game_hwnd = game_hwnd
            log("[切换] 已最小化 CS2，准备弹出抖音。")

        # 1) 优先复用上次打开过的浏览器窗口（对“打开某个具体视频”同样适用）。
        with _last_hwnd_lock:
            remembered = _last_hwnd
        if remembered and focus_hwnd(remembered):
            log("[抖音] 已切回上次的浏览器页面（保留你正在看的视频/主页）。")
            return

        # 2) 按窗口标题找。
        hwnd = find_window_by_title(self.focus_keyword)
        if hwnd:
            focus_hwnd(hwnd)
            with _last_hwnd_lock:
                _last_hwnd = hwnd
            log("[抖音] 已找到已打开的抖音页面，直接切到前台。")
            return

        # 3) 新开浏览器（这一步才受冷却限制）。
        now = time.monotonic()
        if self.cooldown > 0 and now - self.last_open < self.cooldown:
            log(
                "[抖音] 未找到已打开的窗口，且冷却中（%.0f 秒），本次不新开浏览器。" % self.cooldown,
            )
            return

        self.last_open = now
        log("[抖音] 未找到已打开的抖音窗口，打开默认浏览器。")
        before_hwnd = current_foreground_hwnd()
        open_url(self.url)
        remember_foreground_window(before_hwnd=before_hwnd)

    def _debug(self, msg):
        if self.debug:
            print("[debug] %s" % msg, flush=True)

    def log_message(self, fmt, *args):
        # 不打印每次请求的日志，保持窗口干净
        pass


def open_url(url):
    """优先用系统默认浏览器打开，失败时退回 cmd start。"""
    try:
        if webbrowser.open(url, new=2):
            return
    except Exception:
        pass
    try:
        subprocess.Popen(["cmd", "/c", "start", "", url])
    except Exception:
        pass


def find_window_by_title(keyword):
    """返回标题里包含 keyword 的可见窗口句柄；找不到返回 None。"""
    if sys.platform != "win32" or not keyword:
        return None
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _enum(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if keyword.lower() in buf.value.lower():
                found.append(hwnd)
                return False
            return True

        user32.EnumWindows(_enum, 0)
        return found[0] if found else None
    except Exception:
        return None


def focus_hwnd(hwnd):
    """尽量可靠地把给定窗口恢复到前台；成功返回 True。"""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        HWND = wintypes.HWND
        BOOL = wintypes.BOOL
        DWORD = wintypes.DWORD

        user32.IsWindow.argtypes = [HWND]
        user32.IsWindow.restype = BOOL
        user32.IsIconic.argtypes = [HWND]
        user32.IsIconic.restype = BOOL
        user32.ShowWindow.argtypes = [HWND, ctypes.c_int]
        user32.GetForegroundWindow.restype = HWND
        user32.SetForegroundWindow.argtypes = [HWND]
        user32.SetForegroundWindow.restype = BOOL
        user32.BringWindowToTop.argtypes = [HWND]
        user32.SetActiveWindow.argtypes = [HWND]
        user32.GetWindowThreadProcessId.argtypes = [HWND, ctypes.POINTER(DWORD)]
        user32.GetWindowThreadProcessId.restype = DWORD
        user32.AttachThreadInput.argtypes = [DWORD, DWORD, BOOL]
        user32.AttachThreadInput.restype = BOOL
        kernel32.GetCurrentThreadId.restype = DWORD

        if not user32.IsWindow(hwnd):
            return False

        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        # AttachThreadInput：把我们的输入队列和前台线程绑一下，绕开前台锁定。
        foreground = user32.GetForegroundWindow()
        current_thread = kernel32.GetCurrentThreadId()
        foreground_thread = 0
        if foreground:
            pid = DWORD()
            foreground_thread = user32.GetWindowThreadProcessId(foreground, ctypes.byref(pid))

        attached = False
        if foreground_thread and foreground_thread != current_thread:
            attached = bool(user32.AttachThreadInput(current_thread, foreground_thread, True))

        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.SetActiveWindow(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(current_thread, foreground_thread, False)

        # 兜底：按住 Alt 的同时再设置一次前台。
        if user32.GetForegroundWindow() != hwnd:
            user32.keybd_event(0x12, 0, 0, 0)
            user32.SetForegroundWindow(hwnd)
            user32.keybd_event(0x12, 0, 2, 0)

        return user32.GetForegroundWindow() == hwnd
    except Exception:
        return False


def find_window_by_process(process_name):
    """返回属于指定进程名的可见窗口句柄；找不到返回 None。"""
    if sys.platform != "win32" or not process_name:
        return None
    target = process_name.lower()
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _enum(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            if _window_process_name(hwnd) == target:
                found.append(hwnd)
                return False
            return True

        user32.EnumWindows(_enum, 0)
        return found[0] if found else None
    except Exception:
        return None


def restore_game():
    """把 CS2 窗口恢复到前台（优先用之前最小化的那个句柄）。"""
    global _game_hwnd

    with _game_hwnd_lock:
        hwnd = _game_hwnd
    if hwnd and focus_hwnd(hwnd):
        return

    hwnd = find_window_by_process("cs2.exe")
    if hwnd:
        focus_hwnd(hwnd)


def pause_media():
    """发送系统媒体“播放/暂停”键，尝试暂停当前正在播放的视频。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        user32 = ctypes.windll.user32
        VK_MEDIA_PLAY_PAUSE = 0xB3
        KEYEVENTF_KEYUP = 0x0002
        user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, 0, 0)
        user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, KEYEVENTF_KEYUP, 0)
    except Exception:
        pass


def current_foreground_hwnd():
    """返回当前前台窗口句柄；失败返回 None。"""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        return ctypes.windll.user32.GetForegroundWindow()
    except Exception:
        return None


def _window_process_name(hwnd):
    """返回窗口所属进程的可执行文件名（小写）；失败返回空串。"""
    if sys.platform != "win32" or not hwnd:
        return ""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        pass
    return ""


def minimize_hwnd(hwnd):
    """最小化给定窗口。"""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        import ctypes

        ctypes.windll.user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
    except Exception:
        pass


def remember_foreground_window(before_hwnd=None, delay=2.0):
    """打开浏览器后，记住新的前台窗口（前提是前台确实变了），下一次优先复用它。"""
    global _last_hwnd

    def _capture():
        try:
            time.sleep(delay)
            after = current_foreground_hwnd()
            if after and after != before_hwnd:
                with _last_hwnd_lock:
                    _last_hwnd = after
        except Exception:
            pass

    threading.Thread(target=_capture, daemon=True).start()


def main(argv=None):
    config = load_config()
    parser = argparse.ArgumentParser(description="CS 阵亡自动打开抖音")
    parser.add_argument(
        "--port",
        type=int,
        default=as_int(config.get("port"), DEFAULT_PORT),
    )
    parser.add_argument("--url", default=config.get("url", DEFAULT_URL))
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="测试模式：只打印，不真的打开浏览器",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="打印收到的每个请求，用于排查游戏是否连上",
    )
    parser.add_argument(
        "--cooldown",
        type=float,
        default=float(config.get("cooldown_seconds", 0)),
        help="限制“重新打开浏览器”的最小间隔（秒）；0 表示不限制。切回已有窗口不受影响",
    )
    args = parser.parse_args(argv)

    GSIHandler.tracker = DeathTracker()
    GSIHandler.url = args.url
    GSIHandler.dry_run = args.dry_run
    GSIHandler.debug = args.debug
    GSIHandler.focus_keyword = str(config.get("focus_keyword", "抖音"))
    GSIHandler.cooldown = max(0.0, args.cooldown)
    GSIHandler.switch_back_on_respawn = bool(config.get("switch_back_on_respawn", True))
    GSIHandler.pause_media_on_respawn = bool(config.get("pause_media_on_respawn", True))
    _rotate_log_if_needed()
    if args.debug:
        log("[debug] 调试模式已开启，将打印每个收到的请求。")

    try:
        server = SingleInstanceHTTPServer(("127.0.0.1", args.port), GSIHandler)
    except OSError as exc:
        log(
            "[错误] 无法监听端口 %d：%s" % (args.port, exc),
            file=sys.stderr,
        )
        log("可能已经有一个插件实例在运行。", file=sys.stderr)
        log(
            "请检查是否重复双击了 start.bat；如需查看并清理旧进程，双击 manage.bat。",
            file=sys.stderr,
        )
        sys.exit(1)

    log("抖音监听已启动：http://127.0.0.1:%d/" % args.port)
    log("阵亡时打开：%s" % args.url)
    log("重新打开浏览器冷却：%.1f 秒（0 表示不限制）" % args.cooldown)
    if args.dry_run:
        log("[测试模式] 不会真的打开浏览器。")
    log("保持本窗口开启，按 Ctrl+C 退出。等待游戏推送状态……")

    write_lock(args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("已退出。")
    finally:
        clear_lock()
        server.server_close()


if __name__ == "__main__":
    main()
