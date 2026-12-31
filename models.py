"""資料輸入、資料庫紀錄與對外回應的 Pydantic 模型。"""

from datetime import datetime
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


class UserRecord(BaseModel):
    """內部使用者資料；password_hash 不可直接回傳給前端。"""

    id: int
    username: str
    password_hash: str
    display_name: str
    role: UserRole
    created_at: datetime


class UserResponse(BaseModel):
    """公開使用者欄位，不包含密碼或雜湊值。"""

    id: int
    username: str
    display_name: str
    role: UserRole
    created_at: datetime


class ItemCreate(InputModel):
    """新增物品時的輸入格式，驗證答案只供內部認領比對。"""

    name: str = Field(..., min_length=1, max_length=120)
    category: ItemCategory
    description: str = Field(..., min_length=1, max_length=2000)
    location: str = Field(..., min_length=1, max_length=200)
    reporter_id: Optional[int] = Field(None, gt=0)
    verification_question: Optional[str] = Field(None, max_length=300)
    verification_answer: Optional[str] = Field(None, max_length=300)
    status: ItemStatus = ItemStatus.STORED


class ItemUpdate(InputModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    category: Optional[ItemCategory] = None
    description: Optional[str] = Field(None, min_length=1, max_length=2000)
    location: Optional[str] = Field(None, min_length=1, max_length=200)
    reporter_id: Optional[int] = Field(None, gt=0)
    verification_question: Optional[str] = Field(None, max_length=300)
    verification_answer: Optional[str] = Field(None, max_length=300)
    status: Optional[ItemStatus] = None


class ItemRecord(BaseModel):
    """資料庫內部物品紀錄，包含不可公開的驗證答案。"""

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


class ItemResponse(BaseModel):
    """物品 API 回應格式，刻意不定義 verification_answer。"""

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


class ClaimCreate(InputModel):
    """住戶提出認領時的輸入格式。"""

    item_id: int = Field(..., gt=0)
    claimant_id: int = Field(..., gt=0)
    note: Optional[str] = Field(None, max_length=1000)
    verification_answer: Optional[str] = Field(None, max_length=300)


class ClaimRecord(BaseModel):
    """內部認領紀錄；verification_answer 僅供服務層檢查。"""

    id: int
    item_id: int
    claimant_id: int
    note: Optional[str] = None
    verification_answer: Optional[str] = None
    status: ClaimStatus
    created_at: datetime
    reviewed_at: Optional[datetime] = None


class ClaimResponse(BaseModel):
    """認領 API 回應格式，不包含住戶送出的驗證答案。"""

    id: int
    item_id: int
    claimant_id: int
    note: Optional[str] = None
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
