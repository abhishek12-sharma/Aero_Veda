import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


PLAN_DEFINITIONS: dict[str, dict[str, Any]] = {
    "free": {
        "code": "free",
        "label": "Free Explorer",
        "price_inr": 0,
        "duration_months": 0,
        "premium": False,
        "description": "Basic plant search, image identification, and public herbal guidance.",
    },
    "plus_1m": {
        "code": "plus_1m",
        "label": "Herbal Plus",
        "price_inr": 199,
        "duration_months": 1,
        "premium": True,
        "description": "1 month of premium research tools, deeper disease matching, and member-only notes.",
    },
    "pro_2m": {
        "code": "pro_2m",
        "label": "Research Pro",
        "price_inr": 349,
        "duration_months": 2,
        "premium": True,
        "description": "2 months of faster research workflows with richer care-plan intelligence.",
    },
    "elite_6m": {
        "code": "elite_6m",
        "label": "Clinic Elite",
        "price_inr": 600,
        "duration_months": 6,
        "premium": True,
        "description": "6 months of the full premium workspace with the best long-term value.",
    },
}


class UserService:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.tokens: dict[str, dict[str, Any]] = {}
        self._init_db()

    def register_user(
        self,
        name: str,
        email: str,
        password: str,
        plan: str = "free",
    ) -> dict[str, Any]:
        normalized_email = email.strip().lower()
        password_hash = self._hash_password(password)
        normalized_plan = self._normalize_plan_code(plan)

        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            cursor = connection.cursor()
            existing = cursor.execute(
                "SELECT id FROM users WHERE email = ?",
                (normalized_email,),
            ).fetchone()
            if existing is not None:
                raise ValueError("An account with this email already exists.")

            user_count = cursor.execute("SELECT COUNT(*) AS count FROM users").fetchone()
            role = "admin" if int(user_count["count"]) == 0 else "user"
            created_at = self._timestamp()
            membership_fields = self._build_membership_fields(normalized_plan, created_at)

            cursor.execute(
                """
                INSERT INTO users (
                    name,
                    email,
                    password_hash,
                    plan,
                    role,
                    status,
                    created_at,
                    membership_started_at,
                    membership_ends_at
                )
                VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?)
                """,
                (
                    name.strip(),
                    normalized_email,
                    password_hash,
                    normalized_plan,
                    role,
                    created_at,
                    membership_fields["membership_started_at"],
                    membership_fields["membership_ends_at"],
                ),
            )
            connection.commit()
            user_id = cursor.lastrowid

        return self._issue_token(int(user_id))

    def login_user(self, email: str, password: str) -> dict[str, Any]:
        normalized_email = email.strip().lower()
        password_hash = self._hash_password(password)

        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            cursor = connection.cursor()
            row = cursor.execute(
                """
                SELECT
                    id,
                    name,
                    email,
                    plan,
                    role,
                    status,
                    created_at,
                    membership_started_at,
                    membership_ends_at
                FROM users
                WHERE email = ? AND password_hash = ?
                """,
                (normalized_email, password_hash),
            ).fetchone()

        if row is None:
            raise ValueError("Invalid email or password.")
        if row["status"] == "banned":
            raise ValueError("This account has been banned.")
        if self._is_expired(dict(row)):
            self._update_user_fields(
                int(row["id"]),
                {
                    "plan": "free",
                    "membership_started_at": "",
                    "membership_ends_at": "",
                },
            )

        return self._issue_token(int(row["id"]))

    def get_user_by_token(self, token: str) -> dict[str, Any] | None:
        session = self.tokens.get(token)
        if session is None:
            return None

        user = self._get_user_by_id(int(session["user_id"]))
        if user is None or user["status"] == "banned":
            self.tokens.pop(token, None)
            return None
        return user

    def logout(self, token: str) -> None:
        self.tokens.pop(token, None)

    def is_premium(self, token: str) -> bool:
        user = self.get_user_by_token(token)
        return bool(user and user["plan_details"]["premium"] and user["status"] == "active")

    def is_admin(self, token: str) -> bool:
        user = self.get_user_by_token(token)
        return bool(user and user["role"] == "admin")

    def upgrade_to_plan(self, token: str, plan: str) -> dict[str, Any]:
        user = self.get_user_by_token(token)
        if user is None:
            raise ValueError("Invalid session.")
        normalized_plan = self._normalize_plan_code(plan)
        plan_details = PLAN_DEFINITIONS[normalized_plan]
        if not plan_details["premium"]:
            raise ValueError("Select a premium membership plan.")
        if user["plan"] == normalized_plan and user["plan_details"]["premium"]:
            return user

        membership_fields = self._build_membership_fields(normalized_plan, self._timestamp())
        self._update_user_fields(
            user["id"],
            {
                "plan": normalized_plan,
                "membership_started_at": membership_fields["membership_started_at"],
                "membership_ends_at": membership_fields["membership_ends_at"],
            },
        )
        refreshed = self._get_user_by_id(user["id"])
        if refreshed is None:
            raise ValueError("User account could not be updated.")
        return refreshed

    def list_membership_plans(self) -> list[dict[str, Any]]:
        return [
            {
                **plan,
                "features": self._plan_features(plan["code"]),
            }
            for plan in PLAN_DEFINITIONS.values()
        ]

    def list_users(self) -> list[dict[str, Any]]:
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            cursor = connection.cursor()
            rows = cursor.execute(
                """
                SELECT
                    id,
                    name,
                    email,
                    plan,
                    role,
                    status,
                    created_at,
                    membership_started_at,
                    membership_ends_at
                FROM users
                ORDER BY id ASC
                """
            ).fetchall()
        return [self._serialize_row(row) for row in rows]

    def list_active_sessions(self) -> list[dict[str, Any]]:
        sessions: list[dict[str, Any]] = []
        for token, session in list(self.tokens.items()):
            user = self.get_user_by_token(token)
            if user is None:
                continue
            sessions.append(
                {
                    "token_preview": token[:10],
                    "user_id": user["id"],
                    "name": user["name"],
                    "email": user["email"],
                    "role": user["role"],
                    "plan": user["plan"],
                    "status": user["status"],
                    "logged_in_at": session["logged_in_at"],
                }
            )

        sessions.sort(key=lambda item: item["logged_in_at"], reverse=True)
        return sessions

    def set_user_status(self, actor_token: str, user_id: int, status: str) -> dict[str, Any]:
        actor = self.get_user_by_token(actor_token)
        if actor is None or actor["role"] != "admin":
            raise ValueError("Admin access required.")

        target = self._get_user_by_id(user_id)
        if target is None:
            raise ValueError("User not found.")
        if target["role"] == "admin" and status == "banned":
            raise ValueError("The admin account cannot be banned.")

        self._update_user_fields(user_id, {"status": status})
        if status == "banned":
            self._clear_user_sessions(user_id)

        refreshed = self._get_user_by_id(user_id)
        if refreshed is None:
            raise ValueError("User update failed.")
        return refreshed

    def update_user_access(
        self,
        actor_token: str,
        user_id: int,
        *,
        plan: str | None = None,
        role: str | None = None,
    ) -> dict[str, Any]:
        actor = self.get_user_by_token(actor_token)
        if actor is None or actor["role"] != "admin":
            raise ValueError("Admin access required.")

        target = self._get_user_by_id(user_id)
        if target is None:
            raise ValueError("User not found.")

        updates: dict[str, Any] = {}
        if plan is not None:
            normalized_plan = self._normalize_plan_code(plan)
            membership_fields = self._build_membership_fields(normalized_plan, self._timestamp())
            updates["plan"] = normalized_plan
            updates["membership_started_at"] = membership_fields["membership_started_at"]
            updates["membership_ends_at"] = membership_fields["membership_ends_at"]
        if role in {"user", "admin"}:
            updates["role"] = role

        if not updates:
            raise ValueError("No valid access changes were provided.")

        if target["id"] == actor["id"] and updates.get("role") == "user":
            raise ValueError("You cannot remove admin access from your own account.")

        self._update_user_fields(user_id, updates)
        refreshed = self._get_user_by_id(user_id)
        if refreshed is None:
            raise ValueError("User update failed.")
        return refreshed

    def _issue_token(self, user_id: int) -> dict[str, Any]:
        token = secrets.token_urlsafe(24)
        self.tokens[token] = {
            "user_id": user_id,
            "logged_in_at": self._timestamp(),
        }
        user = self._get_user_by_id(user_id)
        return {"token": token, "user": user}

    def _get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            cursor = connection.cursor()
            row = cursor.execute(
                """
                SELECT
                    id,
                    name,
                    email,
                    plan,
                    role,
                    status,
                    created_at,
                    membership_started_at,
                    membership_ends_at
                FROM users
                WHERE id = ?
                """,
                (user_id,),
            ).fetchone()

        if row is None:
            return None

        return self._serialize_row(row)

    def _update_user_fields(self, user_id: int, updates: dict[str, Any]) -> None:
        assignments = ", ".join(f"{field} = ?" for field in updates)
        values = list(updates.values()) + [user_id]
        with sqlite3.connect(self.db_path) as connection:
            cursor = connection.cursor()
            cursor.execute(f"UPDATE users SET {assignments} WHERE id = ?", values)
            connection.commit()

    def _clear_user_sessions(self, user_id: int) -> None:
        for token, session in list(self.tokens.items()):
            if int(session["user_id"]) == user_id:
                self.tokens.pop(token, None)

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    plan TEXT NOT NULL DEFAULT 'free',
                    role TEXT NOT NULL DEFAULT 'user',
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL DEFAULT '',
                    membership_started_at TEXT NOT NULL DEFAULT '',
                    membership_ends_at TEXT NOT NULL DEFAULT ''
                )
                """
            )

            columns = {
                row[1]
                for row in cursor.execute("PRAGMA table_info(users)").fetchall()
            }
            if "role" not in columns:
                cursor.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
            if "status" not in columns:
                cursor.execute("ALTER TABLE users ADD COLUMN status TEXT NOT NULL DEFAULT 'active'")
            if "created_at" not in columns:
                cursor.execute("ALTER TABLE users ADD COLUMN created_at TEXT NOT NULL DEFAULT ''")
            if "membership_started_at" not in columns:
                cursor.execute("ALTER TABLE users ADD COLUMN membership_started_at TEXT NOT NULL DEFAULT ''")
            if "membership_ends_at" not in columns:
                cursor.execute("ALTER TABLE users ADD COLUMN membership_ends_at TEXT NOT NULL DEFAULT ''")

            cursor.execute("UPDATE users SET plan = 'plus_1m' WHERE plan = 'premium'")

            admin_exists = cursor.execute(
                "SELECT id FROM users WHERE role = 'admin' LIMIT 1"
            ).fetchone()
            if admin_exists is None:
                first_user = cursor.execute(
                    "SELECT id FROM users ORDER BY id ASC LIMIT 1"
                ).fetchone()
                if first_user is not None:
                    cursor.execute(
                        "UPDATE users SET role = 'admin' WHERE id = ?",
                        (int(first_user[0]),),
                    )

            cursor.execute(
                "UPDATE users SET created_at = ? WHERE created_at = ''",
                (self._timestamp(),),
            )

            rows = cursor.execute(
                """
                SELECT id, plan, created_at, membership_started_at, membership_ends_at
                FROM users
                """
            ).fetchall()
            for row in rows:
                row_id, plan_code, created_at, started_at, ends_at = row
                normalized_plan = self._normalize_plan_code(plan_code)
                updates: dict[str, Any] = {}
                if plan_code != normalized_plan:
                    updates["plan"] = normalized_plan
                if not started_at and normalized_plan != "free":
                    membership_fields = self._build_membership_fields(normalized_plan, created_at or self._timestamp())
                    updates["membership_started_at"] = membership_fields["membership_started_at"]
                    updates["membership_ends_at"] = membership_fields["membership_ends_at"]
                if normalized_plan == "free" and (started_at or ends_at):
                    updates["membership_started_at"] = ""
                    updates["membership_ends_at"] = ""
                if updates:
                    assignments = ", ".join(f"{field} = ?" for field in updates)
                    values = list(updates.values()) + [row_id]
                    cursor.execute(f"UPDATE users SET {assignments} WHERE id = ?", values)
            connection.commit()

    @staticmethod
    def _hash_password(password: str) -> str:
        return hashlib.sha256(password.encode("utf-8")).hexdigest()

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _serialize_row(row: sqlite3.Row) -> dict[str, Any]:
        plan_code = row["plan"] if row["plan"] in PLAN_DEFINITIONS else "free"
        plan_details = PLAN_DEFINITIONS[plan_code]
        return {
            "id": int(row["id"]),
            "name": row["name"],
            "email": row["email"],
            "plan": plan_code,
            "plan_details": {
                **plan_details,
                "features": UserService._plan_features(plan_code),
            },
            "role": row["role"],
            "status": row["status"],
            "created_at": row["created_at"],
            "membership_started_at": row["membership_started_at"],
            "membership_ends_at": row["membership_ends_at"],
        }

    @staticmethod
    def _normalize_plan_code(plan: str | None) -> str:
        if not plan:
            return "free"
        normalized = plan.strip().lower()
        if normalized in {"premium", "plus", "plus_1m"}:
            return "plus_1m"
        if normalized in PLAN_DEFINITIONS:
            return normalized
        return "free"

    @staticmethod
    def _build_membership_fields(plan_code: str, anchor_timestamp: str) -> dict[str, str]:
        plan = PLAN_DEFINITIONS[plan_code]
        if not plan["premium"]:
            return {"membership_started_at": "", "membership_ends_at": ""}

        started_at = anchor_timestamp or UserService._timestamp()
        started = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        ends = started + timedelta(days=30 * int(plan["duration_months"]))
        return {
            "membership_started_at": started.isoformat(),
            "membership_ends_at": ends.isoformat(),
        }

    @staticmethod
    def _is_expired(row: dict[str, Any]) -> bool:
        plan_code = UserService._normalize_plan_code(row.get("plan"))
        if not PLAN_DEFINITIONS[plan_code]["premium"]:
            return False
        ends_at = row.get("membership_ends_at") or ""
        if not ends_at:
            return False
        end_time = datetime.fromisoformat(ends_at.replace("Z", "+00:00"))
        return end_time <= datetime.now(timezone.utc)

    @staticmethod
    def _plan_features(plan_code: str) -> list[str]:
        base_features = {
            "free": [
                "Plant search and local-name lookup",
                "Health-problem search",
                "Basic live image identification",
            ],
            "plus_1m": [
                "AI treatment timeline",
                "Contraindication radar",
                "Deeper disease matching",
            ],
            "pro_2m": [
                "Everything in Herbal Plus",
                "Plant pairing intelligence",
                "Member-only preparation notes",
            ],
            "elite_6m": [
                "Everything in Research Pro",
                "Long-term regimen workspace",
                "Best-value 6 month access",
            ],
        }
        return base_features[plan_code]
