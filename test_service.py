"""service.py 的測試。執行：python -m pytest test_service.py -v"""

from datetime import date

import pytest

import service as s

TODAY = date(2027, 1, 3)


def new_item(category="misc", **changes):
    data = {"id": 1, "name": "深藍色雨傘", "category": category, "description": "三折傘",
            "location": "A 棟電梯口", "found_date": "2027-01-02",
            "verification_answer": "12A4" if category == "document" else None}
    return s.prepare_new_item(data | changes, TODAY)


def claim(item, user=5, claims=None, **data):
    """送出認領，並模擬 main.py 把結果存回資料庫。"""
    claims = [] if claims is None else claims
    data = {"lost_date": "2027-01-01", "detail": "背面有貼紙"} | data
    result = s.submit_claim(item, data, user, claims)
    item.update(result.item_changes)
    claims.append(result.claim | {"status": s.CLAIM_PENDING if result.ok else s.CLAIM_REJECTED})
    return result


def error_code(func, *args, **kwargs):
    with pytest.raises(s.RuleError) as error:
        func(*args, **kwargs)
    return error.value.status_code


# ---------- 上架 ----------
def test_document_answer_is_hashed_but_others_are_kept():
    assert "12A4" not in str(new_item("document"))
    assert new_item("valuable", verification_answer="小熊")["verification_answer"] == "小熊"


def test_hash_format_matches_storage():
    # storage.hash_answer("1234") 的結果；開頭少了 sha256$ 會被 storage 重複雜湊
    assert s.hash_answer("1234") == (
        "sha256$03ac674216f3e15c761ee1a5e255f067953623c8b388b4459e13f978d7c846f4")


def test_new_item_always_starts_as_stored():
    assert new_item(status=s.CLAIMED)["status"] == s.STORED


@pytest.mark.parametrize("category, changes", [
    ("misc", {"found_date": "2027-01-04"}),       # 未來日期
    ("misc", {"found_date": "昨天"}),
    ("unknown", {}),
    ("document", {"verification_answer": "123"}),
    ("document", {"image_url": "/uploads/a.jpg"}),    # 證件禁止公開照片
])
def test_bad_new_item_returns_400(category, changes):
    assert error_code(new_item, category, **changes) == 400


# ---------- 三種策略 ----------
@pytest.mark.parametrize("category, status", [
    ("document", s.PENDING_PICKUP),
    ("valuable", s.PENDING_REVIEW),
    ("misc", s.PENDING_PICKUP),
])
def test_each_category_goes_to_its_own_status(category, status):
    item = new_item(category)
    result = claim(item, verification_answer="１２ａ４")  # 全形與小寫也能通過
    assert result.ok
    assert item["status"] == status
    assert "１２ａ４" not in str(result.claim)  # 認領紀錄不保存末 4 碼


def test_wrong_last4_three_times_locks_item_until_admin_unlocks():
    item = new_item("document")
    codes = [claim(item, verification_answer="0000").status_code for _ in range(3)]
    assert codes == [400, 400, 409]
    assert item["status"] == s.LOCKED
    assert error_code(claim, item, verification_answer="12A4") == 409

    item.update(s.change_status(item, s.STORED))
    assert claim(item, verification_answer="12A4").ok


def test_valuable_requires_detail():
    assert error_code(claim, new_item("valuable"), detail=" ") == 400
    assert error_code(claim, new_item("valuable"), detail="長" * 501) == 400


@pytest.mark.parametrize("lost_date, ok", [
    ("2027-01-02", True), ("2026-12-03", True),    # 當天、剛好 30 天
    ("2027-01-03", False), ("2026-12-02", False),  # 晚於拾獲日、超過 30 天
    (None, False),
])
def test_lost_date_range(lost_date, ok):
    if ok:
        assert claim(new_item(), lost_date=lost_date).ok
    else:
        assert error_code(claim, new_item(), lost_date=lost_date) == 400


def test_new_category_only_needs_one_class(monkeypatch):
    class KeyStrategy(s.GeneralStrategy):
        label, keep_days = "鑰匙", 5

    monkeypatch.setitem(s.STRATEGIES, "key", KeyStrategy())
    item = new_item("key")
    assert claim(item).ok
    assert s.days_left(item, TODAY) == 4


# ---------- 認領限制與狀態流程 ----------
def test_each_user_can_hold_two_active_claims():
    claims = []
    claim(new_item(id=1), claims=claims)
    claim(new_item(id=2), claims=claims)
    assert error_code(claim, new_item(id=3), claims=claims) == 409
    assert claim(new_item(id=3), user=6, claims=claims).ok


def test_failed_claims_do_not_use_up_quota():
    claims = []
    item = new_item("document")
    claim(item, claims=claims, verification_answer="0000")
    claim(item, claims=claims, verification_answer="0000")
    assert claim(item, claims=claims, verification_answer="12A4").ok


def test_claimed_item_cannot_be_claimed_again():
    item = new_item()
    claim(item)
    assert error_code(claim, item, user=6) == 409


def test_admin_can_close_or_reject():
    item, claims = new_item("valuable"), []
    claim(item, claims=claims)
    assert s.find_pending_claim(claims)["note"] == "遺失日：2027-01-01；特徵：背面有貼紙"
    assert s.change_status(item, s.CLAIMED) == {"status": s.CLAIMED}
    assert s.change_status(item, s.STORED) == {"status": s.STORED, "wrong_count": 0}


@pytest.mark.parametrize("old, new", [
    (s.STORED, s.CLAIMED),            # 跳關
    (s.CLAIMED, s.STORED),            # 逆轉已結案
    (s.CLOSED, s.CLAIMED),
    (s.LOCKED, s.CLAIMED),
    (s.STORED, s.PENDING_PICKUP),     # 只能由認領流程產生
])
def test_illegal_transition_returns_409(old, new):
    assert error_code(s.change_status, new_item() | {"status": old}, new) == 409


def test_delete_only_untouched_item():
    item, claims = new_item(), []
    s.check_deletable(item, claims)
    claim(item, claims=claims)
    item.update(s.change_status(item, s.STORED))  # 即使退回保管中，仍有認領紀錄
    assert error_code(s.check_deletable, item, claims) == 409


# ---------- 篩選、逾期、配對 ----------
def test_overdue_includes_abandoned_claims_but_not_closed():
    old = {"found_date": "2026-12-01"}
    items = [new_item(id=1, found_date="2026-12-19"), new_item(id=2, **old),
             new_item(id=3, **old) | {"status": s.CLAIMED},
             new_item(id=4, found_date="2026-12-10") | {"status": s.PENDING_PICKUP},
             new_item(id=5, found_date="2026-12-20")]  # 今天是最後一天，還沒逾期
    assert [i["id"] for i in s.overdue_items(items, TODAY)] == [2, 4, 1]


def test_filter_and_sort():
    items = [new_item(id=1, found_date="2026-12-30"), new_item(id=2),
             new_item("valuable", id=3, name="手機")]
    assert [i["id"] for i in s.filter_items(items, category="misc")] == [2, 1]
    assert [i["id"] for i in s.filter_items(items, keyword="手機")] == [3]


def test_find_matches_ranks_best_first():
    report = {"category": "misc", "color": "藍", "lost_place": "電梯", "lost_date": "2027-01-01"}
    items = [new_item(id=1, name="紅色雨傘", location="停車場"), new_item(id=2),
             new_item(id=3, found_date="2026-12-31"),         # 比遺失日早撿到
             new_item(id=4) | {"status": s.CLAIMED}]
    assert s.find_matches(report, items) == [{"item_id": 2, "score": 99}, {"item_id": 1, "score": 59}]
