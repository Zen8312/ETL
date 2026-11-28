# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import hashlib
import hmac
import sqlite3
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from backend.config.paths import PathConfig


@dataclass
class User:
    """Domain Model representing an authenticated SKWELA user."""
    nickname: str
    first_name: str
    last_name: str
    school: str
    course: str
    motto: str = ""
    status_emoji: str = "🔥"
    status_animation: str = "samurai"

    @property
    def username(self) -> str:
        return self.nickname.strip().lower()

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def to_session_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["username"] = self.username
        return data


class UserRepository:
    """
    Pure-Python SQLite-backed User Credential Model & Repository.
    NOTE: Admin (Zino / Ohzen Ortega) credentials are cryptographically hashed (SHA-256)
    and embedded strictly in the backend — never stored in the SQLite database.
    """

    _ADMIN_SALT: str = "SKWELA_ZINO_ADMIN_SALT_2026:"
    # Salted SHA-256 digests for Admin login ("zen", "8312" PIN, and "zino")
    _ADMIN_CREDENTIAL_HASHES = (
        "8878b81f38f67558cea33e8b1f5ff8ff7f811eb0a58b36d5290697d1e9436d7e",
        "46a9d5e4ebe48dca07cf7db16a67312302c72904efeac16e5d2d00af38a9c26b",
        "2fbc9ac8bff52f3aca675de7d36085004968eb0b56978f7238f636a4a8b26976",
    )

    _ADMIN_PROFILE: User = User(
        first_name="Ohzen Kempt",
        last_name="Ortega",
        school="CRMC",
        course="BSIT",
        nickname="Zen",
        motto="LABAAAAAN! WAA KA!",
        status_emoji="🔥",
        status_animation="samurai",
    )

    DEFAULT_USERS: List[User] = [
        User(
            first_name="Ken",
            last_name="Noynay",
            school="CRMC",
            course="BSIT",
            nickname="Ken",
            motto="",
        ),
        User(
            first_name="Angela",
            last_name="Lepiten",
            school="CRMC",
            course="BSIT",
            nickname="Angela",
            motto="",
        ),
        User(
            first_name="Rendyll Ryan",
            last_name="Cabardo",
            school="CRMC",
            course="BSIT",
            nickname="Rendyll",
            motto="",
        ),
        User(
            first_name="John Loyd",
            last_name="Codilla",
            school="CRMC",
            course="BSIT",
            nickname="Loyd",
            motto="",
        ),
    ]

    @classmethod
    def _hash_credential(cls, raw_value: str) -> str:
        clean = (raw_value or "").strip().lower()
        return hashlib.sha256((cls._ADMIN_SALT + clean).encode("utf-8")).hexdigest()

    @classmethod
    def is_admin_credential(cls, raw_value: str) -> bool:
        """Constant-time verification against embedded Admin SHA-256 credential hashes."""
        if not raw_value or not raw_value.strip():
            return False
        digest = cls._hash_credential(raw_value)
        if any(hmac.compare_digest(digest, h) for h in cls._ADMIN_CREDENTIAL_HASHES):
            return True
        active_admin_hash = cls._hash_credential(cls._ADMIN_PROFILE.nickname)
        return hmac.compare_digest(digest, active_admin_hash)

    def __init__(self, db_path: Optional[Path] = None):
        paths = PathConfig()
        auth_dir = paths.RAW_PATH / "auth"
        auth_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path or (auth_dir / "users.db")
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    nickname TEXT NOT NULL,
                    first_name TEXT NOT NULL,
                    last_name TEXT NOT NULL,
                    school TEXT NOT NULL,
                    course TEXT NOT NULL,
                    motto TEXT DEFAULT '',
                    status_emoji TEXT DEFAULT '🔥'
                )
                """
            )
            # Ensure status_emoji and status_animation columns exist on older databases
            cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
            if "status_emoji" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN status_emoji TEXT DEFAULT '🔥'")
            if "status_animation" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN status_animation TEXT DEFAULT 'samurai'")
            # Remove deprecated user accounts that are no longer in DEFAULT_USERS
            allowed_names = {(u.first_name.lower(), u.last_name.lower()) for u in self.DEFAULT_USERS}
            existing_rows = conn.execute("SELECT id, username, first_name, last_name FROM users").fetchall()
            for row in existing_rows:
                key = (row["first_name"].strip().lower(), row["last_name"].strip().lower())
                if key not in allowed_names:
                    conn.execute("DELETE FROM users WHERE id = ?", (row["id"],))
                elif key == ("angela", "lepiten") and row["username"] == "gela":
                    # Migrate legacy default 'Gela' nickname to 'Angela'
                    conn.execute(
                        "UPDATE users SET username = ?, nickname = ? WHERE id = ?",
                        ("angela", "Angela", row["id"]),
                    )

            # Seed any missing default users without overwriting custom nickname changes
            for u in self.DEFAULT_USERS:
                found = conn.execute(
                    "SELECT id FROM users WHERE LOWER(first_name) = ? AND LOWER(last_name) = ?",
                    (u.first_name.lower(), u.last_name.lower()),
                ).fetchone()
                if not found:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO users (username, nickname, first_name, last_name, school, course, motto)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (u.username, u.nickname, u.first_name, u.last_name, u.school, u.course, u.motto),
                    )
            conn.commit()

    def authenticate(self, nickname: str) -> Optional[User]:
        """Authenticate a user by nickname or Admin PIN (case-insensitive) and return a User model instance."""
        if not nickname or not nickname.strip():
            return None

        # 1. Check backend-embedded hashed Admin credentials ("Zen" or "8312" PIN)
        if self.is_admin_credential(nickname):
            return User(**asdict(self._ADMIN_PROFILE))

        # 2. Check regular users in SQLite database
        clean_username = nickname.strip().lower()
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT nickname, first_name, last_name, school, course, motto, status_emoji, status_animation FROM users WHERE username = ?",
                (clean_username,),
            ).fetchone()
            if row:
                return User(
                    nickname=row["nickname"],
                    first_name=row["first_name"],
                    last_name=row["last_name"],
                    school=row["school"],
                    course=row["course"],
                    motto=row["motto"] or "",
                    status_emoji=row["status_emoji"] or "🔥",
                    status_animation=row["status_animation"] or "samurai",
                )
        return None

    def update_nickname(self, current_nickname: str, new_nickname: str) -> User:
        """
        Update the nickname of an existing registered user.
        Only users who already have valid credentials can update their nickname.
        """
        if not current_nickname or not current_nickname.strip():
            raise ValueError("Current nickname is required.")
        if not new_nickname or not new_nickname.strip():
            raise ValueError("New nickname cannot be empty.")

        clean_current = current_nickname.strip().lower()
        clean_new_nick = new_nickname.strip()
        clean_new_user = clean_new_nick.lower()

        if len(clean_new_nick) < 2 or len(clean_new_nick) > 24:
            raise ValueError("New nickname must be between 2 and 24 characters.")

        # Handle embedded Admin nickname update in memory (never written to DB)
        if self.is_admin_credential(current_nickname):
            with self._get_connection() as conn:
                conflict = conn.execute("SELECT id FROM users WHERE username = ?", (clean_new_user,)).fetchone()
                if conflict:
                    raise ValueError(f"Nickname '{clean_new_nick}' is already taken by another user.")
            self._ADMIN_PROFILE.nickname = clean_new_nick
            return User(**asdict(self._ADMIN_PROFILE))

        if self.is_admin_credential(clean_new_nick):
            raise ValueError(f"Nickname '{clean_new_nick}' is reserved for the System Administrator.")

        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT id, username, nickname, first_name, last_name, school, course, motto, status_emoji, status_animation FROM users WHERE username = ?",
                (clean_current,),
            ).fetchone()

            if not row:
                raise ValueError("Current nickname not found. Only existing users with valid credentials can update their nickname.")

            # Check if another user already has the target nickname
            conflict = conn.execute(
                "SELECT id FROM users WHERE username = ? AND id != ?",
                (clean_new_user, row["id"]),
            ).fetchone()
            if conflict:
                raise ValueError(f"Nickname '{clean_new_nick}' is already taken by another user.")

            conn.execute(
                "UPDATE users SET username = ?, nickname = ? WHERE id = ?",
                (clean_new_user, clean_new_nick, row["id"]),
            )
            conn.commit()

            return User(
                nickname=clean_new_nick,
                first_name=row["first_name"],
                last_name=row["last_name"],
                school=row["school"],
                course=row["course"],
                motto=row["motto"] or "",
                status_emoji=row["status_emoji"] or "🔥",
                status_animation=row["status_animation"] or "samurai",
            )

    def update_profile(
        self,
        current_nickname: str,
        new_nickname: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        course: Optional[str] = None,
        school: Optional[str] = None,
        motto: Optional[str] = None,
        status_emoji: Optional[str] = None,
        status_animation: Optional[str] = None,
    ) -> User:
        """Update an existing user's profile fields (nickname, name, course, school, motto, status_emoji, status_animation)."""
        if not current_nickname or not current_nickname.strip():
            raise ValueError("Current nickname is required.")
        if not new_nickname or not new_nickname.strip():
            raise ValueError("Nickname cannot be empty.")

        clean_current = current_nickname.strip().lower()
        clean_new_nick = new_nickname.strip()
        clean_new_user = clean_new_nick.lower()

        if len(clean_new_nick) < 2 or len(clean_new_nick) > 24:
            raise ValueError("Nickname must be between 2 and 24 characters.")

        allowed_anims = {"samurai", "shimmer", "ember", "cyber", "float", "none"}

        # Handle embedded Admin profile update in memory (never written to DB)
        if self.is_admin_credential(current_nickname):
            with self._get_connection() as conn:
                conflict = conn.execute("SELECT id FROM users WHERE username = ?", (clean_new_user,)).fetchone()
                if conflict:
                    raise ValueError(f"Nickname '{clean_new_nick}' is already taken by another user.")

            self._ADMIN_PROFILE.nickname = clean_new_nick
            if first_name and first_name.strip():
                self._ADMIN_PROFILE.first_name = first_name.strip()
            if last_name and last_name.strip():
                self._ADMIN_PROFILE.last_name = last_name.strip()
            if course and course.strip():
                self._ADMIN_PROFILE.course = course.strip()
            if school and school.strip():
                self._ADMIN_PROFILE.school = school.strip()
            if motto is not None:
                self._ADMIN_PROFILE.motto = motto.strip()
            if status_emoji and status_emoji.strip():
                self._ADMIN_PROFILE.status_emoji = status_emoji.strip()
            raw_anim = (status_animation or "").strip().lower()
            if raw_anim in allowed_anims:
                self._ADMIN_PROFILE.status_animation = raw_anim
            return User(**asdict(self._ADMIN_PROFILE))

        if self.is_admin_credential(clean_new_nick):
            raise ValueError(f"Nickname '{clean_new_nick}' is reserved for the System Administrator.")

        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT id, username, nickname, first_name, last_name, school, course, motto, status_emoji, status_animation FROM users WHERE username = ?",
                (clean_current,),
            ).fetchone()

            if not row:
                raise ValueError("User account not found.")

            conflict = conn.execute(
                "SELECT id FROM users WHERE username = ? AND id != ?",
                (clean_new_user, row["id"]),
            ).fetchone()
            if conflict:
                raise ValueError(f"Nickname '{clean_new_nick}' is already taken by another user.")

            final_first = (first_name.strip() if first_name is not None and first_name.strip() else row["first_name"])
            final_last = (last_name.strip() if last_name is not None and last_name.strip() else row["last_name"])
            final_course = (course.strip() if course is not None and course.strip() else row["course"])
            final_school = (school.strip() if school is not None and school.strip() else row["school"])
            final_motto = (motto.strip() if motto is not None else (row["motto"] or ""))
            final_emoji = (status_emoji.strip() if status_emoji is not None and status_emoji.strip() else (row["status_emoji"] or "🔥"))
            raw_anim = (status_animation or "").strip().lower()
            final_anim = raw_anim if raw_anim in allowed_anims else (row["status_animation"] or "samurai")

            conn.execute(
                """
                UPDATE users
                SET username = ?, nickname = ?, first_name = ?, last_name = ?,
                    course = ?, school = ?, motto = ?, status_emoji = ?, status_animation = ?
                WHERE id = ?
                """,
                (
                    clean_new_user,
                    clean_new_nick,
                    final_first,
                    final_last,
                    final_course,
                    final_school,
                    final_motto,
                    final_emoji,
                    final_anim,
                    row["id"],
                ),
            )
            conn.commit()

            return User(
                nickname=clean_new_nick,
                first_name=final_first,
                last_name=final_last,
                school=final_school,
                course=final_course,
                motto=final_motto,
                status_emoji=final_emoji,
                status_animation=final_anim,
            )

    def get_all_users(self) -> List[User]:
        """Return all registered users as User model objects."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT nickname, first_name, last_name, school, course, motto FROM users ORDER BY id ASC"
            ).fetchall()
            return [
                User(
                    nickname=r["nickname"],
                    first_name=r["first_name"],
                    last_name=r["last_name"],
                    school=r["school"],
                    course=r["course"],
                    motto=r["motto"] or "",
                )
                for r in rows
            ]

    def upsert_user(self, user: User) -> User:
        """Create or update a user record in the SQLite model store."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO users (username, nickname, first_name, last_name, school, course, motto)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(username) DO UPDATE SET
                    nickname = excluded.nickname,
                    first_name = excluded.first_name,
                    last_name = excluded.last_name,
                    school = excluded.school,
                    course = excluded.course,
                    motto = excluded.motto
                """,
                (
                    user.username,
                    user.nickname.strip(),
                    user.first_name.strip(),
                    user.last_name.strip(),
                    user.school.strip(),
                    user.course.strip(),
                    user.motto.strip(),
                ),
            )
            conn.commit()
        return user


@dataclass
class AuditLogEntry:
    """Domain Model representing a single System Paper Trail / Audit Log record."""
    id: int
    timestamp: str
    actor_nickname: str
    actor_full_name: str
    category: str
    action: str
    details: str
    status: str
    ip_address: str


class AuditLogRepository:
    """SQLite-backed System Paper Trail & Audit Log Repository."""

    def __init__(self, db_path: Optional[Path] = None):
        paths = PathConfig()
        auth_dir = paths.RAW_PATH / "auth"
        auth_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path or (auth_dir / "users.db")
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor_nickname TEXT NOT NULL,
                    actor_full_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'SUCCESS',
                    ip_address TEXT NOT NULL DEFAULT '127.0.0.1'
                )
                """
            )
            conn.commit()

    def log_event(
        self,
        actor_nickname: str,
        actor_full_name: str,
        category: str,
        action: str,
        details: str,
        status: str = "SUCCESS",
        ip_address: str = "127.0.0.1",
    ) -> None:
        """Record an immutable paper trail event in SQLite."""
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (
                    timestamp, actor_nickname, actor_full_name,
                    category, action, details, status, ip_address
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    (actor_nickname or "System").strip(),
                    (actor_full_name or "System").strip(),
                    (category or "SYSTEM").strip().upper(),
                    (action or "Action").strip(),
                    (details or "").strip(),
                    (status or "SUCCESS").strip().upper(),
                    (ip_address or "127.0.0.1").strip(),
                ),
            )
            conn.commit()

    def get_logs(
        self,
        limit: int = 300,
        category: Optional[str] = None,
        actor: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[AuditLogEntry]:
        """Fetch paper trail logs ordered newest-first with optional filters."""
        query = """
            SELECT id, timestamp, actor_nickname, actor_full_name,
                   category, action, details, status, ip_address
            FROM audit_logs
            WHERE 1=1
        """
        params: List[Any] = []

        if category and category.upper() != "ALL":
            query += " AND UPPER(category) = ?"
            params.append(category.strip().upper())

        if actor and actor.upper() != "ALL":
            query += " AND (LOWER(actor_nickname) = ? OR LOWER(actor_full_name) = ?)"
            params.extend([actor.strip().lower(), actor.strip().lower()])

        if search and search.strip():
            like_q = f"%{search.strip().lower()}%"
            query += """
                AND (
                    LOWER(actor_nickname) LIKE ?
                    OR LOWER(actor_full_name) LIKE ?
                    OR LOWER(category) LIKE ?
                    OR LOWER(action) LIKE ?
                    OR LOWER(details) LIKE ?
                    OR LOWER(ip_address) LIKE ?
                )
            """
            params.extend([like_q] * 6)

        query += " ORDER BY id DESC LIMIT ?"
        params.append(int(limit))

        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [
                AuditLogEntry(
                    id=r["id"],
                    timestamp=r["timestamp"],
                    actor_nickname=r["actor_nickname"],
                    actor_full_name=r["actor_full_name"],
                    category=r["category"],
                    action=r["action"],
                    details=r["details"],
                    status=r["status"],
                    ip_address=r["ip_address"],
                )
                for r in rows
            ]

    def get_summary_counts(self) -> Dict[str, int]:
        """Return quick summary statistics across the paper trail."""
        with self._get_connection() as conn:
            total = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
            etl_count = conn.execute("SELECT COUNT(*) FROM audit_logs WHERE category = 'ETL'").fetchone()[0]
            upload_count = conn.execute(
                "SELECT COUNT(*) FROM audit_logs WHERE category IN ('UPLOAD', 'REFERENCE')"
            ).fetchone()[0]
            users_count = conn.execute(
                "SELECT COUNT(DISTINCT LOWER(actor_full_name)) FROM audit_logs WHERE LOWER(actor_nickname) != 'unknown'"
            ).fetchone()[0]
            return {
                "total": total,
                "etl_count": etl_count,
                "upload_count": upload_count,
                "users_count": users_count,
            }

    def clear_logs(self) -> int:
        """Clear all audit logs and return number of deleted entries."""
        with self._get_connection() as conn:
            cur = conn.execute("DELETE FROM audit_logs")
            conn.commit()
            return cur.rowcount
