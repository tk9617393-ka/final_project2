"""核心邏輯：分級驗證策略、狀態流程、認領規則、篩選排序與自動配對。

這個檔案不碰資料庫，也不碰 HTTP：
main.py 從 storage.py 取出紀錄 → 交給這裡判斷 → 把回傳的結果存回資料庫。
storage.py 回傳的 ItemRecord、ClaimRecord 可以直接傳進來，不必先轉換。
"""
    
import hashlib
import hmac
import os
import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum

# ---------- 可調整的規則 ----------
MAX_WRONG = 3            # 證件末 4 碼連錯幾次就鎖定
MAX_ACTIVE_CLAIMS = 2    # 每戶同時最多幾筆進行中的認領
MAX_LOST_DAYS = 30       # 遺失日最多可以比拾獲日早幾天
MAX_DETAIL_LENGTH = 500  # 特徵細節的字數上限
HMAC_KEY = os.environ.get("LOST_FOUND_HMAC_KEY", "dev-local-hmac-key-change-in-prod")
HMAC_ANSWER_PREFIX = "hmac_sha256$"

# ---------- 欄位名稱與狀態（與 models.py 相同，改名時兩邊要一起改） ----------
FOUND_DATE = "found_date"          # items 欄位：拾獲日
WRONG_COUNT = "wrong_count"        # items 欄位：連續答錯次數，預設 0
IMAGE_URL = "image_url"            # items 欄位：公開照片網址，可空
PENDING_PICKUP = "pending_pickup"  # 物品狀態：待現場核對後領取（證件、雜物）
LOCKED = "locked"                  # 物品狀態：答錯太多次，已鎖定
STORED = "stored"                  # 保管中
PENDING_REVIEW = "pending_review"  # 待管理員現場終審（貴重品）
CLAIMED = "claimed"                # 已領回（結案）
CLOSED = "closed"                  # 逾期移交警局（結案）

CLAIM_PENDING = "pending"          # 認領進行中
CLAIM_APPROVED = "approved"        # 已領回
CLAIM_REJECTED = "rejected"        # 答錯、退回或移交

# 狀態機白名單：目前狀態 -> 可以前往的狀態
TRANSITIONS = {
    STORED: {PENDING_REVIEW, PENDING_PICKUP, LOCKED, CLOSED},
    PENDING_REVIEW: {CLAIMED, STORED, CLOSED},
    PENDING_PICKUP: {CLAIMED, STORED, CLOSED},
    LOCKED: {STORED, CLOSED},
    CLAIMED: set(),
    CLOSED: set(),
}
FINISHED = {CLAIMED, CLOSED}

# 管理員把物品改成某狀態時，進行中的認領要跟著變成什麼
CLAIM_RESULT = {CLAIMED: CLAIM_APPROVED, STORED: CLAIM_REJECTED, CLOSED: CLAIM_REJECTED}


class RuleError(Exception):
    """違反規則。main.py 依 status_code 回傳對應的 HTTP 錯誤。"""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


@dataclass
class ClaimResult:
    """認領結果。答錯時 ok=False，但 item_changes 和 claim 仍然要存進資料庫。"""

    ok: bool
    status_code: int
    message: str
    item_changes: dict          # 交給 storage.update_item()
    claim: dict | None = None   # 交給 storage.create_claim()，由 submit_claim() 填入
    attempt_changes: dict | None = None


# ---------- 小工具 ----------
def to_dict(record) -> dict:
    """把 Pydantic 紀錄或 dict 統一轉成 dict，並把 Enum 換成文字。"""
    data = record if isinstance(record, dict) else record.model_dump()
    return {key: value.value if isinstance(value, Enum) else value
            for key, value in data.items()}


def is_attempt_locked(attempt) -> bool:
    if attempt is None:
        return False
    data = to_dict(attempt)
    return data.get("locked_at") is not None or data.get(WRONG_COUNT, 0) >= MAX_WRONG


