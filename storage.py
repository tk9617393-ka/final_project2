"""SQLite 持久化層：提供使用者、物品、認領與處理紀錄的存取函式。"""

import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Type, TypeVar

from pydantic import BaseModel

from models import (
    ActionLogCreate,
    ActionLogRecord,
    ClaimAttemptRecord,
    ClaimCreate,
    ClaimRecord,
    ClaimStatus,
    ItemCategory,
    ItemInsert,
    ItemRecord,
    ItemStatus,
    ItemUpdate,
    UserRecord,
    UserRole,
)
from service import HMAC_ANSWER_PREFIX, hash_answer

DATABASE_PATH = Path(
    os.environ.get(
        "LOST_FOUND_DB_PATH",
        str(Path(__file__).with_name("lost_found.db")),
    )
)
# 僅供本機展示的預設帳密；實際環境應由部署者建立帳號並更換密碼。
DEMO_CREDENTIALS = {
    "admin": {"username": "admin", "password": "12345678"},
    "a501": {"username": "a501", "password": "12345678"},
    "b302": {"username": "b302", "password": "12345678"},
}
_PASSWORD_ITERATIONS = 310_000
T = TypeVar("T", bound=BaseModel)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_password(password: str, salt: Optional[bytes] = None) -> str:
    """以每筆帳號獨立的 salt 雜湊密碼，不在資料庫存明文。"""
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS
    )
    return f"pbkdf2_sha256${_PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    """驗證登入密碼，使用常數時間比較。"""
    try:
        algorithm, iterations, salt_hex, digest_hex = password_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
        return secrets.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _hash_document_answer(category: str, answer: Optional[str]) -> Optional[str]:
    if category == ItemCategory.DOCUMENT.value and answer:
        if not answer.startswith(HMAC_ANSWER_PREFIX):
            return hash_answer(answer)
    return answer


def init_db() -> None:
    """建立 SQLite 資料表與索引；全新資料庫時寫入預設帳號與示範資料。"""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(DATABASE_PATH), timeout=10) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                display_name TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('resident', 'admin')),
                created_at TEXT NOT NULL,
                unit TEXT
            );
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL CHECK (category IN ('document', 'valuable', 'misc')),
                description TEXT NOT NULL,
                location TEXT NOT NULL,
                reporter_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                verification_question TEXT,
                verification_answer TEXT,
                status TEXT NOT NULL CHECK (
                    status IN (
                        'stored', 'pending_review', 'pending_pickup', 'locked',
                        'claimed', 'closed'
                    )
                ),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                found_date TEXT NOT NULL,
                wrong_count INTEGER NOT NULL DEFAULT 0 CHECK (wrong_count >= 0),
                image_url TEXT
            );
            CREATE TABLE IF NOT EXISTS claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                claimant_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                note TEXT,
                verification_answer TEXT,
                status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected')),
                created_at TEXT NOT NULL,
                reviewed_at TEXT
            );
            CREATE TABLE IF NOT EXISTS claim_attempts (
                item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
                claimant_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                wrong_count INTEGER NOT NULL DEFAULT 0 CHECK (wrong_count >= 0),
                locked_at TEXT,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (item_id, claimant_id)
            );
            CREATE TABLE IF NOT EXISTS action_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                item_id INTEGER REFERENCES items(id) ON DELETE SET NULL,
                action TEXT NOT NULL,
                detail TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_items_status ON items(status);
            CREATE INDEX IF NOT EXISTS ix_items_category ON items(category);
            CREATE INDEX IF NOT EXISTS ix_claims_item_id ON claims(item_id);
            CREATE INDEX IF NOT EXISTS ix_claim_attempts_claimant_id
                ON claim_attempts(claimant_id);
            """
        )

        if connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            now = _now()
            demo_users = [
                ("admin", "系統管理員", UserRole.ADMIN.value, None),
                ("a501", "A501 住戶", UserRole.RESIDENT.value, "A501"),
                ("b302", "B302 住戶", UserRole.RESIDENT.value, "B302"),
            ]
            for username, display_name, role, unit in demo_users:
                connection.execute(
                    """
                    INSERT INTO users (
                        username, password_hash, display_name, role, created_at, unit
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        username,
                        _hash_password(DEMO_CREDENTIALS[username]["password"]),
                        display_name,
                        role,
                        now,
                        unit,
                    ),
                )

        if connection.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0:
            a501_id = connection.execute(
                "SELECT id FROM users WHERE username = 'a501'"
            ).fetchone()[0]
            b302_id = connection.execute(
                "SELECT id FROM users WHERE username = 'b302'"
            ).fetchone()[0]
            _seed_items(connection, a501_id, b302_id)
            locked_item_id = connection.execute(
                "SELECT id FROM items WHERE name = ? AND category = ?",
                ("健保卡", ItemCategory.DOCUMENT.value),
            ).fetchone()[0]
            locked_at = _now()
            connection.execute(
                """
                INSERT INTO claim_attempts (
                    item_id, claimant_id, wrong_count, locked_at, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (locked_item_id, a501_id, 3, locked_at, locked_at),
            )


def _seed_items(
    connection: sqlite3.Connection, a501_id: int, b302_id: int
) -> None:
    """放入涵蓋三種分類及多種狀態的展示資料，並補上對應的示範認領紀錄。"""
    today = date.today()
    now = _now()
    # (名稱, 分類, 描述, 地點, 驗證問題, 驗證答案, 狀態, 拾獲幾天前, 錯次, 認領者, 認領狀態, 認領備註)
    examples = [
        ("黑色摺疊傘", "misc", "黑色三折傘，傘柄有小貼紙。", "一樓大廳", "傘柄貼紙是什麼顏色？", "藍色", "stored", 1, 0, None, None, None),
        ("透明長傘", "misc", "透明直傘，白色握把。", "B1 停車場", None, None, "stored", 2, 0, None, None, None),
        ("悠遊卡", "document", "藍色卡套內有一張悠遊卡。", "電梯旁信箱區", "卡片末四碼？", "1234", "stored", 3, 0, None, None, None),
        ("學生證", "document", "校名為範例大學，卡片置於透明套內。", "社區交誼廳", "學號末四碼？", "9012", "pending_review", 5, 0, b302_id, "pending", f"遺失日：{(today - timedelta(days=6)).isoformat()}"),
        ("銀色鑰匙圈", "valuable", "附有兩把鑰匙及圓形金屬吊飾。", "管理室前", None, None, "stored", 4, 0, None, None, None),
        ("兒童水壺", "misc", "黃色水壺，側邊有姓名貼紙。", "遊戲室", "水壺的主要顏色？", "黃色", "pending_review", 8, 0, a501_id, "pending", f"遺失日：{(today - timedelta(days=9)).isoformat()}"),
        ("健保卡", "document", "健保卡一張，無保護套。", "健身房", "卡號末四碼？", "3456", "stored", 12, 0, None, None, None),
        ("深藍色雨衣", "misc", "成人尺寸，收納在透明袋中。", "A 棟一樓", None, None, "stored", 14, 0, None, None, None),
        ("眼鏡", "valuable", "黑色細框眼鏡，放在硬殼眼鏡盒內。", "閱覽室", "眼鏡盒內側有什麼字？", "ABC", "claimed", 18, 0, b302_id, "approved", f"遺失日：{(today - timedelta(days=19)).isoformat()}；特徵：盒內印有 ABC"),
        ("卡片套", "document", "棕色皮革卡片套，內有數張卡片。", "垃圾分類室外", "卡片末四碼？", "5678", "closed", 20, 0, None, None, None),
    ]
    for (
        name, category, description, location, question, answer,
        status, days_ago, wrong_count, claimant_id, claim_status, claim_note,
    ) in examples:
        cursor = connection.execute(
            """
            INSERT INTO items (
                name, category, description, location, reporter_id,
                verification_question, verification_answer, status, created_at,
                updated_at, found_date, wrong_count, image_url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                name,
                category,
                description,
                location,
                a501_id,
                question,
                _hash_document_answer(category, answer),
                status,
                now,
                now,
                (today - timedelta(days=days_ago)).isoformat(),
                wrong_count,
            ),
        )
        if claimant_id is not None and claim_status is not None:
            connection.execute(
                """
                INSERT INTO claims (
                    item_id, claimant_id, note, verification_answer, status, created_at, reviewed_at
                ) VALUES (?, ?, ?, NULL, ?, ?, ?)
                """,
                (
                    cursor.lastrowid,
                    claimant_id,
                    claim_note,
                    claim_status,
                    now,
                    now if claim_status != ClaimStatus.PENDING.value else None,
                ),
            )


@contextmanager
def _connection() -> Generator[sqlite3.Connection, None, None]:
    connection = sqlite3.connect(str(DATABASE_PATH), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _model_dict(model: BaseModel, exclude_unset: bool = False) -> Dict[str, Any]:
    """轉成 SQLite 可存的字典，並將 Enum / date 轉成字串。"""
    data = model.model_dump(exclude_unset=exclude_unset)
    return {
        key: (
            value.value
            if hasattr(value, "value")
            else value.isoformat()
            if isinstance(value, date)
            else value
        )
        for key, value in data.items()
    }


def _record(model: Type[T], row: Optional[sqlite3.Row]) -> Optional[T]:
    return None if row is None else model(**dict(row))


def _validate(model: Type[T], value: Any) -> T:
    return value if isinstance(value, model) else model(**value)


def get_user(user_id: int) -> Optional[UserRecord]:
    with _connection() as connection:
        row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _record(UserRecord, row)


def get_user_by_username(username: str) -> Optional[UserRecord]:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
    return _record(UserRecord, row)


def list_items(
    category: Optional[ItemCategory] = None,
    status: Optional[ItemStatus] = None,
    include_closed: bool = True,
) -> List[ItemRecord]:
    clauses: List[str] = []
    values: List[Any] = []
    if category is not None:
        clauses.append("category = ?")
        values.append(category.value if isinstance(category, ItemCategory) else category)
    if status is not None:
        clauses.append("status = ?")
        values.append(status.value if isinstance(status, ItemStatus) else status)
    if not include_closed:
        clauses.append("status != ?")
        values.append(ItemStatus.CLOSED.value)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with _connection() as connection:
        rows = connection.execute("SELECT * FROM items" + where, values).fetchall()
    items = [_record(ItemRecord, row) for row in rows]
    return sorted(items, key=lambda item: item.created_at, reverse=True)


def get_item(item_id: int) -> Optional[ItemRecord]:
    """取回供 service.py 使用的內部資料，包含不可公開的驗證答案。"""
    with _connection() as connection:
        row = connection.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return _record(ItemRecord, row)


def create_item(item: ItemInsert) -> ItemRecord:
    item = _validate(ItemInsert, item)
    data = _model_dict(item)
    data["verification_answer"] = _hash_document_answer(
        data["category"], data["verification_answer"]
    )
    now = _now()
    data["created_at"] = now
    data["updated_at"] = now
    columns = list(data)
    placeholders = ", ".join("?" for _ in columns)
    with _connection() as connection:
        cursor = connection.execute(
            f"INSERT INTO items ({', '.join(columns)}) VALUES ({placeholders})",
            [data[column] for column in columns],
        )
        row = connection.execute(
            "SELECT * FROM items WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return _record(ItemRecord, row)


def update_item(item_id: int, updates: ItemUpdate) -> Optional[ItemRecord]:
    """只更新明確提供的欄位；狀態轉移規則由 service.py 決定。"""
    updates = _validate(ItemUpdate, updates)
    data = _model_dict(updates, exclude_unset=True)
    if not data:
        return get_item(item_id)
    current = get_item(item_id)
    if current is None:
        return None
    category = data.get("category", current.category.value)
    if "verification_answer" in data or (
        category == ItemCategory.DOCUMENT.value
        and current.category != ItemCategory.DOCUMENT
    ):
        answer = data.get("verification_answer", current.verification_answer)
        data["verification_answer"] = _hash_document_answer(category, answer)
    data["updated_at"] = _now()
    assignments = ", ".join(f"{key} = ?" for key in data)
    with _connection() as connection:
        connection.execute(
            f"UPDATE items SET {assignments} WHERE id = ?",
            list(data.values()) + [item_id],
        )
        row = connection.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return _record(ItemRecord, row)


def delete_item(item_id: int) -> bool:
    with _connection() as connection:
        cursor = connection.execute("DELETE FROM items WHERE id = ?", (item_id,))
    return cursor.rowcount > 0


def create_claim(claim: ClaimCreate) -> ClaimRecord:
    claim = _validate(ClaimCreate, claim)
    with _connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO claims (
                item_id, claimant_id, note, verification_answer, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                claim.item_id,
                claim.claimant_id,
                claim.note,
                claim.verification_answer,
                ClaimStatus.PENDING.value,
                _now(),
            ),
        )
        row = connection.execute(
            "SELECT * FROM claims WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return _record(ClaimRecord, row)


def list_claims(item_id: Optional[int] = None) -> List[ClaimRecord]:
    with _connection() as connection:
        if item_id is None:
            rows = connection.execute(
                """
                SELECT c.*, u.username AS claimant_username, u.unit AS claimant_unit
                FROM claims c
                LEFT JOIN users u ON u.id = c.claimant_id
                ORDER BY c.created_at DESC
                """
            ).fetchall()
        else:
            rows = connection.execute(
                """
                SELECT c.*, u.username AS claimant_username, u.unit AS claimant_unit
                FROM claims c
                LEFT JOIN users u ON u.id = c.claimant_id
                WHERE c.item_id = ?
                ORDER BY c.created_at DESC
                """,
                (item_id,),
            ).fetchall()
    return [_record(ClaimRecord, row) for row in rows]


def update_claim_status(claim_id: int, status: ClaimStatus) -> Optional[ClaimRecord]:
    status = status if isinstance(status, ClaimStatus) else ClaimStatus(status)
    reviewed_at = _now() if status != ClaimStatus.PENDING else None
    with _connection() as connection:
        connection.execute(
            "UPDATE claims SET status = ?, reviewed_at = ? WHERE id = ?",
            (status.value, reviewed_at, claim_id),
        )
        row = connection.execute(
            "SELECT * FROM claims WHERE id = ?", (claim_id,)
        ).fetchone()
    return _record(ClaimRecord, row)


def add_log(log: ActionLogCreate) -> ActionLogRecord:
    log = _validate(ActionLogCreate, log)
    with _connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO action_logs (actor_id, item_id, action, detail, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (log.actor_id, log.item_id, log.action, log.detail, _now()),
        )
        row = connection.execute(
            "SELECT * FROM action_logs WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return _record(ActionLogRecord, row)


def list_logs(item_id: Optional[int] = None) -> List[ActionLogRecord]:
    with _connection() as connection:
        if item_id is None:
            rows = connection.execute(
                """
                SELECT al.*, u.username AS actor_username, u.unit AS actor_unit
                FROM action_logs al
                LEFT JOIN users u ON u.id = al.actor_id
                ORDER BY al.created_at DESC
                """
            ).fetchall()
        else:
            rows = connection.execute(
                """
                SELECT al.*, u.username AS actor_username, u.unit AS actor_unit
                FROM action_logs al
                LEFT JOIN users u ON u.id = al.actor_id
                WHERE al.item_id = ?
                ORDER BY al.created_at DESC
                """,
                (item_id,),
            ).fetchall()
    return [_record(ActionLogRecord, row) for row in rows]


def get_claim_attempt(
    item_id: int, claimant_id: int
) -> Optional[ClaimAttemptRecord]:
    with _connection() as connection:
        row = connection.execute(
            """
            SELECT ca.item_id, ca.claimant_id, u.username, u.unit,
                   ca.wrong_count, ca.locked_at, ca.updated_at
            FROM claim_attempts ca
            LEFT JOIN users u ON u.id = ca.claimant_id
            WHERE ca.item_id = ? AND ca.claimant_id = ?
            """,
            (item_id, claimant_id),
        ).fetchone()
    return _record(ClaimAttemptRecord, row)


def list_claim_attempts(
    item_id: Optional[int] = None, claimant_id: Optional[int] = None
) -> List[ClaimAttemptRecord]:
    clauses: List[str] = []
    values: List[Any] = []
    if item_id is not None:
        clauses.append("ca.item_id = ?")
        values.append(item_id)
    if claimant_id is not None:
        clauses.append("ca.claimant_id = ?")
        values.append(claimant_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT ca.item_id, ca.claimant_id, u.username, u.unit,
                   ca.wrong_count, ca.locked_at, ca.updated_at
            FROM claim_attempts ca
            LEFT JOIN users u ON u.id = ca.claimant_id
            """
            + where
            + """
            ORDER BY CASE
                WHEN ca.locked_at IS NOT NULL OR ca.wrong_count >= 3 THEN 0
                ELSE 1
            END, ca.updated_at DESC
            """,
            values,
        ).fetchall()
    return [_record(ClaimAttemptRecord, row) for row in rows]


def upsert_claim_attempt(
    item_id: int, claimant_id: int, wrong_count: int, locked: bool = False
) -> ClaimAttemptRecord:
    now = _now()
    locked_at = now if locked else None
    with _connection() as connection:
        connection.execute(
            """
            INSERT INTO claim_attempts (
                item_id, claimant_id, wrong_count, locked_at, updated_at
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(item_id, claimant_id) DO UPDATE SET
                wrong_count = excluded.wrong_count,
                locked_at = excluded.locked_at,
                updated_at = excluded.updated_at
            """,
            (item_id, claimant_id, wrong_count, locked_at, now),
        )
    attempt = get_claim_attempt(item_id, claimant_id)
    if attempt is None:
        raise RuntimeError("寫入認領嘗試紀錄後無法重新讀取")
    return attempt


def reset_claim_attempt(
    item_id: int, claimant_id: int
) -> Optional[ClaimAttemptRecord]:
    with _connection() as connection:
        cursor = connection.execute(
            """
            UPDATE claim_attempts
            SET wrong_count = 0, locked_at = NULL, updated_at = ?
            WHERE item_id = ? AND claimant_id = ?
            """,
            (_now(), item_id, claimant_id),
        )
        if cursor.rowcount == 0:
            return None
        row = connection.execute(
            """
            SELECT ca.item_id, ca.claimant_id, u.username, u.unit,
                   ca.wrong_count, ca.locked_at, ca.updated_at
            FROM claim_attempts ca
            LEFT JOIN users u ON u.id = ca.claimant_id
            WHERE ca.item_id = ? AND ca.claimant_id = ?
            """,
            (item_id, claimant_id),
        ).fetchone()
    return _record(ClaimAttemptRecord, row)