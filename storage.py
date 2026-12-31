"""SQLite 持久化層：提供使用者、物品、認領與處理紀錄的存取函式。"""

import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Type, TypeVar

from pydantic import BaseModel

from models import (
    ActionLogCreate,
    ActionLogRecord,
    ClaimCreate,
    ClaimRecord,
    ClaimResponse,
    ClaimStatus,
    ItemCategory,
    ItemCreate,
    ItemRecord,
    ItemResponse,
    ItemStatus,
    ItemUpdate,
    UserCreate,
    UserRecord,
    UserRole,
)


DATABASE_PATH = Path(
    os.environ.get(
        "LOST_FOUND_DB_PATH",
        str(Path(__file__).with_name("lost_found.db")),
    )
)
# 僅供本機展示的預設帳密；實際環境應由部署者建立帳號並更換密碼。
DEMO_CREDENTIALS = {
    "resident": {"username": "resident1", "password": "resident123"},
    "admin": {"username": "admin", "password": "admin1234"},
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
    return "{}${}${}${}".format(
        "pbkdf2_sha256",
        _PASSWORD_ITERATIONS,
        salt.hex(),
        digest.hex(),
    )


def verify_password(password: str, password_hash: str) -> bool:
    """驗證登入密碼，使用常數時間比較避免直接比較雜湊字串。"""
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


def _ensure_database() -> None:
    """建立資料表；只有全新資料庫才建立預設帳號及示範物品。"""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(DATABASE_PATH), timeout=10) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                display_name TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('resident', 'admin')),
                created_at TEXT NOT NULL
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
                    status IN ('stored', 'pending_review', 'claimed', 'closed')
                ),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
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
            """
        )
        if connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            now = _now()
            connection.executemany(
                """
                INSERT INTO users (username, password_hash, display_name, role, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        DEMO_CREDENTIALS["resident"]["username"],
                        _hash_password(DEMO_CREDENTIALS["resident"]["password"]),
                        "測試住戶",
                        UserRole.RESIDENT.value,
                        now,
                    ),
                    (
                        DEMO_CREDENTIALS["admin"]["username"],
                        _hash_password(DEMO_CREDENTIALS["admin"]["password"]),
                        "系統管理員",
                        UserRole.ADMIN.value,
                        now,
                    ),
                ],
            )
            resident_id = connection.execute(
                "SELECT id FROM users WHERE username = ?",
                (DEMO_CREDENTIALS["resident"]["username"],),
            ).fetchone()[0]
            _seed_items(connection, resident_id, now)


