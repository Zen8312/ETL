# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import sys
sys.dont_write_bytecode = True

import importlib
import logging
import os
from pathlib import Path
import socket
import threading
import time
import webbrowser
from werkzeug.serving import make_server

import frontend.main as frontend_main
from frontend.main import app, trigger_backend_or_ui_reload


def get_lan_ip() -> str:
    """Detect the computer's Local Area Network (LAN) IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


class ServerThread(threading.Thread):
    """Background HTTP server thread supporting instant Vite-style restarts."""

    def __init__(self, host: str, port: int, flask_app=None):
        super().__init__(daemon=True)
        self.host = host
        self.port = port
        target_app = flask_app or frontend_main.app
        self.srv = make_server(host, port, target_app, threaded=True)
        self.ctx = target_app.app_context()
        self.ctx.push()

    def run(self):
        self.srv.serve_forever()

    def shutdown(self):
        self.srv.shutdown()


def get_py_files_latest_mtime() -> float:
    root = Path(__file__).resolve().parent
    py_files = [root / "app.py"] + list((root / "backend").rglob("*.py")) + list((root / "frontend").rglob("*.py"))
    latest = 0.0
    for fp in py_files:
        try:
            m = fp.stat().st_mtime
            if m > latest:
                latest = m
        except OSError:
            pass
    return latest


def print_vite_banner(port: int, lan_ip: str, show_shortcuts: bool = False):
    GREEN = "\033[92m"
    CYAN = "\033[96m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RESET = "\033[0m"

    print(f"\n  {GREEN}{BOLD}SKWELA v2.0{RESET}  {DIM}ready in {int(time.perf_counter() * 100)} ms (Dev: Zino){RESET}\n")
    print(f"  {GREEN}➜{RESET}  {BOLD}Local:{RESET}   {CYAN}http://127.0.0.1:{port}/{RESET}")
    print(f"  {GREEN}➜{RESET}  {BOLD}Network:{RESET} {CYAN}http://{lan_ip}:{port}/{RESET}  {DIM}(Shareable on LAN){RESET}")
    print(f"  {DIM}➜  press {RESET}{BOLD}h{RESET}{DIM} to show help, {RESET}{BOLD}o{RESET}{DIM} to open browser, {RESET}{BOLD}r{RESET}{DIM} to restart, {RESET}{BOLD}q{RESET}{DIM} to quit{RESET}\n")

    if show_shortcuts:
        print(f"  {BOLD}Shortcuts{RESET}")
        print(f"  {DIM}press{RESET} {BOLD}o{RESET} {DIM}to open in browser{RESET}")
        print(f"  {DIM}press{RESET} {BOLD}r{RESET} {DIM}to restart server & sync LAN sessions{RESET}")
        print(f"  {DIM}press{RESET} {BOLD}u{RESET} {DIM}to show server URLs{RESET}")
        print(f"  {DIM}press{RESET} {BOLD}c{RESET} {DIM}to clear console{RESET}")
        print(f"  {DIM}press{RESET} {BOLD}q{RESET} {DIM}to quit{RESET}\n")


def read_single_key() -> str:
    """Read a single keypress instantly on Windows (or fallback to line input)."""
    if os.name == "nt":
        try:
            import msvcrt
            if sys.stdin.isatty():
                ch = msvcrt.getwch()
                if ch == "\x03":  # Ctrl+C
                    raise KeyboardInterrupt
                return ch.lower()
        except Exception:
            pass
    line = sys.stdin.readline()
    if not line:
        time.sleep(0.5)
        return ""
    return line.strip().lower()[:1]


def main():
    # Enable ANSI colors on Windows console
    if os.name == "nt":
        os.system("")

    # Quiet standard Werkzeug per-request spam so Vite-style CLI stays clean
    log = logging.getLogger("werkzeug")
    log.setLevel(logging.ERROR)

    host = "0.0.0.0"
    port = int(os.environ.get("PORT", 5000))
    lan_ip = get_lan_ip()

    server_lock = threading.Lock()
    server = ServerThread(host, port, frontend_main.app)
    server.start()
    last_py_mtime = get_py_files_latest_mtime()

    def reload_backend_server(reason: str = ""):
        nonlocal server, last_py_mtime
        with server_lock:
            if reason:
                print(f"  \033[93m➜\033[0m  {reason}")
            try:
                import backend.core.user_model
                import backend.core.file_scanner
                import backend.etl.legacy_etl
                import backend.etl.subject_matcher_etl
                import backend.etl.processors.file_processor
                importlib.reload(backend.core.user_model)
                importlib.reload(backend.core.file_scanner)
                importlib.reload(backend.etl.processors.file_processor)
                importlib.reload(backend.etl.legacy_etl)
                importlib.reload(backend.etl.subject_matcher_etl)
                importlib.reload(frontend_main)
            except Exception as exc:
                print(f"  \033[91m➜\033[0m  Reload warning: {exc}")
            last_py_mtime = get_py_files_latest_mtime()
            server.shutdown()
            server = ServerThread(host, port, frontend_main.app)
            server.start()

    def watch_py_changes():
        nonlocal last_py_mtime
        while True:
            time.sleep(1.0)
            current_mtime = get_py_files_latest_mtime()
            if current_mtime > last_py_mtime:
                reload_backend_server("Detected Python backend update — auto-reloading server...")

    watcher = threading.Thread(target=watch_py_changes, daemon=True)
    watcher.start()

    print_vite_banner(port, lan_ip, show_shortcuts=True)

    try:
        while True:
            key = read_single_key()
            if not key:
                continue

            if key == "o":
                url = f"http://127.0.0.1:{port}"
                print(f"  \033[96m➜\033[0m  Opening {url} in browser...")
                webbrowser.open(url)

            elif key == "r":
                reload_backend_server("Restarting server & reloading Python modules...")
                frontend_main.trigger_backend_or_ui_reload()
                lan_ip = get_lan_ip()
                print_vite_banner(port, lan_ip, show_shortcuts=False)

            elif key == "u":
                lan_ip = get_lan_ip()
                print_vite_banner(port, lan_ip, show_shortcuts=False)

            elif key == "c":
                os.system("cls" if os.name == "nt" else "clear")
                print_vite_banner(port, lan_ip, show_shortcuts=False)

            elif key == "h":
                print_vite_banner(port, lan_ip, show_shortcuts=True)

            elif key == "q":
                print("  \033[91m➜\033[0m  Shutting down SKWELA server...")
                server.shutdown()
                break

    except KeyboardInterrupt:
        print("\n  \033[91m➜\033[0m  Shutting down SKWELA server...")
        server.shutdown()


if __name__ == "__main__":
    main()
