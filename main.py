from datetime import date
from pathlib import Path
import secrets
import time
from typing import Optional
import uuid

import uvicorn
from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import service
import storage
from models import (
    ActionLogCreate,
    ActionLogRecord,
    ClaimRecord,
    ClaimResponse,
    ClaimSubmission,
    InputModel,
    ItemCategory,
    ItemCreate,
    ItemPatch,
    ItemResponse,
    ItemStatus,
    UserRecord,
    UserResponse,
    UserRole,
)

# ── 1. 初始化資料庫與靜態資料夾 ──
BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 上限 10MB（兼容手機直拍照片）
NON_NULLABLE_PATCH_FIELDS = {"name", "category", "description", "location", "found_date"}

storage.init_db()

# ── 2. 建立 FastAPI 與安全外掛 ──
app = FastAPI(title="智慧社區失物招領系統", version="1.0.0")
bearer_scheme = HTTPBearer(auto_error=False)
ACTIVE_TOKENS: dict[str, int] = {}  # token -> user_id（重啟或 reload 會清空）

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
FRONTEND_DIR = BASE_DIR / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/app", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


# ── 3. 全域規則錯誤處理與請求 Log ──
@app.exception_handler(service.RuleError)
async def handle_rule_error(request: Request, exc: service.RuleError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    cost = time.time() - start_time
    print(f"[LOG] {request.method} {request.url.path} | status={response.status_code} | {cost:.3f}s")
    return response


# ── 4. main.py 專用模型與小工具 ──
class LoginRequest(InputModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ItemStatusUpdate(InputModel):
    status: ItemStatus


class ClaimActionResponse(BaseModel):
    message: str
    item: ItemResponse
    claim: ClaimResponse


def serialize_item(item) -> dict:
    """轉成 dict 並補上保管天數與剩餘天數（已結案物品 days_left 為 None）。"""
    data = service.to_dict(item)
    strategy = service.get_strategy(data["category"])
    data["keep_days"] = strategy.keep_days
    data["days_left"] = None if data["status"] in service.FINISHED else service.days_left(data)
    return data


# ── 5. 權限門衛（未登入 401、越權 403） ──
def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> UserRecord:
    if credentials is None:
        raise HTTPException(status_code=401, detail="請先登入（缺少 Bearer Token）")
    user_id = ACTIVE_TOKENS.get(credentials.credentials)
    if user_id is None:
        raise HTTPException(status_code=401, detail="登入憑證無效或已登出，請重新登入")
    user = storage.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="找不到此使用者帳號")
    return user


def require_admin(current_user: UserRecord = Depends(get_current_user)) -> UserRecord:
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="權限不足：僅限社區管理員執行此操作")
    return current_user


def require_resident(current_user: UserRecord = Depends(get_current_user)) -> UserRecord:
    if current_user.role != UserRole.RESIDENT:
        raise HTTPException(status_code=403, detail="權限不足：請使用住戶帳號執行此操作")
    return current_user


# ── 6. 健康檢查與認證窗口 ──
@app.get("/", tags=["Health"])
def root():
    return {"message": "智慧社區失物招領系統 API 運作中", "docs": "/docs"}


@app.post("/api/login", response_model=LoginResponse, tags=["Auth"])
def login(payload: LoginRequest):
    user = storage.get_user_by_username(payload.username.strip())
    if user is None or not storage.verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="帳號或密碼錯誤")
    token = secrets.token_hex(32)
    ACTIVE_TOKENS[token] = user.id
    return {"access_token": token, "token_type": "bearer", "user": user.model_dump()}


@app.get("/api/me", response_model=UserResponse, tags=["Auth"])
def get_me(current_user: UserRecord = Depends(get_current_user)):
    return current_user.model_dump()


@app.post("/api/logout", tags=["Auth"])
def logout(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    _current_user: UserRecord = Depends(get_current_user),
):
    if credentials is not None:
        ACTIVE_TOKENS.pop(credentials.credentials, None)
    return {"message": "已成功登出"}


