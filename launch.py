"""Start the Oman Industrial Feasibility Assistant and open it in the web browser.

Used by the portable Windows download (``Start Oman Feasibility Tool.bat``) and usable anywhere
Python and the requirements are installed:  ``python launch.py``

It picks a free local port (8501 first), serves the app on this computer only (127.0.0.1), and
opens the browser once the server answers. Close the console window to stop the tool.
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = "127.0.0.1"


def free_port(start: int = 8501, tries: int = 50) -> int:
    """First port from ``start`` that nothing on this computer is using."""
    for port in range(start, start + tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((HOST, port))
            except OSError:
                continue
            return port
    raise RuntimeError(f"No free port between {start} and {start + tries - 1}.")


def streamlit_args(port: int) -> list[str]:
    return ["streamlit", "run", str(HERE / "Home.py"),
            "--server.address", HOST, "--server.port", str(port),
            "--server.headless", "true",
            "--browser.gatherUsageStats", "false",
            "--global.developmentMode", "false"]


def _open_when_ready(url: str, port: int, timeout: float = 120.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection((HOST, port), timeout=1):
                break
        except OSError:
            time.sleep(0.5)
    else:
        print(f"The app did not start within {timeout:.0f} s. See the messages above.")
        return
    print(f"\n  The tool is running at {url}\n  Keep this window open while you use it; close it to stop.\n")
    if os.environ.get("OFA_NO_BROWSER") != "1":
        webbrowser.open(url)


def main() -> int:
    os.chdir(HERE)  # .streamlit/config.toml (theme) is read from the working folder
    port = free_port()
    url = f"http://{HOST}:{port}"
    print("Starting the Oman Industrial Feasibility Assistant (first start can take up to a minute)...")
    threading.Thread(target=_open_when_ready, args=(url, port), daemon=True).start()
    from streamlit.web import cli as stcli
    sys.argv = streamlit_args(port)
    return stcli.main()


if __name__ == "__main__":
    sys.exit(main())
