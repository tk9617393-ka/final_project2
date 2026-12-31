# 社區失物招領：完整規格

【新增】= B 還沒有、需要補上。【建議】= 尚未定案，請全組確認。其餘是 A 或 B 已經在用的名稱。

# 第一部分：統一名稱（全組）

## 1. 物品分類 `category`

| 名稱 | 顯示文字 | 保管 | 公開照片 | 認領後狀態 |
|---|---|---|---|---|
| `document` | 證件／票卡 | 3 天 | 禁止 | `pending_pickup` |
| `valuable` | 3C／貴重品 | 7 天 | 只拍外觀 | `pending_review` |
| `misc` | 一般雜物 | 14 天 | 可以 | `pending_pickup` |

## 2. 物品狀態 `items.status`

| 名稱 | 顯示文字 | 下一步可以變成 |
|---|---|---|
| `stored` | 保管中 | `pending_review`、`pending_pickup`、`locked`、`closed` |
| `pending_review` | 待審核 | `claimed`、`stored`、`closed` |
| `pending_pickup`【新增】 | 待領取 | `claimed`、`stored`、`closed` |
| `locked`【新增】 | 已鎖定 | `stored`、`closed` |
| `claimed` | 已領回 | 不能再改 |
| `closed` | 已移交警局 | 不能再改 |

## 3. 其他固定值

- 認領狀態 `claims.status`：`pending` 進行中、`approved` 已通過、`rejected` 未通過
- 角色 `role`：`resident` 住戶、`admin` 管理員

## 4. 企劃舊名稱對照

| 企劃 | 統一用 |
|---|---|
| `id_card` | `document` |
| `general` | `misc` |
| `handed_over` | `closed` |
| `lost_items` 資料表 | `items` |
| `secret_answer_hash` | `verification_answer` |

## 5. 資料表欄位

| 資料表 | 欄位 |
|---|---|
| `users` | `id`、`username`、`password_hash`、`display_name`、`role`、`created_at`、`unit`【建議，顯示戶號用】 |
| `items` | `id`、`name`、`category`、`description`、`location`、`reporter_id`、`verification_question`、`verification_answer`、`status`、`created_at`、`updated_at`、`found_date`【新增】、`wrong_count`【新增】、`image_url`【新增】 |
| `claims` | `id`、`item_id`、`claimant_id`、`note`、`verification_answer`、`status`、`created_at`、`reviewed_at` |
| `action_logs` | `id`、`actor_id`、`item_id`、`action`、`detail`、`created_at` |

## 6. 認領表單送出的欄位

- `document`：`verification_answer`（末 4 碼）
- `valuable`：`lost_date`、`detail`（特徵細節）
- `misc`：`lost_date`

## 7. API 網址

| 功能 | 網址 | 權限 |
|---|---|---|
| 登入 | `POST /api/login` | 不需登入 |
| 登出、我的資料 | `POST /api/logout`、`GET /api/me` | 登入 |
| 上傳照片 | `POST /api/upload` | 管理員 |
| 物品清單、單筆【建議】 | `GET /api/items`、`GET /api/items/{item_id}` | 登入 |
| 上架【建議】 | `POST /api/items` | 管理員 |
| 修改、刪除【建議】 | `PATCH /api/items/{item_id}`、`DELETE /api/items/{item_id}` | 管理員 |
| 認領【建議】 | `POST /api/items/{item_id}/claims` | 住戶 |
| 改狀態【建議】 | `PATCH /api/items/{item_id}/status` | 管理員 |
| 逾期清單【建議】 | `GET /api/items/overdue`（要寫在 `{item_id}` 前面） | 管理員 |

## 8. 格式、錯誤碼與測試帳號

- 日期一律 `YYYY-MM-DD`；名稱一律英文小寫加底線，中文只用在畫面。
- `400` 內容不符規則、`401` 未登入、`403` 沒有權限、`404` 找不到、`409` 狀態衝突、`422` 欄位格式錯誤。
- 錯誤訊息為 `{"detail": "中文說明"}`；`422` 由 FastAPI 自動產生，`detail` 是清單。
- 測試帳號【建議】：`admin`、`a501`、`b302`，都存在 B 的 `users` 表，密碼由 A、B 講好同一組。
- A 的 `requirements.txt` 目前是空的，請補上套件，包含 `python-multipart`。

# 第二部分：程式串接（A、B、D）