# ── 7. 圖片上傳窗口（限管理員，category 必填避免證件照誤存公開資料夾） ──
@app.post("/api/upload", tags=["Upload"])
async def upload_photo(
    file: UploadFile = File(...),
    category: ItemCategory = Query(...),
    _admin: UserRecord = Depends(require_admin),
):
    service.check_photo_allowed(category.value)

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS or not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail="僅支援上傳 jpg / jpeg / png / webp 圖片檔")

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="上傳檔案不可為空")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="圖片大小不可超過 10MB")

    filename = f"{uuid.uuid4().hex}{ext}"
    (UPLOAD_DIR / filename).write_bytes(content)
    return {"image_url": f"/uploads/{filename}"}


# ── 8. 物品查詢與 CRUD 窗口 ──
@app.get("/api/items", response_model=list[ItemResponse], tags=["Items"])
def list_items(
    category: Optional[ItemCategory] = None,
    status: Optional[ItemStatus] = None,
    keyword: Optional[str] = None,
    _user: UserRecord = Depends(get_current_user),
):
    clean_keyword = keyword.strip() if keyword and keyword.strip() else None
    items = service.filter_items(
        storage.list_items(),
        category=category.value if category else None,
        status=status.value if status else None,
        keyword=clean_keyword,
    )
    return [serialize_item(item) for item in items]


# 注意：/overdue 必須寫在 /{item_id} 之前，避免 overdue 被當成整數 ID
@app.get("/api/items/overdue", response_model=list[ItemResponse], tags=["Items"])
def list_overdue_items(_admin: UserRecord = Depends(require_admin)):
    return [serialize_item(item) for item in service.overdue_items(storage.list_items())]


@app.get("/api/items/{item_id}", response_model=ItemResponse, tags=["Items"])
def get_item(item_id: int, _user: UserRecord = Depends(get_current_user)):
    item = storage.get_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="找不到這筆物品紀錄")
    return serialize_item(item)


@app.post("/api/items", response_model=ItemResponse, status_code=201, tags=["Items"])
def create_item(payload: ItemCreate, admin: UserRecord = Depends(require_admin)):
    prepared = service.prepare_new_item(payload)
    prepared["reporter_id"] = admin.id
    created = storage.create_item(prepared)
    storage.add_log(
        ActionLogCreate(
            actor_id=admin.id,
            item_id=created.id,
            action="create_item",
            detail=f"上架物品：{created.name}",
        )
    )
    return serialize_item(created)


@app.patch("/api/items/{item_id}", response_model=ItemResponse, tags=["Items"])
def update_item(
    item_id: int,
    payload: ItemPatch,
    admin: UserRecord = Depends(require_admin),
):
    item = storage.get_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="找不到這筆物品紀錄")
    if item.status != ItemStatus.STORED:
        raise HTTPException(status_code=409, detail="只有「保管中」的物品可以修改基本資料")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return serialize_item(item)

    null_required = sorted(k for k in NON_NULLABLE_PATCH_FIELDS if k in updates and updates[k] is None)
    if null_required:
        raise HTTPException(status_code=400, detail=f"欄位不可為 null：{', '.join(null_required)}")

    if "found_date" in updates and updates["found_date"] > date.today():
        raise service.RuleError(400, "拾獲日不可以是未來日期")

    target_category = updates.get("category", item.category)
    target_cat_str = (
        target_category.value if isinstance(target_category, ItemCategory) else target_category
    )
    target_image = updates.get("image_url", item.image_url)
    if target_image:
        service.check_photo_allowed(target_cat_str)

    if "verification_answer" in updates or (
        target_cat_str == ItemCategory.DOCUMENT.value
        and item.category != ItemCategory.DOCUMENT
    ):
        raw_answer = updates.get("verification_answer", item.verification_answer)
        updates["verification_answer"] = service.get_strategy(target_cat_str).prepare_answer(
            raw_answer
        )
    elif (
        item.category == ItemCategory.DOCUMENT
        and target_cat_str != ItemCategory.DOCUMENT.value
    ):
        updates["verification_answer"] = None

    updated = storage.update_item(item_id, updates)
    storage.add_log(
        ActionLogCreate(
            actor_id=admin.id,
            item_id=item_id,
            action="update_item",
            detail=f"修改欄位：{', '.join(updates.keys())}",
        )
    )
    return serialize_item(updated)


