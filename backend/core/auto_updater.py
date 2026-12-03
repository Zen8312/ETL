# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable


class GitHubAutoUpdater:
    """
    Lightweight native Python background worker that polls the linked GitHub
    repository for new commits and pulls updates on user confirmation without
    requiring Redis or Celery on Windows.
    """

    def __init__(self, repo_dir: Optional[Path] = None, check_interval_sec: int = 180):
        self.repo_dir = (repo_dir or Path(__file__).resolve().parents[2]).resolve()
        self.check_interval_sec = check_interval_sec
        self._lock = threading.Lock()
        self._watcher_started = False
        self._on_reload_callback: Optional[Callable[[], None]] = None

        self._cached_status: Dict[str, Any] = {
            "has_git": False,
            "has_remote": False,
            "remote_url": "",
            "branch": "main",
            "local_commit": "",
            "remote_commit": "",
            "update_available": False,
            "commits_behind": 0,
            "changelog": [],
            "last_checked": "Never",
            "error": "",
        }

    def set_reload_callback(self, callback: Callable[[], None]) -> None:
        self._on_reload_callback = callback

    def _run_git(self, args: List[str], timeout: int = 25) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git"] + args,
            cwd=str(self.repo_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
             encoding="utf-8",
            errors="replace",
        )

    def check_for_updates(self, fetch_remote: bool = True) -> Dict[str, Any]:
        """Check local Git repository against remote origin for new commits."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        status: Dict[str, Any] = {
            "has_git": False,
            "has_remote": False,
            "remote_url": "",
            "branch": "main",
            "local_commit": "",
            "remote_commit": "",
            "update_available": False,
            "commits_behind": 0,
            "changelog": [],
            "last_checked": now_str,
            "error": "",
        }

        try:
            inside = self._run_git(["rev-parse", "--is-inside-work-tree"], timeout=8)
            if inside.returncode != 0 or inside.stdout.strip().lower() != "true":
                status["error"] = "Local directory is not initialized as a Git repository yet (run 'git init')."
                with self._lock:
                    self._cached_status = status
                return status

            status["has_git"] = True

            branch_res = self._run_git(["rev-parse", "--abbrev-ref", "HEAD"], timeout=8)
            if branch_res.returncode == 0 and branch_res.stdout.strip():
                status["branch"] = branch_res.stdout.strip()

            local_res = self._run_git(["rev-parse", "--short", "HEAD"], timeout=8)
            if local_res.returncode == 0:
                status["local_commit"] = local_res.stdout.strip()

            remote_res = self._run_git(["remote", "get-url", "origin"], timeout=8)
            if remote_res.returncode != 0 or not remote_res.stdout.strip():
                status["error"] = "No GitHub remote ('origin') configured yet."
                with self._lock:
                    self._cached_status = status
                return status

            status["has_remote"] = True
            status["remote_url"] = remote_res.stdout.strip()

            if fetch_remote:
                refspec = f"+refs/heads/{status['branch']}:refs/remotes/origin/{status['branch']}"
                fetch_res = self._run_git(["fetch", "origin", refspec], timeout=25)
                if fetch_res.returncode != 0:
                    # Fallback to general fetch
                    fetch_res = self._run_git(["fetch", "origin"], timeout=25)
                    if fetch_res.returncode != 0:
                        fetch_err = (fetch_res.stderr or fetch_res.stdout or "Could not reach GitHub.").strip()
                        status["error"] = f"GitHub fetch failed: {fetch_err.splitlines()[-1]}"

            remote_ref = f"origin/{status['branch']}"
            rem_hash_res = self._run_git(["rev-parse", "--short", remote_ref], timeout=8)
            if rem_hash_res.returncode != 0:
                # Fallback to origin/main or origin/master
                for alt_branch in ("main", "master"):
                    alt_res = self._run_git(["rev-parse", "--short", f"origin/{alt_branch}"], timeout=8)
                    if alt_res.returncode == 0 and alt_res.stdout.strip():
                        remote_ref = f"origin/{alt_branch}"
                        status["branch"] = alt_branch
                        rem_hash_res = alt_res
                        break

            if rem_hash_res.returncode == 0 and rem_hash_res.stdout.strip():
                status["remote_commit"] = rem_hash_res.stdout.strip()

            if status["local_commit"] and status["remote_commit"]:
                behind_res = self._run_git(["rev-list", f"HEAD..{remote_ref}", "--count"], timeout=8)
                behind_count = int(behind_res.stdout.strip()) if (behind_res.returncode == 0 and behind_res.stdout.strip().isdigit()) else 0
                status["commits_behind"] = behind_count
                status["update_available"] = behind_count > 0

                if behind_count > 0:
                    log_res = self._run_git(
                        ["log", f"HEAD..{remote_ref}", "-n", "8", "--pretty=format:%h — %s (%cr by %an)"],
                        timeout=8,
                    )
                    if log_res.returncode == 0 and log_res.stdout.strip():
                        status["changelog"] = [line.strip() for line in log_res.stdout.splitlines() if line.strip()]
        except FileNotFoundError:
            status["error"] = "Git is not installed or not in system PATH."
        except Exception as exc:
            status["error"] = str(exc)

        with self._lock:
            self._cached_status = status
        return status

    def get_cached_status(self) -> Dict[str, Any]:
        with self._lock:
            has_checked = self._cached_status.get("last_checked") != "Never"
            snapshot = dict(self._cached_status)
        if not has_checked:
            return self.check_for_updates(fetch_remote=False)
        return snapshot

    def configure_remote(self, remote_url: str) -> Dict[str, Any]:
        """Initialize git repo (if needed) and set origin remote URL."""
        clean_url = (remote_url or "").strip()
        if not clean_url:
            raise ValueError("Please provide a valid GitHub repository URL.")

        inside = self._run_git(["rev-parse", "--is-inside-work-tree"], timeout=8)
        if inside.returncode != 0 or inside.stdout.strip().lower() != "true":
            self._run_git(["init"], timeout=8)

        existing = self._run_git(["remote", "get-url", "origin"], timeout=8)
        if existing.returncode == 0 and existing.stdout.strip():
            res = self._run_git(["remote", "set-url", "origin", clean_url], timeout=8)
        else:
            res = self._run_git(["remote", "add", "origin", clean_url], timeout=8)

        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or "Failed to configure Git remote.")

        return self.check_for_updates(fetch_remote=True)

    def pull_and_apply_update(self) -> Dict[str, Any]:
        """Pull latest commits from origin, install any updated requirements, and reload."""
        status = self.check_for_updates(fetch_remote=True)
        if not status.get("has_git") or not status.get("has_remote"):
            return {
                "success": False,
                "error": status.get("error") or "Git repository or remote origin is not configured.",
            }

        branch = status.get("branch") or "main"

        # Pull latest changes from origin/<branch>
        pull_res = self._run_git(["pull", "--autostash", "origin", branch], timeout=60)
        if pull_res.returncode != 0:
            err_msg = (pull_res.stderr or pull_res.stdout or "Git pull failed.").strip()
            return {"success": False, "error": f"Git pull failed: {err_msg}"}

        # Install requirements if requirements.txt exists
        req_file = self.repo_dir / "requirements.txt"
        if req_file.exists():
            try:
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "-r", str(req_file), "--quiet"],
                    cwd=str(self.repo_dir),
                    timeout=90,
                    capture_output=True,
                )
            except Exception:
                pass

        new_status = self.check_for_updates(fetch_remote=False)

        if self._on_reload_callback:
            threading.Timer(0.4, self._on_reload_callback).start()

        return {
            "success": True,
            "message": f"Successfully updated to commit {new_status.get('local_commit') or 'latest'}!",
            "new_commit": new_status.get("local_commit", ""),
            "status": new_status,
        }

    def start_background_watcher(self) -> None:
        """Start daemon thread that polls GitHub every check_interval_sec."""
        with self._lock:
            if self._watcher_started:
                return
            self._watcher_started = True

        def _loop():
            # Initial non-blocking check after startup
            time.sleep(2.0)
            self.check_for_updates(fetch_remote=True)
            while True:
                time.sleep(self.check_interval_sec)
                try:
                    self.check_for_updates(fetch_remote=True)
                except Exception:
                    pass

        t = threading.Thread(target=_loop, daemon=True, name="SKWELA-GitHub-AutoUpdater")
        t.start()