`service.py` 不碰資料庫也不碰 HTTP。`main.py` 用 `storage.py` 取出紀錄，交給 `service.py` 判斷，再把結果存回去。`ItemRecord`、`ClaimRecord` 可以直接傳進來。

## 給 B：需要新增的部分

這些名稱都集中在 `service.py` 開頭的「等 B 新增的欄位與狀態」。你想用別的名稱，改那裡就好。

| 位置 | 新增 | 說明 |
|---|---|---|
| `items` 欄位 | `found_date`（日期，必填） | 拾獲日，用來算逾期 |
| `items` 欄位 | `wrong_count`（int，預設 0） | 連續答錯次數 |
| `items` 欄位 | `image_url`（文字，可空） | 公開照片網址 |
| `items.status` | `pending_pickup`、`locked` | 待領取、已鎖定 |

- `ItemCreate`、`ItemUpdate`、`ItemRecord`、`ItemResponse`、`ItemStatus`、`items` 資料表和 CHECK 都要一起改。改完刪掉舊的 `lost_found.db`，再重新啟動。
- 分類為 `document` 的示範資料，`verification_answer` 要存末 4 碼的雜湊，例如 `hash_answer("1234")` 的結果。目前的「透明」和「J」永遠驗證不過。
- 悠遊卡照企劃屬於票卡，分類應該是 `document`。
- `users` 目前沒有戶號。`service.py` 用 `claimant_id` 計算每戶的認領數，所以一戶請只開一個帳號；畫面要顯示戶號的話，需要再加 `unit`。

## 給 A：每支 API 要呼叫的函式

| 動作 | 呼叫 | 回傳 |
|---|---|---|
| 上架 | `prepare_new_item(data)` | 交給 `storage.create_item()` |
| 指定照片前 | `check_photo_allowed(category)` | 無，不允許時丟出錯誤 |
| 清單 | `filter_items(items, category, status, keyword)` | 排序後的清單 |
| 住戶認領 | `submit_claim(item, claim, claimant_id, all_claims)` | `ClaimResult` |
| 管理員改狀態 | `change_status(item, new_status)` | 交給 `storage.update_item()` |
| 刪除前 | `check_deletable(item, item_claims)` | 無，不允許時丟出錯誤 |
| 逾期清單 | `overdue_items(items)` | 逾期最久的在前 |
| 自動配對（選用） | `find_matches(report, items)` | `[{"item_id", "score"}]` |

規則錯誤統一轉成 HTTP 回應：

```python
@app.exception_handler(service.RuleError)
async def handle_rule_error(request, exc):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})
```

認領。`claim` 的內容是 `{"verification_answer", "lost_date", "detail"}`，依分類填需要的欄位。**答錯也要先存檔再回傳錯誤**，否則次數不會累計，鎖定就會失效：

```python
result = service.submit_claim(item, claim, user_id, storage.list_claims())
storage.update_item(item_id, result.item_changes)
saved = storage.create_claim(result.claim)
if not result.ok:
    storage.update_claim_status(saved.id, service.CLAIM_REJECTED)
    raise HTTPException(result.status_code, result.message)
```

管理員改狀態，進行中的認領要一起更新：

```python
storage.update_item(item_id, service.change_status(item, new_status))
pending = service.find_pending_claim(storage.list_claims(item_id))
if pending:
    storage.update_claim_status(pending["id"], service.CLAIM_RESULT[new_status])
```

其他注意事項：

- `user_id` 必須取自登入帳號，不能由前端傳入。
- `filter_items()` 和 `overdue_items()` 的結果含有 `verification_answer`，回傳前端時要加 `response_model=list[ItemResponse]`。
- 認領的 `note` 含有物品特徵，只能給管理員看。
- 一般的修改物品 API 不要接受 `status`，改狀態一律走 `change_status()`。

## 需要全組確認

1. **貴重品終審：** 企劃寫「現場終審」，所以管理員通過後直接 `claimed`，不經過 `pending_pickup`。
2. **鎖定後怎麼辦：** 企劃沒寫，目前由管理員改回 `stored` 解鎖。
3. **退回認領：** 審核不通過或沒來領，由管理員改回 `stored`，該筆認領變成 `rejected`。
4. **雜湊範圍：** 只有證件的末 4 碼會雜湊。貴重品和雜物的答案保留原文，因為管理員現場要看得到才能核對。
