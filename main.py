from pathlib import Path
import secrets
import time
from typing import Optional
import uuid

import uvicorn
from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="智慧社區失物招領系統")

# 建立 uploads 資料夾並掛載成網址（之後就能用 /uploads/檔名 看圖片）
UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 上限 5MB

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
# 1. CORS 白名單：之後 D 的前端網頁從別的網址呼叫 API 時，瀏覽器才不會擋下
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 2. Log Middleware：每次有人打 API，終端機自動印出方法、路徑、狀態碼與耗時
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    cost = time.time() - start_time
    print(f"[LOG] {request.method} {request.url.path} | status={response.status_code} | {cost:.3f}s")
    return response

# 1. 門禁卡讀取器：這行會讓 /docs 右上角自動出現「Authorize」鎖頭按鈕
bearer_scheme = HTTPBearer(auto_error=False)

# 2. 暫時模擬 B 的資料庫（關卡 4 會換成真正的 SQLite）
FAKE_USERS = {
    "admin": {"username": "admin", "password": "admin123", "unit": "管理室", "role": "admin"},
    "a501":  {"username": "a501",  "password": "123456",   "unit": "A棟501", "role": "resident"},
}
ACTIVE_TOKENS: dict[str, dict] = {}  # 紀錄「哪張門禁卡 -> 對應哪位使用者」


class LoginRequest(BaseModel):
    username: str
    password: str


# ── 3. 三道權限門衛（A 的核心職責） ──
def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> dict:
    """第一道門衛：檢查有沒有登入（沒帶卡或卡失效 -> 401）"""
    if credentials is None:
        raise HTTPException(status_code=401, detail="請先登入（缺少 Bearer Token）")
    user = ACTIVE_TOKENS.get(credentials.credentials)
    if user is None:
        raise HTTPException(status_code=401, detail="登入憑證無效或已登出")
    return user


def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    """第二道門衛：限管理員（住戶闖進來 -> 403）"""
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="權限不足：僅限管理員操作")
    return current_user


def require_resident(current_user: dict = Depends(get_current_user)) -> dict:
    """第三道門衛：限住戶（管理員闖進來 -> 403）"""
    if current_user["role"] != "resident":
        raise HTTPException(status_code=403, detail="權限不足：請使用住戶帳號操作")
    return current_user


# ── 4. 認證窗口（登入／查自己／登出） ──
@app.post("/api/login", tags=["Auth"])
def login(payload: LoginRequest):
    user = FAKE_USERS.get(payload.username)
    if user is None or user["password"] != payload.password:
        raise HTTPException(status_code=401, detail="帳號或密碼錯誤")

    token = secrets.token_hex(16)  # 發一張隨機門禁卡
    ACTIVE_TOKENS[token] = user
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"username": user["username"], "unit": user["unit"], "role": user["role"]},
    }


@app.get("/api/me", tags=["Auth"])
def get_me(current_user: dict = Depends(get_current_user)):
    return {"username": current_user["username"], "unit": current_user["unit"], "role": current_user["role"]}


@app.post("/api/logout", tags=["Auth"])
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    _user: dict = Depends(get_current_user),
):
    ACTIVE_TOKENS.pop(credentials.credentials, None)
    return {"message": "已成功登出"}


# ── 5. 測試用權限窗口（關卡 4 會換成真正的失物 API） ──
@app.get("/api/test/admin-only", tags=["Test"])
def test_admin(admin: dict = Depends(require_admin)):
    return {"message": f"歡迎管理員 {admin['username']}，你有權限上架與審核失物"}


@app.get("/api/test/resident-only", tags=["Test"])
def test_resident(resident: dict = Depends(require_resident)):
    return {"message": f"歡迎住戶 {resident['unit']}，你有權限送出認領申請"}

@app.post("/api/upload", tags=["Upload"])
async def upload_photo(
    file: UploadFile = File(...),
    _admin: dict = Depends(require_admin),  # 門衛：限管理員才能傳照片
):
    # 安全鎖 1：檢查副檔名與檔案型別，擋掉非圖片檔（如 .txt、.exe）
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS or not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail="僅支援上傳 jpg / jpeg / png / webp 圖片檔")

    # 安全鎖 2：檢查檔案不可為空、也不可超過 5MB
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="上傳檔案不可為空")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="圖片大小不可超過 5MB")

    # 安全鎖 3：用 uuid 隨機改名存檔，避免同名覆蓋或惡意路徑
    filename = f"{uuid.uuid4().hex}{ext}"
    (UPLOAD_DIR / filename).write_bytes(content)
    return {"image_url": f"/uploads/{filename}"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)