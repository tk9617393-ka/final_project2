"""資料輸入、資料庫紀錄與對外回應的 Pydantic 模型。"""

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class UserRole(str, Enum):
    RESIDENT = "resident"
    ADMIN = "admin"


class ItemCategory(str, Enum):
    DOCUMENT = "document"
    VALUABLE = "valuable"
    MISC = "misc"


class ItemStatus(str, Enum):
    STORED = "stored"
    PENDING_REVIEW = "pending_review"
    PENDING_PICKUP = "pending_pickup"
    LOCKED = "locked"
    CLAIMED = "claimed"
    CLOSED = "closed"


class ClaimStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class InputModel(BaseModel):
    """拒絕未定義欄位，避免拼錯欄位或偷塞內部欄位時被默默忽略。"""

    model_config = ConfigDict(extra="forbid")


class UserRecord(BaseModel):
    """內部使用者資料；password_hash 不可直接回傳給前端。"""

    id: int
    username: str
    password_hash: str
    display_name: str
    role: UserRole
    created_at: datetime
    unit: Optional[str] = None


class UserResponse(BaseModel):
    """公開使用者欄位，不包含密碼或雜湊值。"""

    id: int
    username: str
    display_name: str
    role: UserRole
    created_at: datetime
    unit: Optional[str] = None


class ItemCreate(InputModel):
    """前端上架輸入；reporter_id、status、wrong_count 一律由後端控制。"""

    name: str = Field(..., min_length=1, max_length=120)
    category: ItemCategory
    description: str = Field(..., min_length=1, max_length=2000)
    location: str = Field(..., min_length=1, max_length=200)
    verification_question: Optional[str] = Field(None, max_length=300)
    verification_answer: Optional[str] = Field(None, max_length=300)
    found_date: date
    image_url: Optional[str] = Field(None, max_length=1000)


class ItemInsert(ItemCreate):
    """service / main.py 寫入 storage.create_item() 使用的內部格式。"""

    reporter_id: Optional[int] = Field(None, gt=0)
    status: ItemStatus = ItemStatus.STORED
    wrong_count: int = Field(0, ge=0)


class ItemPatch(InputModel):
    """一般修改 API 使用；不開放修改 reporter_id、status、wrong_count。"""

    name: Optional[str] = Field(None, min_length=1, max_length=120)
    category: Optional[ItemCategory] = None
    description: Optional[str] = Field(None, min_length=1, max_length=2000)
    location: Optional[str] = Field(None, min_length=1, max_length=200)
    verification_question: Optional[str] = Field(None, max_length=300)
    verification_answer: Optional[str] = Field(None, max_length=300)
    found_date: Optional[date] = None
    image_url: Optional[str] = Field(None, max_length=1000)


class ItemUpdate(ItemPatch):
    """service / storage 內部更新格式，允許寫入已判定的狀態與答錯次數。"""

    status: Optional[ItemStatus] = None
    wrong_count: Optional[int] = Field(None, ge=0)


class ItemRecord(BaseModel):
    """內部物品紀錄，包含驗證答案雜湊及連續答錯次數。"""

    id: int
    name: str
    category: ItemCategory
    description: str
    location: str
    reporter_id: Optional[int] = None
    verification_question: Optional[str] = None
    verification_answer: Optional[str] = None
    status: ItemStatus
    created_at: datetime
    updated_at: datetime
    found_date: date
    wrong_count: int = 0
    image_url: Optional[str] = None


class ItemResponse(BaseModel):
    """物品 API 回應格式，不包含驗證答案或答錯次數。"""

    id: int
    name: str
    category: ItemCategory
    description: str
    location: str
    reporter_id: Optional[int] = None
    verification_question: Optional[str] = None
    status: ItemStatus
    created_at: datetime
    updated_at: datetime
    found_date: date
    image_url: Optional[str] = None
    keep_days: Optional[int] = None
    days_left: Optional[int] = None
    locked_for_me: bool = False
    claimed_by_me: bool = False


class ClaimQuotaResponse(BaseModel):
    active_count: int
    max_active_claims: int


class ClaimAttemptRecord(BaseModel):
    """單一住戶對單一物品的認領驗證次數與鎖定狀態。"""

    item_id: int
    claimant_id: int
    username: Optional[str] = None
    unit: Optional[str] = None
    wrong_count: int = 0
    locked_at: Optional[datetime] = None
    updated_at: datetime


class ClaimSubmission(InputModel):
    """前端認領表單；登入者 ID 由 API 從 token 取得，不由前端提供。"""

    verification_answer: Optional[str] = Field(None, max_length=300)
    lost_date: Optional[date] = None
    detail: Optional[str] = Field(None, max_length=500)


class ClaimCreate(InputModel):
    """服務層判斷後交給 storage 寫入的認領紀錄。"""

    item_id: int = Field(..., gt=0)
    claimant_id: int = Field(..., gt=0)
    note: Optional[str] = Field(None, max_length=1000)
    verification_answer: Optional[str] = Field(None, max_length=300)


class ClaimRecord(BaseModel):
    """內部認領紀錄；note 和驗證答案僅供管理員查詢。"""

    id: int
    item_id: int
    claimant_id: int
    claimant_username: Optional[str] = None
    claimant_unit: Optional[str] = None
    note: Optional[str] = None
    verification_answer: Optional[str] = None
    status: ClaimStatus
    created_at: datetime
    reviewed_at: Optional[datetime] = None


class MyClaimResponse(BaseModel):
    claim_id: int
    item_id: int
    item_name: str
    item_category: ItemCategory
    item_location: str
    item_found_date: Optional[date] = None
    item_image_url: Optional[str] = None
    item_status: ItemStatus
    note: Optional[str] = None
    claim_status: ClaimStatus
    outcome: str
    outcome_label: str
    can_cancel: bool
    can_reclaim: bool
    locked_for_me: bool = False
    created_at: datetime
    reviewed_at: Optional[datetime] = None


class ClaimResponse(BaseModel):
    """公開認領回應，不包含認領備註或驗證答案。"""

    id: int
    item_id: int
    claimant_id: int
    status: ClaimStatus
    created_at: datetime
    reviewed_at: Optional[datetime] = None


class ActionLogCreate(InputModel):
    actor_id: Optional[int] = Field(None, gt=0)
    item_id: Optional[int] = Field(None, gt=0)
    action: str = Field(..., min_length=1, max_length=80)
    detail: Optional[str] = Field(None, max_length=2000)


class ActionLogRecord(BaseModel):
    id: int
    actor_id: Optional[int] = None
    actor_username: Optional[str] = None
    actor_unit: Optional[str] = None
    item_id: Optional[int] = None
    action: str
    detail: Optional[str] = None
    created_at: datetime