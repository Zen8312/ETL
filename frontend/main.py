# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import sys
sys.dont_write_bytecode = True

import io
import os
import re
import secrets
import shutil
import stat
import tempfile
import threading
import zipfile
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Dict, Any, List

import pandas as pd
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

# Add project root and backend to path
ROOT_PATH = Path(__file__).resolve().parent.parent
if str(ROOT_PATH) not in sys.path:
    sys.path.insert(0, str(ROOT_PATH))
if str(ROOT_PATH / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT_PATH / "backend"))

from backend.config.paths import PathConfig
from backend.core.auto_updater import GitHubAutoUpdater
from backend.core.file_scanner import FileScanner
from backend.core.subject_normalizer import SubjectNormalizer
from backend.core.user_model import User, UserRepository, AuditLogRepository
from backend.etl.legacy_etl import LegacyETLProcessor
from backend.etl.subject_matcher_etl import SubjectMatcherETL

app = Flask(
    __name__,
    template_folder=str(Path(__file__).resolve().parent / "templates"),
    static_folder=str(Path(__file__).resolve().parent / "static"),
)
app.secret_key = "skwela-zino-secret-key-2026"
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
app.config["SESSION_COOKIE_NAME"] = "skwela_client_session"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

paths = PathConfig()
paths.ensure_directories()
user_repo = UserRepository(paths.AUTH_DB_PATH)
audit_repo = AuditLogRepository(paths.AUTH_DB_PATH)
auto_updater = GitHubAutoUpdater(ROOT_PATH, check_interval_sec=180)
auto_updater.start_background_watcher()


def record_paper_trail(
    category: str,
    action: str,
    details: str,
    status: str = "SUCCESS",
    actor_nickname: str = "",
    actor_full_name: str = "",
) -> None:
    """Helper to record an audit log / paper trail entry from any route."""
    try:
        nick = actor_nickname or session.get("nickname") or "Guest"
        fname = session.get("first_name", "")
        lname = session.get("last_name", "")
        full = actor_full_name or f"{fname} {lname}".strip() or nick
        ip = request.headers.get("X-Forwarded-For", request.remote_addr or "127.0.0.1").split(",")[0].strip()
        audit_repo.log_event(
            actor_nickname=nick,
            actor_full_name=full,
            category=category,
            action=action,
            details=details,
            status=status,
            ip_address=ip,
        )
    except Exception:
        pass

SEMESTER_NAMES = ["FIRST SEMESTER", "SECOND SEMESTER", "SUMMER"]
PROTECTED_REF_FILE = "College Enrollees.csv"
ALLOWED_DATA_EXTENSIONS = (".csv", ".xls", ".xlsx", ".xlsm")


# ------------------------------------------------------------------------------
# ISOLATED PER-CLIENT LAN SESSIONS & CODEBASE UPDATE DETECTOR
# ------------------------------------------------------------------------------
_SESSION_LOCK = threading.Lock()
# Maps each client browser's unique token -> isolated session dictionary
ACTIVE_CLIENT_SESSIONS: Dict[str, Dict[str, Any]] = {}
_MANUAL_RESTART_EPOCH: int = 0


def get_codebase_version() -> str:
    """
    Return the active server session epoch.
    Sessions remain valid across CSS/HTML edits and only reset when the server
    is manually reloaded via 'r' in the terminal or restarted.
    """
    return f"epoch:{_MANUAL_RESTART_EPOCH}"


def trigger_backend_or_ui_reload() -> str:
    """Force a build version bump (called when pressing 'r' in the Vite-style CLI)."""
    global _MANUAL_RESTART_EPOCH
    with _SESSION_LOCK:
        _MANUAL_RESTART_EPOCH += 1
        ACTIVE_CLIENT_SESSIONS.clear()
    return get_codebase_version()


def create_client_session(user_dict: Dict[str, Any]) -> str:
    """Create an isolated server-side session token for a single browser/PC on the LAN."""
    token = secrets.token_urlsafe(32)
    current_version = get_codebase_version()
    with _SESSION_LOCK:
        ACTIVE_CLIENT_SESSIONS[token] = {
            **user_dict,
            "code_version": current_version,
            "created_at": datetime.now().isoformat(),
        }
    session["client_token"] = token
    session["logged_in"] = True
    for k, v in user_dict.items():
        session[k] = v
    return token


def remove_client_session() -> None:
    """Log out ONLY the current PC/browser without affecting any other LAN user."""
    token = session.get("client_token")
    if token:
        with _SESSION_LOCK:
            ACTIVE_CLIENT_SESSIONS.pop(token, None)
    session.clear()


# ------------------------------------------------------------------------------
# AUTH DECORATOR & HELPERS
# ------------------------------------------------------------------------------
@app.after_request
def apply_no_cache_headers(response):
    """
    Prevent the browser from caching authenticated pages or the login page in BFCache.
    This ensures clicking the browser Back button after logging in redirects back to
    Dashboard instead of showing a cached Login screen (and clicking Back after
    logging out cannot show a cached Dashboard).
    """
    if not request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0, private"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


def is_client_authenticated() -> bool:
    """Check whether the current browser session holds a valid authenticated token."""
    token = session.get("client_token")
    if not session.get("logged_in") or not token:
        return False
    current_version = get_codebase_version()
    with _SESSION_LOCK:
        client_data = ACTIVE_CLIENT_SESSIONS.get(token)
        if not client_data:
            return False
        if client_data.get("code_version") != current_version:
            return False
    return True


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not is_client_authenticated():
            session.clear()
            if request.path.startswith("/api/"):
                return jsonify({"error": "Session expired. Please sign in again.", "auth_required": True}), 401
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def extract_course_from_filename(filename: str) -> str:
    """Smartly extract and rigidly map the course code from a filename."""
    name = filename.upper()
    if "BSBA" in name and "FM" in name:
        return "BSBA-FM"
    if "BSACT" in name:
        return "BSACT"
    if "BSA" in name:
        return "BSA"
    if "BSHM" in name and "FB" in name:
        return "BSHM-FB"
    if "BSHM" in name:
        return "BSHM"
    if "BSED" in name:
        if "ENG" in name or "ENLISH" in name:
            return "BSED-ENGLISH"
        if "FIL" in name:
            return "BSED-FILIPINO"
        if "MATH" in name:
            return "BSED-MATHEMATICS"
        if "SCI" in name:
            return "BSED-SCIENCE"
        if "SOC" in name or "STUD" in name:
            return "BSED-SOCSTUD"
    if "BEED" in name:
        return "BEED"
    if "BSBM" in name:
        return "BSBM"
    if "BSCRIM" in name or "CRIM" in name:
        return "BSCRIM"
    if "BSIT" in name:
        return "BSIT"
    if "BSTM" in name:
        return "BSTM"
    if "MAED" in name and "EM" in name:
        return "MAEd-EM"
    if "MAED" in name and "MATH" in name:
        return "MAEd-Math"
    if "PSYCH" in name:
        return "Psychology"

    name = name.replace(".CSV", "").replace(".XLSX", "").replace(".XLS", "")
    for yr in ["FIRST", "SECOND", "SCOND", "THIRD", "FOURTH", "1ST", "2ND", "3RD", "4TH"]:
        if yr in name:
            name = name.split(yr)[0]
            break
    return name.strip().strip("-").strip()


COURSE_TO_DEPT_MAP: Dict[str, str] = {
    "BSIT": "CCS",
    "BSA": "CBE",
    "BSACT": "CBE",
    "BSBA-FM": "CBE",
    "BSHM-FB": "CBE",
    "BSHM": "CBE",
    "BSTM": "CBE",
    "BSBM": "CBE",
    "BEED": "CTE",
    "BSED-ENGLISH": "CTE",
    "BSED-FILIPINO": "CTE",
    "BSED-MATHEMATICS": "CTE",
    "BSED-SCIENCE": "CTE",
    "BSED-SOCSTUD": "CTE",
    "MAEd-EM": "CTE",
    "MAEd-Math": "CTE",
    "BSCRIM": "CJE",
    "Psychology": "PSYCHOLOGY",
}