def _seed_items(connection: sqlite3.Connection, reporter_id: int, now: str) -> None:
    """放入涵蓋三種分類及多種狀態的展示資料。"""
    examples = [
        ("黑色摺疊傘", "misc", "黑色三折傘，傘柄有小貼紙。", "一樓大廳", "傘柄貼紙是什麼顏色？", "藍色", "stored"),
        ("透明長傘", "misc", "透明直傘，白色握把。", "B1 停車場", None, None, "stored"),
        ("悠遊卡", "valuable", "藍色卡套內有一張悠遊卡。", "電梯旁信箱區", "卡套上印了什麼圖案？", "小熊", "stored"),
        ("學生證", "document", "校名為範例大學，卡片置於透明套內。", "社區交誼廳", "卡片套是什麼顏色？", "透明", "pending_review"),
        ("銀色鑰匙圈", "valuable", "附有兩把鑰匙及圓形金屬吊飾。", "管理室前", None, None, "stored"),
        ("兒童水壺", "misc", "黃色水壺，側邊有姓名貼紙。", "遊戲室", "水壺的主要顏色？", "黃色", "stored"),
        ("無線耳機盒", "valuable", "白色充電盒，未見耳機。", "健身房", "盒子品牌？", "範例牌", "closed"),
        ("深藍色雨衣", "misc", "成人尺寸，收納在透明袋中。", "A 棟一樓", None, None, "stored"),
        ("眼鏡", "valuable", "黑色細框眼鏡，放在硬殼眼鏡盒內。", "閱覽室", "眼鏡盒內側有什麼字？", "ABC", "claimed"),
        ("卡片套", "document", "棕色皮革卡片套，內有數張卡片。", "垃圾分類室外", "卡片套上壓了哪個字母？", "J", "stored"),
    ]
    connection.executemany(
        """
        INSERT INTO items (
            name, category, description, location, reporter_id,
            verification_question, verification_answer, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                name,
                category,
                description,
                location,
                reporter_id,
                question,
                answer,
                status,
                now,
                now,
            )
            for name, category, description, location, question, answer, status in examples
        ],
    )


def init_db() -> None:
    """Create the SQLite schema and insert demo data on a fresh database."""
    _ensure_database()


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    # 每次操作各用一個連線，並以連線 context manager 提交或回滾交易。
    _ensure_database()
    connection = sqlite3.connect(str(DATABASE_PATH), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _model_dict(model: BaseModel, exclude_unset: bool = False) -> Dict[str, Any]:
    """轉成 SQLite 可存的字典，並將 Enum 值轉成字串。"""
    data = model.dict(exclude_unset=exclude_unset)
    return {
        key: value.value if hasattr(value, "value") else value
        for key, value in data.items()
    }


def _record(model: Type[T], row: Optional[sqlite3.Row]) -> Optional[T]:
    """把查詢結果轉成已驗證的內部 Pydantic 紀錄。"""
    if row is None:
        return None
    return model(**dict(row))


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


def create_user(user: UserCreate) -> UserRecord:
    user = _validate(UserCreate, user)
    with _connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO users (username, password_hash, display_name, role, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                user.username,
                _hash_password(user.password),
                user.display_name,
                user.role.value,
                _now(),
            ),
        )
        row = connection.execute(
            "SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)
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
    """取回供 C 使用的內部資料，包含不可公開的驗證答案。"""
    with _connection() as connection:
        row = connection.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return _record(ItemRecord, row)


def get_public_item(item_id: int) -> Optional[ItemResponse]:
    """取回可安全回傳給前端的物品資料。"""
    item = get_item(item_id)
    if item is None:
        return None
    return ItemResponse(**item.dict(exclude={"verification_answer"}))


def list_public_items(
    category: Optional[ItemCategory] = None,
    status: Optional[ItemStatus] = None,
    include_closed: bool = True,
) -> List[ItemResponse]:
    """列出公開物品欄位；不把內部紀錄直接交給 API。"""
    return [
        ItemResponse(**item.dict(exclude={"verification_answer"}))
        for item in list_items(category, status, include_closed)
    ]


def create_item(item: ItemCreate) -> ItemRecord:
    item = _validate(ItemCreate, item)
    data = _model_dict(item)
    now = _now()
    data["created_at"] = now
    data["updated_at"] = now
    columns = list(data)
    placeholders = ", ".join("?" for _ in columns)
    with _connection() as connection:
        cursor = connection.execute(
            "INSERT INTO items ({}) VALUES ({})".format(", ".join(columns), placeholders),
            [data[column] for column in columns],
        )
        row = connection.execute(
            "SELECT * FROM items WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return _record(ItemRecord, row)


def update_item(item_id: int, updates: ItemUpdate) -> Optional[ItemRecord]:
    """只更新輸入中明確提供的欄位；狀態轉移規則由 service 層決定。"""
    updates = _validate(ItemUpdate, updates)
    data = _model_dict(updates, exclude_unset=True)
    if not data:
        return get_item(item_id)
    data["updated_at"] = _now()
    assignments = ", ".join("{} = ?".format(key) for key in data)
    with _connection() as connection:
        connection.execute(
            "UPDATE items SET {} WHERE id = ?".format(assignments),
            list(data.values()) + [item_id],
        )
        row = connection.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return _record(ItemRecord, row)


def delete_item(item_id: int) -> bool:
    with _connection() as connection:
        cursor = connection.execute("DELETE FROM items WHERE id = ?", (item_id,))
    return cursor.rowcount > 0


def create_claim(claim: ClaimCreate) -> ClaimRecord:
    """保存服務層判斷後建立的認領資料；此函式不代替業務規則判斷。"""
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


def get_claim(claim_id: int) -> Optional[ClaimRecord]:
    with _connection() as connection:
        row = connection.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
    return _record(ClaimRecord, row)


def list_claims(item_id: Optional[int] = None) -> List[ClaimRecord]:
    with _connection() as connection:
        if item_id is None:
            rows = connection.execute(
                "SELECT * FROM claims ORDER BY created_at DESC"
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM claims WHERE item_id = ? ORDER BY created_at DESC",
                (item_id,),
            ).fetchall()
    return [_record(ClaimRecord, row) for row in rows]


def get_public_claim(claim_id: int) -> Optional[ClaimResponse]:
    """回傳不含認領驗證答案的公開紀錄。"""
    claim = get_claim(claim_id)
    if claim is None:
        return None
    return ClaimResponse(**claim.dict(exclude={"verification_answer"}))


def update_claim_status(
    claim_id: int, status: ClaimStatus
) -> Optional[ClaimRecord]:
    """持久化審核結果；是否允許此狀態轉換由 service 層把關。"""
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
    """新增一筆認領、審核或物品異動處理紀錄。"""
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
                "SELECT * FROM action_logs ORDER BY created_at DESC"
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM action_logs WHERE item_id = ? ORDER BY created_at DESC",
                (item_id,),
            ).fetchall()
    return [_record(ActionLogRecord, row) for row in rows]