def to_date(value) -> date:
    """SQLite 取出的日期可能是文字，統一轉成 date。"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise RuleError(400, "日期格式必須是 YYYY-MM-DD") from None


def clean_last4(text) -> str:
    """全形轉半形、去空白、轉大寫，並確認是 4 個英數字。"""
    text = unicodedata.normalize("NFKC", str(text or "")).strip().upper()
    if not re.fullmatch(r"[0-9A-Z]{4}", text):
        raise RuleError(400, "請輸入證件或卡號末 4 碼（英文或數字）")
    return text


def hash_answer(text) -> str:
    """把末 4 碼轉成 HMAC-SHA256，資料庫不存原文。

    storage 看到共同前綴，便知道答案已雜湊，不會再雜湊一次。
    """
    normalized = clean_last4(text)
    digest = hmac.new(
        HMAC_KEY.encode("utf-8"),
        normalized.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return HMAC_ANSWER_PREFIX + digest


def check_lost_date(item: dict, claim: dict) -> None:
    """遺失日必須落在拾獲日前 30 天內。"""
    lost, found = to_date(claim.get("lost_date")), to_date(item[FOUND_DATE])
    if not found - timedelta(days=MAX_LOST_DAYS) <= lost <= found:
        raise RuleError(400, f"遺失日必須在拾獲日之前 {MAX_LOST_DAYS} 天內")


# ---------- Strategy 模式：每種物品分類各有一套規則 ----------
class ItemStrategy(ABC):
    label: str          # 顯示名稱
    keep_days: int      # 管理室保管天數
    allow_photo: bool   # 是否可以上傳公開照片
    photo_rule: str     # 給管理員看的拍照說明

    def prepare_answer(self, answer: str | None) -> str | None:
        """上架時處理驗證答案。預設原樣保存，供管理員現場核對。"""
        return answer

    @abstractmethod
    def next_status(self) -> str:
        """認領通過後，物品要進入的狀態。"""

    @abstractmethod
    def verify(self, item: dict, claim: dict, attempt=None) -> ClaimResult:
        """檢查住戶填寫的認領資料。"""


class IdCardStrategy(ItemStrategy):
    label = "證件/票卡"
    keep_days = 3
    allow_photo = False
    photo_rule = "禁止上傳公開照片，避免個資外洩"

    def next_status(self):
        return PENDING_REVIEW

    def prepare_answer(self, answer):
        return hash_answer(answer)  # 證件末 4 碼只存雜湊

    def verify(self, item, claim, attempt=None):
        expected = item.get("verification_answer")
        actual = hash_answer(claim.get("verification_answer"))
        if isinstance(expected, str) and hmac.compare_digest(actual, expected):
            attempt_changes = None if attempt is None else {WRONG_COUNT: 0, "locked": False}
            return ClaimResult(
                True,
                200,
                "認領申請已送出，請等待管理員審核；審核通過後，請攜帶本人證件至管理室核對領取",
                {"status": self.next_status(), WRONG_COUNT: 0},
                attempt_changes=attempt_changes,
            )

        current_wrong = to_dict(attempt).get(WRONG_COUNT, 0) if attempt is not None else 0
        wrong = current_wrong + 1
        if wrong >= MAX_WRONG:
            return ClaimResult(
                False,
                409,
                f"已連續答錯 {MAX_WRONG} 次，此帳號已鎖定此物品，不影響其他住戶，請洽管理室解除鎖定",
                {},
                attempt_changes={WRONG_COUNT: wrong, "locked": True},
            )
        return ClaimResult(
            False,
            400,
            f"末 4 碼不正確，還可以再試 {MAX_WRONG - wrong} 次",
            {},
            attempt_changes={WRONG_COUNT: wrong, "locked": False},
        )


class ValuableStrategy(ItemStrategy):
    label = "3C/貴重品"
    keep_days = 7
    allow_photo = True
    photo_rule = "只拍外觀輪廓，不要拍到可供核對的特徵"

    def next_status(self):
        return PENDING_REVIEW

    def verify(self, item, claim, attempt=None):
        check_lost_date(item, claim)
        if not (claim.get("detail") or "").strip():
            raise RuleError(400, "請填寫物品的特徵細節")
        return ClaimResult(True, 200, "認領申請已送出，請等待管理員審核；審核通過後，請攜帶本人證件至管理室核對領取",
                           {"status": self.next_status()})


class GeneralStrategy(ItemStrategy):
    label = "一般雜物"
    keep_days = 14
    allow_photo = True
    photo_rule = "可直接拍照上架"

    def next_status(self):
        return PENDING_REVIEW

    def verify(self, item, claim, attempt=None):
        check_lost_date(item, claim)
        return ClaimResult(True, 200, "認領申請已送出，請等待管理員審核；審核通過後，請攜帶本人證件至管理室核對領取",
                           {"status": self.next_status()})


# 分類代碼（與 models.py 的 ItemCategory 相同）-> 策略。新增分類時，寫一個類別並在這裡加一行即可
STRATEGIES = {
    "document": IdCardStrategy(),
    "valuable": ValuableStrategy(),
    "misc": GeneralStrategy(),
}


def get_strategy(category: str) -> ItemStrategy:
    if isinstance(category, Enum):
        category = category.value
    if category not in STRATEGIES:
        raise RuleError(400, "沒有這個物品分類")
    return STRATEGIES[category]


# ---------- 上架與照片 ----------
def check_photo_allowed(category: str) -> None:
    strategy = get_strategy(category)
    if not strategy.allow_photo:
        raise RuleError(400, f"{strategy.label}{strategy.photo_rule}")


def prepare_new_item(data, today: date | None = None) -> dict:
    """檢查上架資料，回傳可以交給 storage.create_item() 的內容。"""
    item = to_dict(data)
    strategy = get_strategy(item["category"])
    if to_date(item.get(FOUND_DATE)) > (today or date.today()):
        raise RuleError(400, "拾獲日不可以是未來日期")
    if item.get(IMAGE_URL):
        check_photo_allowed(item["category"])

    item["verification_answer"] = strategy.prepare_answer(item.get("verification_answer"))
    item.update({"status": STORED, WRONG_COUNT: 0})  # 不接受前端自行指定狀態
    return item


# ---------- 認領 ----------
def count_active_claims(claims: list, claimant_id: int) -> int:
    return len(list(filter(
        lambda c: c["claimant_id"] == claimant_id and c["status"] == CLAIM_PENDING,
        map(to_dict, claims))))


def claim_note(claim: dict) -> str | None:
    """把遺失日和特徵寫成一段備註，存進 claims.note 供管理員核對。"""
    parts = []
    if claim.get("lost_date"):
        parts.append(f"遺失日：{to_date(claim['lost_date'])}")
    if claim.get("detail"):
        parts.append(f"特徵：{claim['detail'].strip()}")
    return "；".join(parts) or None


def submit_claim(item, claim, claimant_id: int, all_claims: list, attempt=None) -> ClaimResult:
    """住戶認領。claimant_id 必須取自登入帳號，不可由使用者自行填寫。"""
    item, claim = to_dict(item), to_dict(claim)
    if item["status"] == LOCKED:
        raise RuleError(409, "這件物品已鎖定，請洽管理室")
    if item["status"] != STORED:
        raise RuleError(409, "這件物品目前無法認領")
    if is_attempt_locked(attempt):
        raise RuleError(409, "您已因多次答錯被鎖定此物品，請洽管理室解除鎖定")
    if count_active_claims(all_claims, claimant_id) >= MAX_ACTIVE_CLAIMS:
        raise RuleError(409, f"每戶同時最多 {MAX_ACTIVE_CLAIMS} 筆進行中的認領")
    if len(claim.get("detail") or "") > MAX_DETAIL_LENGTH:
        raise RuleError(400, f"特徵細節最多 {MAX_DETAIL_LENGTH} 字")

    result = get_strategy(item["category"]).verify(item, claim, attempt=attempt)
    # 不保存住戶輸入的末 4 碼，只留下是否通過的紀錄
    result.claim = {"item_id": item["id"], "claimant_id": claimant_id, "note": claim_note(claim)}
    return result


# ---------- 管理員操作 ----------
def change_status(item, new_status: str) -> dict:
    """管理員結案、退回、解鎖或移交，回傳物品要更新的欄位。"""
    item = to_dict(item)
    # 待審核、待領取、鎖定只能由認領流程產生，管理員不能手動指定
    if new_status not in CLAIM_RESULT:
        raise RuleError(409, "不能手動改成這個狀態")
    if new_status not in TRANSITIONS[item["status"]]:
        raise RuleError(409, f"不能從 {item['status']} 改成 {new_status}")

    changes = {"status": new_status}
    if new_status == STORED:  # 退回或解鎖：錯誤次數歸零，重新開放
        changes[WRONG_COUNT] = 0
    return changes


def find_pending_claim(item_claims: list) -> dict | None:
    """找出這件物品進行中的認領，管理員改狀態時要一起更新。"""
    return next((c for c in map(to_dict, item_claims) if c["status"] == CLAIM_PENDING), None)


def cancel_claim(item, item_claims: list, claimant_id: int) -> tuple[dict, int]:
    """取消本人仍在審核中的認領，並將物品退回保管中。"""
    item = to_dict(item)
    if item["status"] not in {PENDING_REVIEW, PENDING_PICKUP}:
        raise RuleError(409, "這件物品目前沒有可取消的認領申請")
    pending = find_pending_claim(item_claims)
    if pending is None:
        raise RuleError(409, "找不到進行中的認領紀錄")
    if pending["claimant_id"] != claimant_id:
        raise RuleError(403, "您只能取消自己送出的認領申請")
    return {"status": STORED, WRONG_COUNT: 0}, pending["id"]


def check_deletable(item, item_claims: list, item_attempts=None) -> None:
    """只有還沒人認領過的誤建紀錄可以刪除。"""
    if to_dict(item)["status"] != STORED or item_claims or item_attempts:
        raise RuleError(409, "已有認領紀錄或已結案，不能刪除")


# ---------- 篩選與排序（lambda） ----------
def days_left(item, today: date | None = None) -> int:
    """剩餘保管天數，負數代表已逾期。"""
    item = to_dict(item)
    deadline = to_date(item[FOUND_DATE]) + timedelta(days=get_strategy(item["category"]).keep_days)
    return (deadline - (today or date.today())).days


def overdue_items(items: list, today: date | None = None) -> list[dict]:
    """所有未結案的逾期物品，逾期最久的在前。認領後沒來領的也會列出。"""
    overdue = filter(lambda i: i["status"] not in FINISHED and days_left(i, today) < 0,
                     map(to_dict, items))
    return sorted(overdue, key=lambda i: days_left(i, today))


def filter_items(items: list, category: str | None = None,
                 status: str | None = None, keyword: str | None = None) -> list[dict]:
    """依分類、狀態、關鍵字篩選，最近拾獲的在前。"""
    items = map(to_dict, items)
    if category:
        items = filter(lambda i: i["category"] == category, items)
    if status:
        items = filter(lambda i: i["status"] == status, items)
    if keyword:
        items = filter(lambda i: keyword.lower() in f"{i['name']} {i['location']}".lower(), items)
    return sorted(items, key=lambda i: to_date(i[FOUND_DATE]), reverse=True)


# ---------- 自動配對（選用功能，整段刪除不影響其他部分） ----------
MATCH_MIN_SCORE = 50


def similar(a: str | None, b: str | None) -> bool:
    """其中一方包含另一方就算相似，例如「電梯」和「A 棟電梯口」。"""
    a, b = (a or "").strip().lower(), (b or "").strip().lower()
    return bool(a and b) and (a in b or b in a)


def match_score(report: dict, item: dict) -> int:
    """計算遺失登記與拾獲物的相似度，滿分 100。"""
    gap = (to_date(item[FOUND_DATE]) - to_date(report["lost_date"])).days
    if gap < 0:  # 還沒遺失就被撿到，不可能是同一件
        return 0
    score = 40 if report["category"] == item["category"] else 0
    score += 20 if similar(report.get("color"), f"{item['name']} {item['description']}") else 0
    score += 20 if similar(report.get("lost_place"), item["location"]) else 0
    score += max(0, 20 - gap)  # 日期越接近分數越高
    return score


def find_matches(report: dict, items: list, limit: int = 3) -> list[dict]:
    """回傳最可能的幾件，格式為 [{"item_id": 1, "score": 95}, ...]。"""
    scored = [{"item_id": i["id"], "score": match_score(report, i)}
              for i in map(to_dict, items) if i["status"] == STORED]
    good = filter(lambda m: m["score"] >= MATCH_MIN_SCORE, scored)
    return sorted(good, key=lambda m: m["score"], reverse=True)[:limit]