def detect_course_and_dept_from_text(text: str):
    """Detect (department, specialization) from a filename, sheet name, or header text."""
    up = (text or "").upper()
    detected_course = ""
    if "BSBA" in up and "FM" in up:
        detected_course = "BSBA-FM"
    elif "BSACT" in up:
        detected_course = "BSACT"
    elif re.search(r"\bBSA\b", up) or "ACCOUNTANCY" in up:
        detected_course = "BSA"
    elif "BSHM" in up and "FB" in up:
        detected_course = "BSHM-FB"
    elif "BSHM" in up or "HOSPITALITY" in up:
        detected_course = "BSHM"
    elif "BSED" in up or "SECONDARY EDUCATION" in up:
        if "ENG" in up or "ENLISH" in up:
            detected_course = "BSED-ENGLISH"
        elif "FIL" in up:
            detected_course = "BSED-FILIPINO"
        elif "MATH" in up:
            detected_course = "BSED-MATHEMATICS"
        elif "SCI" in up:
            detected_course = "BSED-SCIENCE"
        elif "SOC" in up or "STUD" in up:
            detected_course = "BSED-SOCSTUD"
    elif "BEED" in up or "ELEMENTARY EDUCATION" in up:
        detected_course = "BEED"
    elif "BSBM" in up:
        detected_course = "BSBM"
    elif "BSCRIM" in up or "CRIMINOLOGY" in up or re.search(r"\bCRIM\b", up):
        detected_course = "BSCRIM"
    elif "BSIT" in up or "INFORMATION TECHNOLOGY" in up:
        detected_course = "BSIT"
    elif "BSTM" in up or "TOURISM" in up:
        detected_course = "BSTM"
    elif "MAED" in up and "EM" in up:
        detected_course = "MAEd-EM"
    elif "MAED" in up and "MATH" in up:
        detected_course = "MAEd-Math"
    elif "PSYCH" in up:
        detected_course = "Psychology"

    if detected_course:
        dept = COURSE_TO_DEPT_MAP.get(detected_course, "")
        spec = "" if dept in ("CCS", "CJE", "PSYCHOLOGY") and detected_course in ("BSIT", "BSCRIM", "Psychology") else detected_course
        return dept, (detected_course if not spec else spec)

    for dept_code, keywords in [
        ("CCS", ["CCS", "COMPUTER STUDIES"]),
        ("CBE", ["CBE", "BUSINESS EDUCATION", "COMMERCE"]),
        ("CTE", ["CTE", "TEACHER EDUCATION"]),
        ("CJE", ["CJE", "CRIMINAL JUSTICE"]),
        ("PSYCHOLOGY", ["PSYCHOLOGY"]),
    ]:
        if any(k in up for k in keywords):
            return dept_code, ""
    return "", ""


def get_applicable_references(course_target: str) -> List[Path]:
    """Match clean course codes to reference CSVs/Excel files and sort chronologically."""
    refs = (
        list(paths.SUBJECT_REF_PATH.glob("*.csv"))
        + list(paths.SUBJECT_REF_PATH.glob("*.xlsx"))
        + list(paths.SUBJECT_REF_PATH.glob("*.xls"))
    )
    matched_refs = []
    for ref in refs:
        ref_course = extract_course_from_filename(ref.stem)
        if not ref_course:
            ref_name = ref.stem.upper()
            match = re.search(r"^(.*?)[-\s]*20\d{2}", ref_name)
            ref_course = match.group(1).strip(" -") if match else ref_name.split(" ")[0].strip(" -")
        if ref_course.upper() == course_target.upper():
            matched_refs.append(ref)

    def extract_year(name):
        match = re.search(r"(20\d{2})", name)
        return int(match.group(1)) if match else 0

    return sorted(matched_refs, key=lambda x: extract_year(x.name))


def consolidate_subject_matcher_files(output_dir: Path, department: str, specialization: str, semester: str, first_name: str):
    if specialization and specialization != "All":
        prefix = specialization
    elif department and department != "All":
        prefix = department
    elif semester and semester != "All":
        prefix = semester.replace(" ", "_")
    else:
        prefix = "ALL_DEPARTMENTS"

    def consolidate_group(suffix, out_name):
        files = list(output_dir.glob(f"*{suffix}"))
        if files:
            dfs = []
            for f in files:
                df = pd.read_csv(f)
                if not df.empty:
                    dfs.append(df)
            if dfs:
                consolidated_df = pd.concat(dfs, ignore_index=True)
                consolidated_df["Processed By"] = first_name
                consolidated_df.to_csv(output_dir / f"{prefix}_{out_name}", index=False, encoding="utf-8-sig")
            for f in files:
                try:
                    f.unlink()
                except Exception:
                    pass

    consolidate_group("_AVERAGE.csv", "CONSOLIDATED_AVERAGE.csv")
    consolidate_group("_FINAL.csv", "CONSOLIDATED_FINAL.csv")
    consolidate_group("_UNMATCHED_SUBJECTS.csv", "CONSOLIDATED_UNMATCHED_SUBJECTS.csv")


def get_directory_tree_structure(path: Path, depth=0, max_depth=4):
    if depth > max_depth or not path.exists() or path.is_file():
        return None
    structure = {}
    csv_files = list(path.glob("*.csv")) + list(path.glob("*.xlsx")) + list(path.glob("*.xls"))
    if csv_files:
        structure["__file_count"] = len(csv_files)
    for item in sorted(path.iterdir()):
        if item.is_dir():
            sub = get_directory_tree_structure(item, depth + 1, max_depth)
            if sub:
                structure[item.name] = sub
    return structure if structure else None


# ------------------------------------------------------------------------------
# AUTHENTICATION ROUTES
# ------------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if is_client_authenticated():
        return redirect(url_for("dashboard"))
    session.clear()

    error = None
    if request.method == "POST":
        nickname_input = request.form.get("nickname", "").strip()
        if not nickname_input:
            error = "Please enter your Nickname."
        else:
            try:
                user_obj = user_repo.authenticate(nickname_input)
                if user_obj:
                    session.permanent = bool(request.form.get("remember_me"))
                    create_client_session(user_obj.to_session_dict())
                    record_paper_trail(
                        category="AUTH",
                        action="User Login",
                        details=f"Signed in as '{user_obj.nickname}' ({user_obj.full_name})",
                        status="SUCCESS",
                        actor_nickname=user_obj.nickname,
                        actor_full_name=user_obj.full_name,
                    )
                    return redirect(url_for("dashboard"))
                else:
                    record_paper_trail(
                        category="AUTH",
                        action="Login Failed",
                        details=f"Invalid login attempt with nickname '{nickname_input}'",
                        status="WARNING",
                        actor_nickname=nickname_input,
                        actor_full_name="Unauthenticated",
                    )
                    error = "Invalid Nickname. Please contact Admin Zino."
            except Exception as e:
                error = f"Authentication error: {str(e)}"

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    if session.get("logged_in"):
        record_paper_trail(
            category="AUTH",
            action="User Logout",
            details=f"Signed out from session ('{session.get('nickname', 'User')}')",
            status="INFO",
        )
    remove_client_session()
    return redirect(url_for("login"))


@app.route("/api/check_nickname")
def api_check_nickname():
    """Validate whether a nickname belongs to an existing registered user."""
    nickname = (request.args.get("nickname") or "").strip()
    if not nickname:
        return jsonify({"valid": False})
    user_obj = user_repo.authenticate(nickname)
    if user_obj:
        return jsonify(
            {
                "valid": True,
                "nickname": user_obj.nickname,
                "full_name": user_obj.full_name,
            }
        )
    return jsonify({"valid": False})


@app.route("/api/update_nickname", methods=["POST"])
def api_update_nickname():
    """
    Allow any user who already has valid credentials (either logged-in or from the login portal)
    to update their nickname.
    """
    data = request.get_json(silent=True) or request.form
    current_nickname = (data.get("current_nickname") or "").strip()
    new_nickname = (data.get("new_nickname") or "").strip()

    # If the user is currently logged in and didn't pass current_nickname, use their session nickname
    if not current_nickname and session.get("logged_in"):
        current_nickname = session.get("nickname", "")

    if not current_nickname or not new_nickname:
        return jsonify({"error": "Please provide both your current nickname and new nickname."}), 400

    try:
        old_user = user_repo.authenticate(current_nickname)
        if not old_user:
            return jsonify({"error": "Current nickname is invalid. Only users with existing credentials can update their nickname."}), 403

        old_username = old_user.username
        updated_user = user_repo.update_nickname(old_user.nickname, new_nickname)
        new_username = updated_user.username

        # Migrate user's processed output directory if nickname changed
        if old_username != new_username:
            old_dir = paths.PROCESSED_PATH / old_username
            new_dir = paths.PROCESSED_PATH / new_username
            if old_dir.exists() and not new_dir.exists():
                try:
                    old_dir.rename(new_dir)
                except OSError:
                    pass

        # If the user is logged in as this account, update their live session immediately
        token = session.get("client_token")
        if session.get("logged_in") and token and session.get("username") == old_username:
            user_dict = updated_user.to_session_dict()
            for k, v in user_dict.items():
                session[k] = v
            with _SESSION_LOCK:
                if token in ACTIVE_CLIENT_SESSIONS:
                    ACTIVE_CLIENT_SESSIONS[token].update(user_dict)

        record_paper_trail(
            category="ACCOUNT",
            action="Nickname Updated",
            details=f"Updated nickname from '{old_user.nickname}' to '{updated_user.nickname}'",
            status="SUCCESS",
            actor_nickname=updated_user.nickname,
            actor_full_name=updated_user.full_name,
        )

        return jsonify(
            {
                "success": True,
                "message": f"Nickname updated to '{updated_user.nickname}'!",
                "nickname": updated_user.nickname,
                "username": updated_user.username,
                "initial": updated_user.nickname[0].upper(),
            }
        )
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400
    except Exception as e:
        return jsonify({"error": f"Failed to update nickname: {str(e)}"}), 500


