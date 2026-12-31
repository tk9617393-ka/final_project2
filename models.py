"""資料輸入、資料庫紀錄與對外回應的 Pydantic 模型。"""

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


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
    """拒絕未定義欄位，避免拼錯欄位時資料被默默忽略。"""

    class Config:
        extra = "forbid"


class UserCreate(InputModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=80)
    role: UserRole = UserRole.RESIDENT
    unit: Optional[str] = Field(None, max_length=40)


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
    """新增物品輸入；found_date 必填，驗證答案只供內部認領比對。"""

    name: str = Field(..., min_length=1, max_length=120)
    category: ItemCategory
    description: str = Field(..., min_length=1, max_length=2000)
    location: str = Field(..., min_length=1, max_length=200)
    reporter_id: Optional[int] = Field(None, gt=0)
    verification_question: Optional[str] = Field(None, max_length=300)
    verification_answer: Optional[str] = Field(None, max_length=300)
    status: ItemStatus = ItemStatus.STORED
    found_date: date
    wrong_count: int = Field(0, ge=0)
    image_url: Optional[str] = Field(None, max_length=1000)


class ItemUpdateFields(InputModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    category: Optional[ItemCategory] = None
    description: Optional[str] = Field(None, min_length=1, max_length=2000)
    location: Optional[str] = Field(None, min_length=1, max_length=200)
    reporter_id: Optional[int] = Field(None, gt=0)
    verification_question: Optional[str] = Field(None, max_length=300)
    verification_answer: Optional[str] = Field(None, max_length=300)
    found_date: Optional[date] = None
    wrong_count: Optional[int] = Field(None, ge=0)
    image_url: Optional[str] = Field(None, max_length=1000)


class ItemPatch(ItemUpdateFields):
    """一般修改 API 使用；狀態異動必須走 service.change_status。"""


class ItemUpdate(ItemUpdateFields):
    """service/storage 使用的更新格式，允許寫入已判定的新狀態。"""

    status: Optional[ItemStatus] = None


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


class ClaimSubmission(InputModel):
    """前端認領表單；登入者 ID 由 API 從 session 取得，不由前端提供。"""

    verification_answer: Optional[str] = Field(None, max_length=300)
    lost_date: Optional[date] = None
    detail: Optional[str] = Field(None, max_length=1000)


class ClaimCreate(InputModel):
    """服務層判斷後交給 storage 寫入的認領紀錄。"""

    item_id: int = Field(..., gt=0)
    claimant_id: int = Field(..., gt=0)
    note: Optional[str] = Field(None, max_length=1000)
    verification_answer: Optional[str] = Field(None, max_length=300)


class ClaimRecord(BaseModel):
    """內部認領紀錄；note 和驗證答案不可公開給一般住戶。"""

    id: int
    item_id: int
    claimant_id: int
    note: Optional[str] = None
    verification_answer: Optional[str] = None
    status: ClaimStatus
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
    item_id: Optional[int] = None
    action: str
    detail: Optional[str] = None
    created_at: datetime
