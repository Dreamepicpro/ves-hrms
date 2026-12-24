"""Keep a free public link (Cloudflare quick tunnel) to the local HRMS app alive.

- waits until the app answers on http://127.0.0.1:5000
- starts cloudflared, picks up the https://....trycloudflare.com link
- writes the link to Desktop\\HRMS_LINK.txt and opens it in Notepad
- restarts the tunnel (new link, file updated) if it exits or stops answering
"""
import ctypes
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "tunnel.log")
LOCAL = "http://127.0.0.1:5000"
URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def desktop_dir():
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)  # CSIDL_DESKTOPDIRECTORY
    return buf.value or os.path.join(os.environ.get("USERPROFILE", HERE), "Desktop")


LINK_FILE = os.path.join(desktop_dir(), "HRMS_LINK.txt")


def find_cloudflared():
    for p in (r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
              r"C:\Program Files\cloudflared\cloudflared.exe"):
        if os.path.exists(p):
            return p
    return shutil.which("cloudflared")


def is_up(url, timeout=20):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except Exception:
        return False


def write_link(url):
    with open(LINK_FILE, "w", encoding="utf-8") as f:
        f.write(
            "VES HRMS - today's public demo link\n"
            "===================================\n\n"
            f"{url}/login\n\n"
            f"(created {datetime.now():%d-%m-%Y %I:%M %p})\n\n"
            "Send this link to the client. It changes every time the laptop restarts\n"
            "or the internet drops - this file is updated automatically when it does.\n\n"
            "HR login     : hr_manager / hr123\n"
            "Admin login  : admin / admin123\n"
            "Employee     : Employee tab -> ID e.g. 1010\n\n"
            "Keep the laptop ON, plugged in and connected to the internet.\n"
        )
    subprocess.Popen(["notepad.exe", LINK_FILE])
    log(f"public link: {url}  (written to {LINK_FILE})")


def run_tunnel(cf):
    proc = subprocess.Popen(
        [cf, "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", LOCAL],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    state = {"url": None, "not_found": 0}

    def watchdog():
        time.sleep(60)
        fails = 0
        while proc.poll() is None:
            if state["url"]:
                fails = 0 if is_up(state["url"] + "/login") else fails + 1
                if fails >= 3:
                    log("public link stopped answering - restarting tunnel")
                    proc.terminate()
                    return
            time.sleep(60)

    threading.Thread(target=watchdog, daemon=True).start()

    for line in proc.stdout:
        line = line.rstrip()
        if "ERR" in line:
            log(line)
        m = URL_RE.search(line)
        if m and not state["url"]:
            state["url"] = m.group(0)
            write_link(state["url"])
        if "Tunnel not found" in line:
            state["not_found"] += 1
            if state["not_found"] >= 3:
                log("tunnel expired - restarting")
                proc.terminate()
                break
    proc.wait()


def main():
    cf = find_cloudflared()
    if not cf:
        log("cloudflared is not installed: winget install --id Cloudflare.cloudflared -e")
        return
    log("waiting for the HRMS app on " + LOCAL)
    while not is_up(LOCAL, timeout=10):
        time.sleep(5)
    log("app is up - starting tunnel")
    while True:
        try:
            run_tunnel(cf)
        except Exception as e:  # keep going no matter what
            log(f"tunnel error: {e}")
        time.sleep(10)


if __name__ == "__main__":
    main()