@app.delete("/api/items/{item_id}", tags=["Items"])
def delete_item(item_id: int, admin: UserRecord = Depends(require_admin)):
    item = storage.get_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="找不到這筆物品紀錄")

    service.check_deletable(item, storage.list_claims(item_id))
    storage.delete_item(item_id)
    storage.add_log(
        ActionLogCreate(
            actor_id=admin.id,
            item_id=None,
            action="delete_item",
            detail=f"刪除物品 #{item_id}（{item.name}）",
        )
    )
    return {"message": f"物品 #{item_id} 已刪除"}


# ── 9. 認領、狀態管理與稽核紀錄 ──
@app.post("/api/items/{item_id}/claims", response_model=ClaimActionResponse, tags=["Claims & Status"])
def submit_claim(
    item_id: int,
    payload: ClaimSubmission,
    resident: UserRecord = Depends(require_resident),
):
    item = storage.get_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="找不到這筆物品紀錄")

    result = service.submit_claim(item, payload, resident.id, storage.list_claims())
    updated_item = storage.update_item(item_id, result.item_changes)
    saved = storage.create_claim(result.claim)

    if not result.ok:
        storage.update_claim_status(saved.id, service.CLAIM_REJECTED)
        storage.add_log(
            ActionLogCreate(
                actor_id=resident.id,
                item_id=item_id,
                action="claim_failed",
                detail=result.message,
            )
        )
        raise HTTPException(status_code=result.status_code, detail=result.message)

    storage.add_log(
        ActionLogCreate(
            actor_id=resident.id,
            item_id=item_id,
            action="submit_claim",
            detail=result.message,
        )
    )
    return {
        "message": result.message,
        "item": serialize_item(updated_item),
        "claim": saved.model_dump(),
    }


@app.patch("/api/items/{item_id}/status", response_model=ItemResponse, tags=["Claims & Status"])
def change_item_status(
    item_id: int,
    payload: ItemStatusUpdate,
    admin: UserRecord = Depends(require_admin),
):
    item = storage.get_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="找不到這筆物品紀錄")

    new_status = payload.status.value
    changes = service.change_status(item, new_status)
    updated = storage.update_item(item_id, changes)

    pending = service.find_pending_claim(storage.list_claims(item_id))
    if pending:
        storage.update_claim_status(pending["id"], service.CLAIM_RESULT[new_status])

    storage.add_log(
        ActionLogCreate(
            actor_id=admin.id,
            item_id=item_id,
            action="change_status",
            detail=f"狀態變更：{item.status.value} -> {new_status}",
        )
    )
    return serialize_item(updated)


@app.get("/api/items/{item_id}/claims", response_model=list[ClaimRecord], tags=["Claims & Status"])
def list_item_claims(item_id: int, _admin: UserRecord = Depends(require_admin)):
    if storage.get_item(item_id) is None:
        raise HTTPException(status_code=404, detail="找不到這筆物品紀錄")
    return [c.model_dump() for c in storage.list_claims(item_id)]


@app.get("/api/items/{item_id}/logs", response_model=list[ActionLogRecord], tags=["Claims & Status"])
def list_item_logs(item_id: int, _admin: UserRecord = Depends(require_admin)):
    if storage.get_item(item_id) is None:
        raise HTTPException(status_code=404, detail="找不到這筆物品紀錄")
    return [log.model_dump() for log in storage.list_logs(item_id)]


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)