@app.route("/api/update_profile", methods=["POST"])
@login_required
def api_update_profile():
    """Update the logged-in user's profile (nickname, full name, course, school, motto)."""
    data = request.get_json(silent=True) or request.form
    current_nickname = session.get("nickname", "")
    new_nickname = (data.get("nickname") or "").strip()
    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    course = (data.get("course") or "").strip()
    school = (data.get("school") or "").strip()
    motto = (data.get("motto") if data.get("motto") is not None else "").strip()
    status_emoji = (data.get("status_emoji") or "🔥").strip()
    status_animation = (data.get("status_animation") or "samurai").strip().lower()

    if not new_nickname:
        return jsonify({"error": "Nickname is required."}), 400

    try:
        old_user = user_repo.authenticate(current_nickname)
        if not old_user:
            return jsonify({"error": "Current user session could not be verified."}), 403

        old_username = old_user.username
        updated_user = user_repo.update_profile(
            current_nickname=old_user.nickname,
            new_nickname=new_nickname,
            first_name=first_name,
            last_name=last_name,
            course=course,
            school=school,
            motto=motto,
            status_emoji=status_emoji,
            status_animation=status_animation,
        )
        new_username = updated_user.username

        # Migrate user's processed output directory if nickname changed
        if old_username != new_username:
            old_dir = paths.PROCESSED_PATH / old_username
            new_dir = paths.PROCESSED_PATH / new_username
            if old_dir.exists() and not new_dir.exists():
                try:
                    old_dir.rename(new_dir)
                except OSError:
                    pass

        # Sync live session
        user_dict = updated_user.to_session_dict()
        for k, v in user_dict.items():
            session[k] = v
        token = session.get("client_token")
        if token:
            with _SESSION_LOCK:
                if token in ACTIVE_CLIENT_SESSIONS:
                    ACTIVE_CLIENT_SESSIONS[token].update(user_dict)

        changes = []
        if old_user.nickname != updated_user.nickname:
            changes.append(f"nickname '{old_user.nickname}' -> '{updated_user.nickname}'")
        if old_user.full_name != updated_user.full_name:
            changes.append(f"name '{old_user.full_name}' -> '{updated_user.full_name}'")
        if old_user.motto != updated_user.motto:
            changes.append("motto updated")
        if old_user.course != updated_user.course or old_user.school != updated_user.school:
            changes.append(f"course/school -> {updated_user.course} ({updated_user.school})")

        record_paper_trail(
            category="ACCOUNT",
            action="Profile Updated",
            details=f"Updated profile ({', '.join(changes) if changes else 'saved changes'})",
            status="SUCCESS",
            actor_nickname=updated_user.nickname,
            actor_full_name=updated_user.full_name,
        )

        display_name = updated_user.first_name + (f" {updated_user.last_name[0]}." if updated_user.last_name else "")
        return jsonify(
            {
                "success": True,
                "message": "Profile updated successfully!",
                "nickname": updated_user.nickname,
                "username": updated_user.username,
                "first_name": updated_user.first_name,
                "last_name": updated_user.last_name,
                "full_name": updated_user.full_name,
                "display_name": display_name,
                "course": updated_user.course,
                "school": updated_user.school,
                "motto": updated_user.motto or "Interns 2026 • Batch II",
                "raw_motto": updated_user.motto,
                "status_emoji": updated_user.status_emoji,
                "status_animation": updated_user.status_animation,
                "initial": updated_user.nickname[0].upper(),
            }
        )
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400
    except Exception as e:
        return jsonify({"error": f"Failed to update profile: {str(e)}"}), 500


# ------------------------------------------------------------------------------
# PAGE ROUTES
# ------------------------------------------------------------------------------
@app.route("/")
@app.route("/dashboard")
@login_required
def dashboard():
    username = session.get("username", "default_user")
    user_dir = paths.PROCESSED_PATH / username
    files_processed = 0
    sessions_count = 0
    if user_dir.exists():
        files_processed = len(list(user_dir.glob("**/*.csv"))) + len(list(user_dir.glob("**/*.xlsx")))
        sessions_count = len([d for d in user_dir.iterdir() if d.is_dir()])

    is_admin = session.get("last_name", "").strip().lower() == "ortega"
    recent_logs = audit_repo.get_logs(limit=8) if is_admin else []

    return render_template(
        "dashboard.html",
        active_page="dashboard",
        files_processed=files_processed,
        sessions_count=sessions_count,
        is_admin=is_admin,
        recent_logs=recent_logs,
    )


@app.route("/subjects")
@login_required
def subject_matcher():
    scanner = FileScanner()
    school_years = scanner.scan_directory_structure(paths.SCHOOL_YEARS_PATH)

    subject_refs = sorted(
        [
            {"name": f.name, "size_kb": round(f.stat().st_size / 1024, 1)}
            for f in (
                list(paths.SUBJECT_REF_PATH.glob("*.xlsx"))
                + list(paths.SUBJECT_REF_PATH.glob("*.csv"))
                + list(paths.SUBJECT_REF_PATH.glob("*.xls"))
            )
        ],
        key=lambda x: x["name"],
    ) if paths.SUBJECT_REF_PATH.exists() else []

    id_refs = sorted(
        [
            {"name": f.name, "size_kb": round(f.stat().st_size / 1024, 1)}
            for f in (
                list(paths.ID_NUMBER_PATH.glob("*.xlsx"))
                + list(paths.ID_NUMBER_PATH.glob("*.csv"))
                + list(paths.ID_NUMBER_PATH.glob("*.xls"))
            )
        ],
        key=lambda x: x["name"],
    ) if paths.ID_NUMBER_PATH.exists() else []

    return render_template(
        "subject_matcher.html",
        active_page="subjects",
        school_years=school_years,
        subject_refs=subject_refs,
        id_refs=id_refs,
    )


@app.route("/legacy")
@login_required
def legacy_matcher():
    scanner = FileScanner()
    school_years = scanner.scan_directory_structure(paths.SCHOOL_YEARS_PATH)
    all_refs = sorted(
        [
            f.name
            for f in paths.SUBJECT_REF_PATH.iterdir()
            if f.is_file() and f.suffix.lower() in [".csv", ".xlsx", ".xls"]
        ]
    ) if paths.SUBJECT_REF_PATH.exists() else []

    return render_template(
        "legacy_matcher.html",
        active_page="legacy",
        school_years=school_years,
        all_refs=all_refs,
    )


@app.route("/upload")
@app.route("/upload_data")
@login_required
def upload_data():
    total_files = (
        len([f for f in paths.SCHOOL_YEARS_PATH.rglob("*") if f.is_file() and f.suffix.lower() in ALLOWED_DATA_EXTENSIONS])
        if paths.SCHOOL_YEARS_PATH.exists()
        else 0
    )
    year_stats = []
    if paths.SCHOOL_YEARS_PATH.exists():
        for yp in sorted(paths.SCHOOL_YEARS_PATH.iterdir()):
            if yp.is_dir() and yp.name.startswith("SY"):
                cnt = len([f for f in yp.rglob("*") if f.is_file() and f.suffix.lower() in ALLOWED_DATA_EXTENSIONS])
                year_stats.append({"name": yp.name, "count": cnt})

    structure = get_directory_tree_structure(paths.SCHOOL_YEARS_PATH) or {}
    id_ref_files = sorted(
        [
            f.name
            for f in paths.ID_NUMBER_PATH.iterdir()
            if f.is_file() and f.suffix.lower() in ALLOWED_DATA_EXTENSIONS and f.name != PROTECTED_REF_FILE
        ]
    ) if paths.ID_NUMBER_PATH.exists() else []
    subject_ref_files = sorted(
        [
            f.name
            for f in paths.SUBJECT_REF_PATH.iterdir()
            if f.is_file() and f.suffix.lower() in ALLOWED_DATA_EXTENSIONS
        ]
    ) if paths.SUBJECT_REF_PATH.exists() else []

    return render_template(
        "upload.html",
        active_page="upload",
        semesters=SEMESTER_NAMES,
        total_files=total_files,
        year_stats=year_stats,
        school_years=[ys["name"] for ys in year_stats],
        structure=structure,
        id_ref_files=id_ref_files,
        subject_ref_files=subject_ref_files,
        protected_file=PROTECTED_REF_FILE,
    )


@app.route("/get_downloads")
@login_required
def legacy_get_downloads_redirect():
    return redirect(url_for("downloads"))


