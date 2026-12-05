"""小克工作室：Claude 桌面版背景 mod（xiaoke-plus）的外接應用。

  pythonw studio_app.pyw [--image <原圖檔名>]    開工作室（從開始功能表捷徑、/xiaoke studio 或背景視窗的按鈕）
  pythonw studio_app.pyw --serve                 只跑伺服器（啟動器在背景叫的，不用自己打）

做法（Windows 上常見的「本機網頁做成 app」）：
  1. 伺服器（studio_web.py）在一個脫離的 pythonw 行程裡跑，只聽 127.0.0.1:8765；視窗都關掉 2 分鐘後自己結束。
  2. 視窗用 Edge 的 app 模式開（--app，沒有網址列和分頁，工作列上有自己的圖示），用獨立的設定檔資料夾，
     不碰你平常的 Edge。找不到 Edge 就用 Chrome，再不行就用預設瀏覽器。
  3. 已經開著就把那個視窗叫到前面，不重開。
啟動器最後印一行結果（給 mod 顯示），然後結束。
"""
import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.request
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8765
URL = f"http://127.0.0.1:{PORT}/"
TITLE = "小克工作室"
PROFILE = os.path.join(os.environ.get("LOCALAPPDATA", HERE), "xiaoke-studio", "browser")
BROWSERS = [
    os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), r"Microsoft\Edge\Application\msedge.exe"),
    os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), r"Microsoft\Edge\Application\msedge.exe"),
    os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), r"Google\Chrome\Application\chrome.exe"),
    os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Google\Chrome\Application\chrome.exe"),
]
DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
BREAKAWAY = 0x01000000  # CREATE_BREAKAWAY_FROM_JOB: survive the Claude process that started us


def say(text):
    """One line for whoever started us (the mod reads stdout); pythonw has no console, so ignore failures."""
    try:  # UTF-8 bytes: the console code page (cp950) would garble it for the mod
        sys.stdout.buffer.write((text + "\n").encode("utf-8"))
        sys.stdout.flush()
    except Exception:
        pass


def alive():
    try:
        # not /api/ping: that one counts as an open window
        with urllib.request.urlopen(URL + "api/state", timeout=0.8) as r:
            return r.status == 200
    except Exception:
        return False


def spawn(argv):
    for flags in (DETACHED | BREAKAWAY, DETACHED):
        try:
            return subprocess.Popen(argv, creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=HERE)
        except OSError:
            continue  # breakaway not allowed by the job: try without
    raise RuntimeError("無法啟動 " + argv[0])


def pythonw():
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.isfile(cand) else exe


def start_server():
    spawn([pythonw(), os.path.abspath(__file__), "--serve"])
    for _ in range(60):  # up to 15 s
        time.sleep(0.25)
        if alive():
            return True
    return False


def find_window():
    """The studio's app window, by its title (the page sets document.title)."""
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value.startswith(TITLE):
                    found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def raise_window(hwnd):
    user32 = ctypes.windll.user32
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    # Windows only lets the foreground app take focus; pressing Alt first is the usual way to be allowed
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)


def open_window(url):
    for exe in BROWSERS:
        if os.path.isfile(exe):
            os.makedirs(PROFILE, exist_ok=True)
            spawn([exe, f"--app={url}", f"--user-data-dir={PROFILE}", "--window-size=1440,920",
                   "--no-first-run", "--no-default-browser-check", "--disable-features=TranslateUI"])
            return os.path.basename(exe)
    import webbrowser

    webbrowser.open(url)
    return "預設瀏覽器"


def main():
    args = sys.argv[1:]
    if "--serve" in args:
        sys.path.insert(0, HERE)
        import studio_web

        studio_web.serve(open_browser=False, idle_exit=True)
        return
    image = args[args.index("--image") + 1] if "--image" in args and args.index("--image") + 1 < len(args) else ""
    try:
        if not alive() and not start_server():
            say("工作室沒開成：伺服器 15 秒內沒有回應（看 tools\\studio_web.py 能不能單獨跑）")
            sys.exit(1)
        url = URL + (f"#image={quote(image)}" if image else "")
        hwnd = find_window()
        if hwnd and not image:
            raise_window(hwnd)
            say("小克工作室已經開著，叫到前面了。")
            return
        how = open_window(url)
        say(f"已開啟小克工作室（{how} app 視窗）。" + (f"載入 {image}。" if image else ""))
    except Exception as e:  # report, never hang the caller
        say(f"工作室沒開成：{e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
