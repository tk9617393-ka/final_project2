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
    UserResponse,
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


def hash_answer(answer: str) -> str:
    """產生可重現的答案雜湊；僅 document 類別使用，供 service 比對。"""
    normalized = answer.strip()
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return "sha256${}".format(digest)


def _hash_document_answer(category: str, answer: Optional[str]) -> Optional[str]:
    if category == ItemCategory.DOCUMENT.value and answer:
        if not answer.startswith("sha256$"):
            return hash_answer(answer)
    return answer


def _create_items_table(connection: sqlite3.Connection, table_name: str) -> None:
    connection.execute(
        """
        CREATE TABLE {} (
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
        )
        """.format(table_name)
    )


def _migrate_items(connection: sqlite3.Connection) -> None:
    schema = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'items'"
    ).fetchone()[0].lower()
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(items)").fetchall()
    }
    if "'pending_pickup'" in schema and "'locked'" in schema:
        if "found_date" not in columns:
            connection.execute("ALTER TABLE items ADD COLUMN found_date TEXT")
        if "wrong_count" not in columns:
            connection.execute(
                "ALTER TABLE items ADD COLUMN wrong_count INTEGER NOT NULL DEFAULT 0"
            )
        if "image_url" not in columns:
            connection.execute("ALTER TABLE items ADD COLUMN image_url TEXT")
        connection.execute(
            """
            UPDATE items
            SET found_date = substr(created_at, 1, 10)
            WHERE found_date IS NULL OR found_date = ''
            """
        )
        connection.execute("UPDATE items SET wrong_count = 0 WHERE wrong_count IS NULL")
        answer_rows = connection.execute(
            """
            SELECT id, category, verification_answer FROM items
            WHERE category = ? AND verification_answer IS NOT NULL
            """,
            (ItemCategory.DOCUMENT.value,),
        ).fetchall()
        for row in answer_rows:
            answer = _hash_document_answer(row["category"], row["verification_answer"])
            if answer != row["verification_answer"]:
                connection.execute(
                    "UPDATE items SET verification_answer = ? WHERE id = ?",
                    (answer, row["id"]),
                )
        return

    old_rows = connection.execute("SELECT * FROM items").fetchall()
    connection.execute("DROP TABLE IF EXISTS items_new")
    _create_items_table(connection, "items_new")
    for row in old_rows:
        item = dict(row)
        category = item.get("category", ItemCategory.MISC.value)
        category = {
            "id_card": ItemCategory.DOCUMENT.value,
            "general": ItemCategory.MISC.value,
        }.get(category, category)
        status = item.get("status", ItemStatus.STORED.value)
        status = {"handed_over": ItemStatus.CLOSED.value}.get(status, status)
        created_at = item.get("created_at") or _now()
        answer = _hash_document_answer(category, item.get("verification_answer"))
        connection.execute(
            """
            INSERT INTO items_new (
                id, name, category, description, location, reporter_id,
                verification_question, verification_answer, status,
                created_at, updated_at, found_date, wrong_count, image_url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item.get("id"),
                item.get("name", ""),
                category,
                item.get("description", ""),
                item.get("location", ""),
                item.get("reporter_id"),
                item.get("verification_question"),
                answer,
                status,
                created_at,
                item.get("updated_at") or created_at,
                item.get("found_date") or created_at[:10],
                item.get("wrong_count", 0),
                item.get("image_url"),
            ),
        )
    connection.execute("DROP TABLE items")
    connection.execute("ALTER TABLE items_new RENAME TO items")


def _ensure_database() -> None:
    """建立資料表；只有全新資料庫才建立預設帳號及示範物品。"""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(DATABASE_PATH), timeout=10) as connection:
        connection.row_factory = sqlite3.Row
        # 舊 items 表需要重建 CHECK 條件；關閉 FK 僅限這段遷移交易。
        connection.execute("PRAGMA foreign_keys = OFF")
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
            CREATE TABLE IF NOT EXISTS action_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                item_id INTEGER REFERENCES items(id) ON DELETE SET NULL,
                action TEXT NOT NULL,
                detail TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS app_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_claims_item_id ON claims(item_id);
            """
        )
        user_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(users)").fetchall()
        }
        if "unit" not in user_columns:
            connection.execute("ALTER TABLE users ADD COLUMN unit TEXT")
        _migrate_items(connection)
        connection.commit()
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("CREATE INDEX IF NOT EXISTS ix_items_status ON items(status)")
        connection.execute("CREATE INDEX IF NOT EXISTS ix_items_category ON items(category)")
        now = _now()
        demo_users = [
            ("admin", "系統管理員", UserRole.ADMIN.value, None),
            ("a501", "A501 住戶", UserRole.RESIDENT.value, "A501"),
            ("b302", "B302 住戶", UserRole.RESIDENT.value, "B302"),
        ]
        seeded = connection.execute(
            "SELECT value FROM app_meta WHERE key = 'demo_credentials_v1'"
        ).fetchone()
        for username, display_name, role, unit in demo_users:
            existing = connection.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
            if existing is None or seeded is None:
                password_hash = _hash_password(DEMO_CREDENTIALS[username]["password"])
                if seeded is None:
                    connection.execute(
                        """
                        INSERT INTO users (
                            username, password_hash, display_name, role, created_at, unit
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT(username) DO UPDATE SET
                            password_hash = excluded.password_hash,
                            display_name = excluded.display_name,
                            role = excluded.role,
                            unit = excluded.unit
                        """,
                        (username, password_hash, display_name, role, now, unit),
                    )
                else:
                    connection.execute(
                        """
                        INSERT INTO users (
                            username, password_hash, display_name, role, created_at, unit
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (username, password_hash, display_name, role, now, unit),
                    )
        if seeded is None:
            connection.execute(
                "INSERT INTO app_meta (key, value) VALUES ('demo_credentials_v1', '1')"
            )
        if connection.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0:
            resident_id = connection.execute(
                "SELECT id FROM users WHERE username = 'a501'"
            ).fetchone()[0]
            _seed_items(connection, resident_id)


def _seed_items(connection: sqlite3.Connection, reporter_id: int) -> None:
    """放入涵蓋三種分類及多種狀態的展示資料。"""
    examples = [
        ("黑色摺疊傘", "misc", "黑色三折傘，傘柄有小貼紙。", "一樓大廳", "傘柄貼紙是什麼顏色？", "藍色", "stored", 1, 0),
        ("透明長傘", "misc", "透明直傘，白色握把。", "B1 停車場", None, None, "stored", 2, 0),
        ("悠遊卡", "document", "藍色卡套內有一張悠遊卡。", "電梯旁信箱區", "卡片末四碼？", "1234", "stored", 3, 0),
        ("學生證", "document", "校名為範例大學，卡片置於透明套內。", "社區交誼廳", "學號末四碼？", "9012", "pending_review", 5, 0),
        ("銀色鑰匙圈", "valuable", "附有兩把鑰匙及圓形金屬吊飾。", "管理室前", None, None, "stored", 4, 0),
        ("兒童水壺", "misc", "黃色水壺，側邊有姓名貼紙。", "遊戲室", "水壺的主要顏色？", "黃色", "pending_pickup", 8, 0),
        ("無線耳機盒", "valuable", "白色充電盒，未見耳機。", "健身房", "盒子品牌？", "範例牌", "locked", 12, 3),
        ("深藍色雨衣", "misc", "成人尺寸，收納在透明袋中。", "A 棟一樓", None, None, "stored", 14, 0),
        ("眼鏡", "valuable", "黑色細框眼鏡，放在硬殼眼鏡盒內。", "閱覽室", "眼鏡盒內側有什麼字？", "ABC", "claimed", 18, 0),
        ("卡片套", "document", "棕色皮革卡片套，內有數張卡片。", "垃圾分類室外", "卡片末四碼？", "5678", "closed", 20, 0),
    ]
    connection.executemany(
        """
        INSERT INTO items (
            name, category, description, location, reporter_id,
            verification_question, verification_answer, status, created_at,
            updated_at, found_date, wrong_count, image_url
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
        """,
        [
            (
                name,
                category,
                description,
                location,
                reporter_id,
                question,
                _hash_document_answer(category, answer),
                status,
                _now(),
                _now(),
                (date.today() - timedelta(days=days_ago)).isoformat(),
                wrong_count,
            )
            for name, category, description, location, question, answer, status, days_ago, wrong_count in examples
        ],
    )


def init_db() -> None:
    """Create the SQLite schema and insert demo data on a fresh database."""
    _ensure_database()


@contextmanager
def _connection() -> Generator[sqlite3.Connection, None, None]:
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


def get_public_user(user_id: int) -> Optional[UserResponse]:
    user = get_user(user_id)
    if user is None:
        return None
    return UserResponse(**user.dict(exclude={"password_hash"}))


def create_user(user: UserCreate) -> UserRecord:
    user = _validate(UserCreate, user)
    with _connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO users (username, password_hash, display_name, role, created_at, unit)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                user.username,
                _hash_password(user.password),
                user.display_name,
                user.role.value,
                _now(),
                user.unit,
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
    return ClaimResponse(**claim.dict(exclude={"verification_answer", "note"}))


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