@app.route("/downloads")
@login_required
def downloads():
    username = session.get("username", "default_user")
    user_processed_path = paths.PROCESSED_PATH / username
    session_list = []
    total_files = 0
    last_run_str = "N/A"

    if user_processed_path.exists():
        dirs = sorted(
            [d for d in user_processed_path.glob("*") if d.is_dir()],
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        )
        for idx, d in enumerate(dirs):
            files = [f for f in d.glob("*") if f.is_file()]
            total_files += len(files)
            mtime = datetime.fromtimestamp(d.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            if idx == 0:
                last_run_str = mtime
            session_list.append(
                {
                    "name": d.name,
                    "date": mtime,
                    "file_count": len(files),
                }
            )

    return render_template(
        "downloads.html",
        active_page="downloads",
        sessions=session_list,
        total_sessions=len(session_list),
        total_files=total_files,
        last_run=last_run_str,
    )


# ------------------------------------------------------------------------------
# AJAX / JSON API ENDPOINTS
# ------------------------------------------------------------------------------
@app.route("/api/scan_tree")
@login_required
def api_scan_tree():
    scanner = FileScanner()
    sy = request.args.get("school_year", "").strip()
    sem = request.args.get("semester", "All").strip() or "All"
    dept = request.args.get("department", "All").strip() or "All"
    spec = request.args.get("specialization", "All").strip() or "All"

    if not sy:
        return jsonify({"semesters": [], "departments": [], "specializations": [], "files": [], "auto_ref": None})

    semesters = scanner.get_semesters(sy, paths.SCHOOL_YEARS_PATH)
    departments = scanner.get_departments(sy, sem, paths.SCHOOL_YEARS_PATH) if sem != "All" else []
    specs = []
    if sem != "All" and dept != "All":
        raw_specs = scanner.get_specializations(sy, sem, dept, paths.SCHOOL_YEARS_PATH)
        specs = [s for s in raw_specs if s != dept]

    base_path = paths.SCHOOL_YEARS_PATH / sy
    if sem != "All":
        base_path = base_path / sem
    if dept != "All":
        base_path = base_path / dept
    if spec != "All" and spec != dept:
        base_path = base_path / spec

    files = []
    if base_path.exists():
        raw_files = sorted(
            [
                f
                for f in base_path.rglob("*")
                if f.is_file() and f.suffix.lower() in [".csv", ".xls", ".xlsx", ".xlsm"]
            ]
        )
        for f in raw_files:
            try:
                rel = str(f.relative_to(paths.SCHOOL_YEARS_PATH))
            except ValueError:
                rel = f.name
            files.append(
                {
                    "rel_path": rel,
                    "display": f"{f.parent.name} / {f.name}",
                    "name": f.name,
                }
            )

    preview_course = spec if (spec != "All") else (dept if dept != "All" else "")
    auto_ref = None
    if preview_course:
        processor = LegacyETLProcessor()
        auto_ref = processor.auto_detect_reference_filename(preview_course, sy)

    return jsonify(
        {
            "semesters": semesters,
            "departments": departments,
            "specializations": specs,
            "files": files,
            "auto_ref": auto_ref,
        }
    )


@app.route("/api/preview_ref")
@login_required
def api_preview_ref():
    ref_type = request.args.get("type", "subject")
    filename = request.args.get("filename", "")
    base_dir = paths.SUBJECT_REF_PATH if ref_type == "subject" else paths.ID_NUMBER_PATH
    target = (base_dir / filename).resolve()

    if not str(target).startswith(str(base_dir.resolve())) or not target.exists():
        return jsonify({"error": "Reference file not found."}), 404

    try:
        if target.suffix.lower() == ".csv":
            df = pd.read_csv(target, nrows=10)
        else:
            df = pd.read_excel(target, nrows=10)
        df = df.fillna("")
        return jsonify(
            {
                "columns": [str(c) for c in df.columns],
                "rows": df.astype(str).values.tolist(),
            }
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/run_subject_matcher", methods=["POST"])
@login_required
def api_run_subject_matcher():
    data = request.get_json(force=True)
    sy = data.get("school_year")
    sem = data.get("semester", "All")
    dept = data.get("department", "All")
    spec = data.get("specialization", "All")
    apply_id_matching = bool(data.get("apply_id_matching", True))
    auto_detect_refs = bool(data.get("auto_detect_refs", True))
    subject_ref_name = data.get("subject_ref_file")
    id_ref_name = data.get("id_ref_file")
    selected_rel_paths = data.get("selected_files", [])

    if not sy or not selected_rel_paths:
        return jsonify({"error": "Please select a school year and at least one file to process."}), 400

    selected_files = []
    for rel in selected_rel_paths:
        fp = (paths.SCHOOL_YEARS_PATH / rel).resolve()
        if str(fp).startswith(str(paths.SCHOOL_YEARS_PATH.resolve())) and fp.exists():
            selected_files.append(fp)

    if not selected_files:
        return jsonify({"error": "No valid files found to process."}), 400

    try:
        etl = SubjectMatcherETL()
        etl.current_school_year = sy

        if apply_id_matching and id_ref_name:
            id_ref_path = paths.ID_NUMBER_PATH / id_ref_name
            if id_ref_path.exists():
                etl.id_matcher.load_id_reference(id_ref_path)
                etl.id_reference_file = id_ref_path

        if not auto_detect_refs:
            if not subject_ref_name:
                return jsonify({"error": "Please select a Subject Reference file."}), 400
            subj_ref_path = paths.SUBJECT_REF_PATH / subject_ref_name
            if not subj_ref_path.exists():
                return jsonify({"error": "Selected Subject Reference file does not exist."}), 400
            etl.normalizer.load_reference_subjects(subj_ref_path)
            etl.reference_file = subj_ref_path
            etl.reference_files_used.append(subj_ref_path.name)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        username = session.get("username", "default_user")
        first_name = session.get("first_name", "System")

        parts = [sy]
        if sem and sem != "All":
            parts.append(sem.replace(" ", "_"))
        if dept and dept != "All":
            parts.append(dept)
        if spec and spec != "All":
            parts.append(spec)
        elif not dept or dept == "All":
            parts.append("ALL_DEPARTMENTS")

        folder_name = "_".join(parts) + f"_{timestamp}"
        output_dir = paths.PROCESSED_PATH / username / folder_name
        output_dir.mkdir(parents=True, exist_ok=True)

        etl.processing_stats["total_files"] = len(selected_files)
        all_unmatched = []
        total_id_matches = 0
        total_id_no_matches = 0
        total_unmatched_rows = 0
        processed_count = 0

        for i, file in enumerate(selected_files):
            if auto_detect_refs:
                etl.normalizer.save_learned_memory()
                etl.normalizer = SubjectNormalizer()
                # Try filename first, then fall back to parent folder(s) / selected specialization / department
                candidate_targets = []
                fn_course = extract_course_from_filename(file.name)
                if fn_course:
                    candidate_targets.append(fn_course)
                for folder_hint in [file.parent.name, file.parent.parent.name, spec, dept]:
                    if folder_hint and folder_hint != "All":
                        mapped = extract_course_from_filename(folder_hint)
                        for cand in (mapped, folder_hint):
                            if cand and cand not in candidate_targets:
                                candidate_targets.append(cand)
                # Map department-level folders that correspond to a single program
                dept_default_map = {"CCS": "BSIT", "CJE": "BSCRIM", "PSYCHOLOGY": "Psychology"}
                for folder_hint in [file.parent.name, dept]:
                    if folder_hint and folder_hint.upper() in dept_default_map:
                        mapped_default = dept_default_map[folder_hint.upper()]
                        if mapped_default not in candidate_targets:
                            candidate_targets.append(mapped_default)

                refs = []
                for cand in candidate_targets:
                    refs = get_applicable_references(cand)
                    if refs:
                        break

                if refs:
                    # Load chronologically (oldest -> newest) with merge=True so newest prospectus
                    # takes precedence while older codes remain available as fallback
                    for ref in refs:
                        etl.normalizer.load_reference_subjects(ref, merge=True)
                        if ref.name not in etl.reference_files_used:
                            etl.reference_files_used.append(ref.name)
                    etl.reference_file = refs[-1]
                else:
                    etl.reference_file = None
                    etl.missing_reference_files.append(
                        {
                            "file": file.name,
                            "detected": fn_course or file.parent.name,
                            "folder": file.parent.name,
                        }
                    )

            success, avg_count, final_count, unmatched, id_matches, id_no_matches, unmatched_rows = etl.process_file(
                file, etl.normalizer.reference_subjects, output_dir, apply_id_matching
            )
            if success:
                for suffix in ["_AVERAGE.csv", "_FINAL.csv", "_UNMATCHED_SUBJECTS.csv"]:
                    expected_file = output_dir / f"{file.stem}{suffix}"
                    if expected_file.exists():
                        expected_file.rename(output_dir / f"{file.stem}_batch{i}{suffix}")
                all_unmatched.extend(unmatched)
                total_id_matches += len(id_matches)
                total_id_no_matches += len(id_no_matches)
                total_unmatched_rows += unmatched_rows
                processed_count += 1

        consolidate_subject_matcher_files(output_dir, dept, spec, sem, first_name)

        if etl.unmatched_exporter and etl.unmatched_exporter.all_unmatched_records:
            etl.unmatched_exporter.export_all_unmatched(output_dir)

        etl.normalizer.save_learned_memory()
        report_lines = etl.generate_report(
            output_dir, all_unmatched, total_id_matches, total_id_no_matches, total_unmatched_rows
        )

        total_rows = etl.processing_stats.get("total_rows", 0)
        matched_rows = etl.processing_stats.get("matched_rows", 0)
        match_rate = round((matched_rows / total_rows) * 100, 1) if total_rows > 0 else 0.0

        record_paper_trail(
            category="ETL",
            action="Subject Matcher Run",
            details=(
                f"Processed {processed_count}/{len(selected_files)} file(s) in {sy} "
                f"({total_rows} rows, {match_rate}% match rate, {total_id_matches} ID matches) -> {output_dir.name}"
            ),
            status="SUCCESS" if processed_count > 0 else "WARNING",
        )

        return jsonify(
            {
                "success": True,
                "session_name": output_dir.name,
                "processed_count": processed_count,
                "failed_count": len(etl.failed_files),
                "failed_files": etl.failed_files,
                "missing_reference_files": etl.missing_reference_files,
                "total_files": len(selected_files),
                "total_rows": total_rows,
                "matched_rows": matched_rows,
                "match_rate": match_rate,
                "total_id_matches": total_id_matches,
                "total_unmatched_rows": total_unmatched_rows,
                "unmatched_subjects": sorted(list(set(all_unmatched))),
                "report_text": "\n".join(report_lines) if report_lines else "",
            }
        )
    except Exception as e:
        return jsonify({"error": f"Error during processing: {str(e)}"}), 500


@app.route("/api/run_legacy_matcher", methods=["POST"])
@login_required
def api_run_legacy_matcher():
    data = request.get_json(force=True)
    sy = data.get("school_year")
    sem = data.get("semester", "All")
    dept = data.get("department", "All")
    course = data.get("course", "All")
    auto_detect = bool(data.get("auto_detect", True))
    manual_ref = data.get("manual_ref")

    if not sy:
        return jsonify({"error": "Please select a School Year."}), 400

    target_dir = paths.SCHOOL_YEARS_PATH / sy
    if sem != "All":
        target_dir = target_dir / sem
        if dept != "All":
            target_dir = target_dir / dept
            if course != "All" and course != dept:
                target_dir = target_dir / course

    if not target_dir.exists():
        return jsonify({"error": "Selected directory does not exist."}), 400

    explicit_ref_path = None
    if not auto_detect and manual_ref:
        candidate = paths.SUBJECT_REF_PATH / manual_ref
        if candidate.exists():
            explicit_ref_path = candidate

    username = session.get("username", "default_user")
    processor = LegacyETLProcessor()
    results = processor.process_directory(target_dir, sy, username, explicit_ref_path=explicit_ref_path)

    if not results:
        return jsonify({"error": "No valid data was extracted. Check the file formats."}), 400

    unmatched_serialized = {}
    total_unmatched = 0
    for c_name, subjects in sorted(results["unmatched_tracker"].items()):
        unmatched_serialized[c_name] = [
            {"subject": sub, "file_count": len(files)} for sub, files in sorted(subjects.items())
        ]
        total_unmatched += len(subjects)

    record_paper_trail(
        category="ETL",
        action="XIX CSV Converter Run",
        details=(
            f"Converted {results['stats'].get('successful_files', 0)}/{results['stats'].get('total_files', 0)} Form XIX file(s) "
            f"in {sy} ({results['stats'].get('total_records', 0)} rows, {total_unmatched} unmatched) -> {results['output_dir'].name}"
        ),
        status="SUCCESS",
    )

    report_file_path = results["output_dir"] / "processing_report.txt"
    legacy_report_text = ""
    if report_file_path.exists():
        try:
            legacy_report_text = report_file_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            legacy_report_text = ""

    return jsonify(
        {
            "success": True,
            "session_name": results["output_dir"].name,
            "stats": results["stats"],
            "total_unmatched": total_unmatched,
            "unmatched_by_course": unmatched_serialized,
            "report_text": legacy_report_text,
        }
    )


@app.route("/api/detect_upload_metadata", methods=["POST"])
@login_required
def api_detect_upload_metadata():
    """
    Inspect an attached CSV/Excel file's filename, worksheet names, and top header rows
    to auto-detect School Year, Semester, Department, and Specialization.
    """
    f = request.files.get("file")
    filename = (f.filename if f and f.filename else request.form.get("filename", "")).strip()
    if not filename:
        return jsonify({})

    search_texts = [filename]

    # Peek inside the uploaded file (sheet names + top 12 rows) if file payload was provided
    if f and f.filename:
        suffix = Path(f.filename).suffix.lower()
        try:
            raw_bytes = f.read()
            buf = io.BytesIO(raw_bytes)
            if suffix in (".xls", ".xlsx", ".xlsm"):
                xl = pd.ExcelFile(buf)
                search_texts.extend(xl.sheet_names)
                for sname in xl.sheet_names[:5]:
                    head_df = xl.parse(sname, nrows=12, header=None)
                    cell_str = " ".join(head_df.fillna("").astype(str).values.flatten().tolist())
                    search_texts.append(cell_str)
            elif suffix == ".csv":
                sample_text = raw_bytes[:4096].decode("utf-8", errors="ignore")
                search_texts.append(sample_text)
        except Exception:
            pass

    combined_text = " | ".join(search_texts)

    # 1. Detect School Year (e.g. SY2025-2026 or 2025-2026 -> SY 2025-2026)
    school_year = ""
    sy_match = re.search(r"(?:SY|AY|S\.Y\.|A\.Y\.)?\s*(20\d{2})\s*[-–]\s*(20\d{2})", combined_text, re.IGNORECASE)
    if sy_match:
        school_year = f"SY {sy_match.group(1)}-{sy_match.group(2)}"

    # 2. Detect Semester
    semester = ""
    up_fname = filename.upper()
    up_all = combined_text.upper()
    for target_txt in (up_fname, up_all):
        if re.search(r"\b(SECOND\s+SEM|2ND\s+SEM|SECOND\s+SEMESTER)\b", target_txt):
            semester = "SECOND SEMESTER"
            break
        if re.search(r"\b(FIRST\s+SEM|1ST\s+SEM|FIRST\s+SEMESTER)\b", target_txt):
            semester = "FIRST SEMESTER"
            break
        if re.search(r"\bSUMMER\b", target_txt):
            semester = "SUMMER"
            break

    # 3. Detect Department & Specialization
    dept, spec = detect_course_and_dept_from_text(filename)
    if not dept:
        for txt in search_texts[1:]:
            d, s = detect_course_and_dept_from_text(txt)
            if d:
                dept, spec = d, s
                break

    return jsonify(
        {
            "school_year": school_year,
            "semester": semester,
            "department": dept,
            "specialization": spec,
        }
    )


@app.route("/api/upload_csv", methods=["POST"])
@login_required
def api_upload_csv():
    school_year = request.form.get("school_year", "").strip()
    semester = request.form.get("semester", "").strip().upper()
    department = request.form.get("department", "").strip()
    specialization = request.form.get("specialization", "").strip()
    uploaded_files = request.files.getlist("files")

    if not school_year or not semester or not department or not uploaded_files:
        return jsonify({"error": "Please fill in School Year, Semester, Department, and select CSV files."}), 400

    if semester not in SEMESTER_NAMES:
        return jsonify({"error": f"Invalid semester. Must be one of: {', '.join(SEMESTER_NAMES)}"}), 400

    target_path = paths.SCHOOL_YEARS_PATH / school_year / semester / department
    if specialization:
        target_path = target_path / specialization
    target_path.mkdir(parents=True, exist_ok=True)

    saved_files = []
    rejected_files = []
    for f in uploaded_files:
        if not f.filename:
            continue
        if not f.filename.lower().endswith(ALLOWED_DATA_EXTENSIONS):
            rejected_files.append(f.filename)
            continue
        safe_name = f.filename.replace("/", "_").replace("\\", "_")
        f.save(target_path / safe_name)
        saved_files.append(safe_name)

    rel_target = str(target_path.relative_to(paths.SCHOOL_YEARS_PATH))
    record_paper_trail(
        category="UPLOAD",
        action="Data Files Uploaded",
        details=f"Uploaded {len(saved_files)} file(s) to {rel_target}",
        status="SUCCESS",
    )
    return jsonify(
        {
            "success": True,
            "target_path": rel_target,
            "saved_files": saved_files,
            "rejected_files": rejected_files,
        }
    )


@app.route("/api/upload_zip", methods=["POST"])
@login_required
def api_upload_zip():
    zip_file = request.files.get("zip_file")
    if not zip_file or not zip_file.filename:
        return jsonify({"error": "Please select a ZIP file to upload."}), 400

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            zip_path = tmp_path / "uploaded.zip"
            zip_file.save(zip_path)

            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(tmp_path)

            files_copied = []
            errors = []

            for root, dirs, files in os.walk(tmp_path):
                root_path = Path(root)
                rel_path = root_path.relative_to(tmp_path) if root_path != tmp_path else Path(".")
                path_parts = rel_path.parts

                semester = None
                school_year = None
                department = None
                specialization = None

                for part in path_parts:
                    if part.upper() in SEMESTER_NAMES:
                        semester = part.upper()
                        break

                for part in path_parts:
                    if re.search(r"SY\s*\d{4}-\d{4}", part, re.IGNORECASE):
                        school_year = part.strip()
                        break

                if semester:
                    sem_found = False
                    for part in path_parts:
                        if sem_found and part.upper() not in SEMESTER_NAMES and part not in ["csv_files", "data", "files"]:
                            department = part
                            break
                        if part.upper() == semester:
                            sem_found = True

                if department:
                    dept_found = False
                    for part in path_parts:
                        if (
                            dept_found
                            and part not in [department, semester]
                            and part.upper() not in SEMESTER_NAMES
                            and part not in ["csv_files", "data", "files"]
                        ):
                            specialization = part
                            break
                        if part == department:
                            dept_found = True

                for file in files:
                    if file.lower().endswith(ALLOWED_DATA_EXTENSIONS):
                        file_path = root_path / file
                        if school_year and semester:
                            target_path = paths.SCHOOL_YEARS_PATH / school_year / semester
                            if department:
                                target_path = target_path / department
                            if specialization:
                                target_path = target_path / specialization
                            target_path.mkdir(parents=True, exist_ok=True)
                            dest_file = target_path / file
                            shutil.copy2(file_path, dest_file)
                            files_copied.append(
                                {
                                    "source": file,
                                    "dest": str(dest_file.relative_to(paths.SCHOOL_YEARS_PATH)),
                                }
                            )
                        else:
                            errors.append(f"Cannot determine school year / semester structure for {file}")

            record_paper_trail(
                category="UPLOAD",
                action="ZIP Archive Extracted",
                details=f"Extracted and imported {len(files_copied)} data file(s) from '{zip_file.filename}'",
                status="SUCCESS",
            )
            return jsonify(
                {
                    "success": True,
                    "copied_count": len(files_copied),
                    "files_copied": files_copied,
                    "errors": errors,
                }
            )
    except Exception as e:
        return jsonify({"error": f"Error extracting ZIP: {str(e)}"}), 500


@app.route("/api/session_details/<session_name>")
@login_required
def api_session_details(session_name):
    username = session.get("username", "default_user")
    user_dir = (paths.PROCESSED_PATH / username).resolve()
    session_path = (user_dir / session_name).resolve()

    if not str(session_path).startswith(str(user_dir)) or not session_path.exists():
        return jsonify({"error": "Session not found."}), 404

    files = [f for f in session_path.glob("*") if f.is_file()]
    total_size_mb = sum(f.stat().st_size for f in files) / (1024 * 1024)
    report_file = session_path / "processing_report.txt"
    report_content = report_file.read_text(encoding="utf-8") if report_file.exists() else ""

    file_items = []
    for f in sorted(files, key=lambda x: x.name):
        file_items.append(
            {
                "name": f.name,
                "size_kb": round(f.stat().st_size / 1024, 1),
                "can_preview": f.suffix.lower() in [".csv", ".xlsx", ".xls"],
            }
        )

    return jsonify(
        {
            "name": session_path.name,
            "processed_at": datetime.fromtimestamp(session_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "file_count": len(file_items),
            "total_size_mb": round(total_size_mb, 2),
            "has_report": report_file.exists(),
            "report_content": report_content,
            "files": file_items,
        }
    )


@app.route("/api/preview_session_file/<session_name>/<filename>")
@login_required
def api_preview_session_file(session_name, filename):
    username = session.get("username", "default_user")
    user_dir = (paths.PROCESSED_PATH / username).resolve()
    target = (user_dir / session_name / filename).resolve()

    if not str(target).startswith(str(user_dir)) or not target.exists():
        return jsonify({"error": "File not found."}), 404

    try:
        if target.suffix.lower() == ".csv":
            df = pd.read_csv(target, nrows=10)
        else:
            df = pd.read_excel(target, nrows=10)
        df = df.fillna("")
        return jsonify(
            {
                "filename": target.name,
                "columns": [str(c) for c in df.columns],
                "rows": df.astype(str).values.tolist(),
            }
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/download/file/<session_name>/<filename>")
@login_required
def download_session_file(session_name, filename):
    username = session.get("username", "default_user")
    user_dir = (paths.PROCESSED_PATH / username).resolve()
    target = (user_dir / session_name / filename).resolve()

    if not str(target).startswith(str(user_dir)) or not target.exists():
        return "File not found", 404

    record_paper_trail(
        category="DOWNLOAD",
        action="File Downloaded",
        details=f"Downloaded file '{target.name}' from session '{session_name}'",
        status="INFO",
    )
    return send_file(target, as_attachment=True, download_name=target.name)


@app.route("/download/report/<session_name>")
@login_required
def download_session_report(session_name):
    username = session.get("username", "default_user")
    user_dir = (paths.PROCESSED_PATH / username).resolve()
    target = (user_dir / session_name / "processing_report.txt").resolve()

    if not str(target).startswith(str(user_dir)) or not target.exists():
        return "Report not found", 404

    record_paper_trail(
        category="DOWNLOAD",
        action="Report Downloaded",
        details=f"Downloaded processing_report.txt from session '{session_name}'",
        status="INFO",
    )
    return send_file(target, as_attachment=True, download_name="processing_report.txt")


@app.route("/download/zip/<session_name>")
@login_required
def download_session_zip(session_name):
    username = session.get("username", "default_user")
    user_dir = (paths.PROCESSED_PATH / username).resolve()
    session_path = (user_dir / session_name).resolve()

    if not str(session_path).startswith(str(user_dir)) or not session_path.exists():
        return "Session not found", 404

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for fp in session_path.rglob("*"):
            if fp.is_file():
                rel = fp.relative_to(session_path)
                zf.write(fp, arcname=f"{session_path.name}/{rel}")
    zip_buffer.seek(0)

    record_paper_trail(
        category="DOWNLOAD",
        action="Session ZIP Downloaded",
        details=f"Downloaded full ZIP archive '{session_path.name}.zip'",
        status="INFO",
    )
    return send_file(
        zip_buffer,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"{session_path.name}.zip",
    )


@app.route("/api/delete_session/<session_name>", methods=["POST"])
@login_required
def api_delete_session(session_name):
    username = session.get("username", "default_user")
    user_dir = (paths.PROCESSED_PATH / username).resolve()
    session_path = (user_dir / session_name).resolve()

    if not str(session_path).startswith(str(user_dir)) or not session_path.exists():
        return jsonify({"error": "Session not found."}), 404

    try:
        shutil.rmtree(session_path)
        record_paper_trail(
            category="SESSION",
            action="Session Deleted",
            details=f"Permanently deleted session '{session_name}'",
            status="WARNING",
        )
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/delete_all_sessions", methods=["POST"])
@login_required
def api_delete_all_sessions():
    username = session.get("username", "default_user")
    user_dir = (paths.PROCESSED_PATH / username).resolve()
    if not user_dir.exists():
        return jsonify({"success": True, "deleted_count": 0})

    deleted_count = 0
    try:
        for item in list(user_dir.iterdir()):
            if item.is_dir():
                shutil.rmtree(item)
                deleted_count += 1
        record_paper_trail(
            category="SESSION",
            action="All Sessions Deleted",
            details=f"Deleted all ({deleted_count}) processing session(s)",
            status="WARNING",
        )
        return jsonify({"success": True, "deleted_count": deleted_count})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/delete_session_file/<session_name>/<filename>", methods=["POST"])
@login_required
def api_delete_session_file(session_name, filename):
    username = session.get("username", "default_user")
    user_dir = (paths.PROCESSED_PATH / username).resolve()
    target = (user_dir / session_name / filename).resolve()

    if not str(target).startswith(str(user_dir)) or not target.exists() or not target.is_file():
        return jsonify({"error": "File not found."}), 404

    try:
        target.unlink()
        record_paper_trail(
            category="SESSION",
            action="Session File Deleted",
            details=f"Deleted file '{filename}' from session '{session_name}'",
            status="WARNING",
        )
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def _force_remove_readonly(func, path, exc_info):
    """Clear read-only bit on Windows and retry deletion during shutil.rmtree."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def _prune_empty_school_year_parents(start_dir: Path, root_dir: Path) -> None:
    """Remove empty parent directories up to root_dir (without deleting root_dir itself)."""
    curr = start_dir.resolve()
    root_res = root_dir.resolve()
    while curr != root_res and str(curr).startswith(str(root_res)):
        if curr.exists() and curr.is_dir() and not any(curr.iterdir()):
            try:
                curr.rmdir()
            except OSError:
                break
            curr = curr.parent
        else:
            break


@app.route("/api/delete_uploaded_data", methods=["POST"])
@login_required
def api_delete_uploaded_data():
    """
    Delete an individual uploaded data file (rel_path) or an entire uploaded folder
    (school_year / semester / department / specialization) from raw/school_years/.
    """
    data = request.get_json(force=True)
    root_dir = paths.SCHOOL_YEARS_PATH.resolve()
    rel_path = (data.get("rel_path") or "").strip()

    try:
        if rel_path:
            target_file = (root_dir / rel_path).resolve()
            if not str(target_file).startswith(str(root_dir)) or not target_file.exists() or not target_file.is_file():
                return jsonify({"error": "Uploaded file not found."}), 404
            parent_dir = target_file.parent
            target_file.unlink()
            _prune_empty_school_year_parents(parent_dir, root_dir)
            record_paper_trail(
                category="UPLOAD",
                action="Uploaded File Deleted",
                details=f"Deleted uploaded file '{rel_path}'",
                status="WARNING",
            )
            return jsonify({"success": True, "message": f"Deleted '{target_file.name}'."})

        sy = (data.get("school_year") or "").strip()
        sem = (data.get("semester") or "All").strip()
        dept = (data.get("department") or "All").strip()
        spec = (data.get("specialization") or "All").strip()

        if not sy or sy == "All":
            return jsonify({"error": "Please select a School Year to delete."}), 400

        target_dir = root_dir / sy
        label_parts = [sy]
        if sem and sem != "All":
            target_dir = target_dir / sem
            label_parts.append(sem)
            if dept and dept != "All":
                target_dir = target_dir / dept
                label_parts.append(dept)
                if spec and spec != "All" and spec != dept:
                    target_dir = target_dir / spec
                    label_parts.append(spec)

        target_dir = target_dir.resolve()
        if not str(target_dir).startswith(str(root_dir)) or target_dir == root_dir or not target_dir.exists():
            return jsonify({"error": "Selected directory not found."}), 404

        parent_dir = target_dir.parent
        shutil.rmtree(target_dir, onerror=_force_remove_readonly)
        _prune_empty_school_year_parents(parent_dir, root_dir)

        label_str = " / ".join(label_parts)
        record_paper_trail(
            category="UPLOAD",
            action="Uploaded Folder Deleted",
            details=f"Deleted uploaded folder '{label_str}'",
            status="WARNING",
        )
        return jsonify({"success": True, "message": f"Deleted folder '{label_str}'."})
    except Exception as e:
        return jsonify({"error": f"Failed to delete uploaded data: {str(e)}"}), 500


@app.route("/api/manage_reference", methods=["POST"])
@login_required
def api_manage_reference():
    """Manage ID Reference CSVs or Subject Reference files (upload, replace, rename, delete)."""
    action_type = request.form.get("action_type", "")
    ref_category = (request.form.get("ref_category") or "id").strip().lower()
    is_subject_ref = ref_category == "subject"
    upload_dir = paths.SUBJECT_REF_PATH if is_subject_ref else paths.ID_NUMBER_PATH
    upload_dir.mkdir(parents=True, exist_ok=True)
    allowed_exts = (".csv", ".xls", ".xlsx") if is_subject_ref else (".csv",)
    label_prefix = "Subject Reference" if is_subject_ref else "ID Reference CSV"

    if action_type == "upload":
        csv_file = request.files.get("csv_file")
        if not csv_file or not csv_file.filename:
            return jsonify({"error": f"Please select a {label_prefix} file to upload."}), 400
        orig_ext = Path(csv_file.filename).suffix.lower()
        if orig_ext not in allowed_exts:
            return jsonify({"error": f"Allowed file formats for {label_prefix}: {', '.join(allowed_exts)}"}), 400

        upload_action = request.form.get("upload_action", "new")
        if upload_action == "replace":
            final_name = Path(request.form.get("existing_file", "")).name
        else:
            custom_name = request.form.get("custom_name", "").strip()
            if custom_name:
                final_name = Path(custom_name).name
                if not Path(final_name).suffix.lower() in allowed_exts:
                    final_name += orig_ext
            else:
                final_name = Path(csv_file.filename).name

        if not final_name or (not is_subject_ref and final_name == PROTECTED_REF_FILE):
            return jsonify({"error": f"You cannot overwrite the protected file '{PROTECTED_REF_FILE}'."}), 400

        csv_file.save(upload_dir / final_name)
        record_paper_trail(
            category="REFERENCE",
            action=f"{label_prefix} Uploaded" if upload_action == "new" else f"{label_prefix} Replaced",
            details=f"{'Uploaded new' if upload_action == 'new' else 'Replaced'} {label_prefix} file '{final_name}'",
            status="SUCCESS",
        )
        return jsonify({"success": True, "message": f"{label_prefix} file '{final_name}' has been saved."})

    elif action_type == "rename":
        old_name = Path(request.form.get("rename_target", "")).name
        new_raw = request.form.get("new_filename", "").strip()
        if not old_name or not new_raw:
            return jsonify({"error": "Please select a file and provide a new name."}), 400

        old_ext = Path(old_name).suffix or ".csv"
        new_name = Path(new_raw).name
        if Path(new_name).suffix.lower() not in allowed_exts:
            new_name += old_ext

        if not is_subject_ref and (old_name == PROTECTED_REF_FILE or new_name == PROTECTED_REF_FILE):
            return jsonify({"error": f"Protected file '{PROTECTED_REF_FILE}' cannot be renamed or overwritten."}), 400

        old_path = upload_dir / old_name
        new_path = upload_dir / new_name
        if not old_path.exists():
            return jsonify({"error": "The file you are trying to rename does not exist."}), 404
        if new_path.exists():
            return jsonify({"error": f"A file named '{new_name}' already exists."}), 400

        old_path.rename(new_path)
        record_paper_trail(
            category="REFERENCE",
            action=f"{label_prefix} Renamed",
            details=f"Renamed {label_prefix} file from '{old_name}' to '{new_name}'",
            status="SUCCESS",
        )
        return jsonify({"success": True, "message": f"File renamed to '{new_name}'."})

    elif action_type == "delete":
        target_name = Path(request.form.get("delete_target", "")).name
        if not target_name:
            return jsonify({"error": "Please select a reference file to delete."}), 400
        if not is_subject_ref and target_name == PROTECTED_REF_FILE:
            return jsonify({"error": f"Protected file '{PROTECTED_REF_FILE}' cannot be deleted."}), 400
        target_path = (upload_dir / target_name).resolve()
        if not str(target_path).startswith(str(upload_dir.resolve())) or not target_path.exists():
            return jsonify({"error": "Reference file not found."}), 404
        target_path.unlink()
        record_paper_trail(
            category="REFERENCE",
            action=f"{label_prefix} Deleted",
            details=f"Deleted {label_prefix} file '{target_name}'",
            status="WARNING",
        )
        return jsonify({"success": True, "message": f"{label_prefix} file '{target_name}' deleted."})

    return jsonify({"error": "Invalid action."}), 400


# ------------------------------------------------------------------------------
# UNIFIED SYSTEM FILE MANAGER ENDPOINTS (RAW, PROCESSED, SUBJECT REF, ID REF)
# ------------------------------------------------------------------------------
def _get_file_manager_roots() -> Dict[str, Path]:
    return {
        "raw_sy": paths.SCHOOL_YEARS_PATH.resolve(),
        "subject_ref": paths.SUBJECT_REF_PATH.resolve(),
        "id_ref": paths.ID_NUMBER_PATH.resolve(),
        "processed": paths.PROCESSED_PATH.resolve(),
        "customer": (paths.RAW_PATH / "customer").resolve(),
    }


@app.route("/api/file_manager_list")
@login_required
def api_file_manager_list():
    roots = _get_file_manager_roots()
    category_labels = {
        "raw_sy": "Raw School Year",
        "subject_ref": "Subject Reference",
        "id_ref": "ID Reference CSV",
        "processed": "Processed Output",
        "customer": "Customer / Raw",
    }
    counts = {k: 0 for k in roots}
    items = []

    for cat_key, root_dir in roots.items():
        if not root_dir.exists():
            continue
        for fp in sorted(root_dir.rglob("*")):
            if not fp.is_file():
                continue
            if fp.name.endswith(".json") or fp.name.endswith(".db"):
                continue
            try:
                rel = str(fp.relative_to(root_dir)).replace("\\", "/")
                st = fp.stat()
                size_kb = round(st.st_size / 1024, 1)
                mtime_str = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
            except OSError:
                continue

            counts[cat_key] += 1
            is_protected = (cat_key == "id_ref" and fp.name == PROTECTED_REF_FILE)
            items.append(
                {
                    "category": cat_key,
                    "category_label": category_labels[cat_key],
                    "name": fp.name,
                    "rel_path": rel,
                    "size_kb": size_kb,
                    "modified": mtime_str,
                    "can_preview": fp.suffix.lower() in (".csv", ".xls", ".xlsx", ".xlsm"),
                    "protected": is_protected,
                }
            )

    counts["total"] = sum(counts.values())
    return jsonify({"counts": counts, "files": items})


@app.route("/api/file_manager_preview")
@login_required
def api_file_manager_preview():
    cat = (request.args.get("category") or "").strip()
    rel = (request.args.get("rel_path") or "").strip()
    roots = _get_file_manager_roots()
    root_dir = roots.get(cat)
    if not root_dir:
        return jsonify({"error": "Invalid file category."}), 400

    target = (root_dir / rel).resolve()
    if not str(target).startswith(str(root_dir)) or not target.exists() or not target.is_file():
        return jsonify({"error": "File not found."}), 404

    try:
        if target.suffix.lower() == ".csv":
            df = pd.read_csv(target, nrows=10)
        elif target.suffix.lower() in (".xls", ".xlsx", ".xlsm"):
            df = pd.read_excel(target, nrows=10)
        else:
            return jsonify({"error": "Preview is only supported for CSV and Excel files."}), 400
        df = df.fillna("")
        return jsonify(
            {
                "filename": target.name,
                "columns": [str(c) for c in df.columns],
                "rows": df.astype(str).values.tolist(),
            }
        )
    except Exception as e:
        return jsonify({"error": f"Could not preview file: {str(e)}"}), 500


@app.route("/download/file_manager")
@login_required
def download_file_manager_item():
    cat = (request.args.get("category") or "").strip()
    rel = (request.args.get("rel_path") or "").strip()
    roots = _get_file_manager_roots()
    root_dir = roots.get(cat)
    if not root_dir:
        return "Invalid category", 400

    target = (root_dir / rel).resolve()
    if not str(target).startswith(str(root_dir)) or not target.exists() or not target.is_file():
        return "File not found", 404

    record_paper_trail(
        category="DOWNLOAD",
        action="File Manager Download",
        details=f"Downloaded '{rel}' from {cat}",
        status="INFO",
    )
    return send_file(target, as_attachment=True, download_name=target.name)


@app.route("/api/file_manager_delete", methods=["POST"])
@login_required
def api_file_manager_delete():
    data = request.get_json(force=True)
    cat = (data.get("category") or "").strip()
    rel = (data.get("rel_path") or "").strip()
    roots = _get_file_manager_roots()
    root_dir = roots.get(cat)
    if not root_dir or not rel:
        return jsonify({"error": "Invalid category or file path."}), 400

    target = (root_dir / rel).resolve()
    if not str(target).startswith(str(root_dir)) or not target.exists() or not target.is_file():
        return jsonify({"error": "File not found."}), 404

    if cat == "id_ref" and target.name == PROTECTED_REF_FILE:
        return jsonify({"error": f"Protected file '{PROTECTED_REF_FILE}' cannot be deleted."}), 403

    try:
        parent_dir = target.parent
        target.unlink()
        if cat in ("raw_sy", "processed"):
            _prune_empty_school_year_parents(parent_dir, root_dir)
        record_paper_trail(
            category="UPLOAD" if cat == "raw_sy" else ("REFERENCE" if "ref" in cat else "SESSION"),
            action="File Manager Delete",
            details=f"Deleted '{rel}' from {cat}",
            status="WARNING",
        )
        return jsonify({"success": True, "message": f"Deleted '{target.name}'."})
    except Exception as e:
        return jsonify({"error": f"Failed to delete file: {str(e)}"}), 500


# ------------------------------------------------------------------------------
# SYSTEM PAPER TRAIL / AUDIT LOGS ROUTES (ADMIN ONLY)
# ------------------------------------------------------------------------------
def is_admin_user() -> bool:
    return session.get("last_name", "").strip().lower() == "ortega"


@app.route("/logs")
@login_required
def paper_trail_logs():
    if not is_admin_user():
        return redirect(url_for("dashboard"))
    counts = audit_repo.get_summary_counts()
    users = user_repo.get_all_users()
    return render_template(
        "logs.html",
        active_page="logs",
        counts=counts,
        users=users,
        is_admin=True,
    )


@app.route("/api/audit_logs")
@login_required
def api_audit_logs():
    if not is_admin_user():
        return jsonify({"error": "Admin access required."}), 403
    category = request.args.get("category", "ALL")
    actor = request.args.get("actor", "ALL")
    search = request.args.get("search", "")
    limit = min(int(request.args.get("limit", 300)), 1000)

    logs = audit_repo.get_logs(limit=limit, category=category, actor=actor, search=search)
    counts = audit_repo.get_summary_counts()
    return jsonify(
        {
            "counts": counts,
            "logs": [
                {
                    "id": entry.id,
                    "timestamp": entry.timestamp,
                    "actor_nickname": entry.actor_nickname,
                    "actor_full_name": entry.actor_full_name,
                    "category": entry.category,
                    "action": entry.action,
                    "details": entry.details,
                    "status": entry.status,
                    "ip_address": entry.ip_address,
                }
                for entry in logs
            ],
        }
    )


@app.route("/download/audit_logs_csv")
@login_required
def download_audit_logs_csv():
    if not is_admin_user():
        return redirect(url_for("dashboard"))
    logs = audit_repo.get_logs(limit=5000)
    rows = [
        {
            "Log ID": e.id,
            "Timestamp": e.timestamp,
            "User Nickname": e.actor_nickname,
            "Full Name": e.actor_full_name,
            "Category": e.category,
            "Action": e.action,
            "Details": e.details,
            "Status": e.status,
            "Client IP": e.ip_address,
        }
        for e in logs
    ]
    df = pd.DataFrame(rows)
    buf = io.BytesIO()
    df.to_csv(buf, index=False, encoding="utf-8-sig")
    buf.seek(0)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        buf,
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"SKWELA_Paper_Trail_Logs_{stamp}.csv",
    )


@app.route("/api/clear_audit_logs", methods=["POST"])
@login_required
def api_clear_audit_logs():
    if session.get("last_name", "").strip().lower() != "ortega":
        return jsonify({"error": "Only Admin Zino (Ohzen Ortega) can clear the system paper trail."}), 403
    deleted = audit_repo.clear_logs()
    record_paper_trail(
        category="SYSTEM",
        action="Paper Trail Cleared",
        details=f"Admin cleared {deleted} previous paper trail log entry/entries.",
        status="WARNING",
    )
    return jsonify({"success": True, "deleted": deleted})


# ------------------------------------------------------------------------------
# GITHUB AUTO-UPDATER ENDPOINTS (CHECK, CONFIRM & PULL, LINK REMOTE)
# ------------------------------------------------------------------------------
@app.route("/api/update_status")
@login_required
def api_update_status():
    try:
        force = request.args.get("force", "0") == "1"
        status = auto_updater.check_for_updates(fetch_remote=True) if force else auto_updater.get_cached_status()
        return jsonify(status)
    except Exception as e:
        return jsonify({"error": f"Update check error: {str(e)}", "update_available": False}), 200


@app.route("/api/apply_update", methods=["POST"])
@login_required
def api_apply_update():
    result = auto_updater.pull_and_apply_update()
    if result.get("success"):
        record_paper_trail(
            category="SYSTEM",
            action="GitHub Update Applied",
            details=f"Pulled and applied latest GitHub update ({result.get('new_commit') or 'latest'}).",
            status="SUCCESS",
        )
    else:
        record_paper_trail(
            category="SYSTEM",
            action="GitHub Update Failed",
            details=result.get("error", "Git pull failed."),
            status="ERROR",
        )
    return jsonify(result), (200 if result.get("success") else 400)


@app.route("/api/set_git_remote", methods=["POST"])
@login_required
def api_set_git_remote():
    if not is_admin_user():
        return jsonify({"error": "Only Admin Zino can configure the GitHub repository URL."}), 403
    data = request.get_json(force=True)
    remote_url = (data.get("remote_url") or "").strip()
    try:
        status = auto_updater.configure_remote(remote_url)
        record_paper_trail(
            category="SYSTEM",
            action="GitHub Remote Configured",
            details=f"Linked GitHub remote origin to '{remote_url}'",
            status="SUCCESS",
        )
        return jsonify({"success": True, "status": status})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

