export function openClaimModal(item, user) {
  const dialog = document.getElementById("claim-dialog");
  const name = document.getElementById("claim-item-name");
  const unit = document.getElementById("claim-user-unit");
  const fields = document.getElementById("claim-fields");
  name.textContent = item.name;
  unit.textContent = user.unit || user.username;
  fields.dataset.category = item.category;
  fields.dataset.itemId = String(item.id);
  fields.innerHTML = "";

  if (item.category === "document") {
    fields.innerHTML = `
      <label>證件／卡號末 4 碼
        <input name="verification_answer" minlength="4" maxlength="4" pattern="[0-9A-Za-z０-９Ａ-Ｚａ-ｚ]{4}" required placeholder="例如 1234">
      </label>
      <p class="claim-hint">輸入末 4 碼（全形／小寫皆可），連錯 3 次將鎖定您的帳號（不影響其他住戶）。</p>`;
  } else if (item.category === "valuable") {
    fields.innerHTML = `
      <label>遺失日期
        <input name="lost_date" type="date" required>
      </label>
      <label>特徵細節
        <textarea name="detail" maxlength="500" rows="3" required placeholder="描述外觀、配件、刻印或辨識特徵"></textarea>
      </label>
      <p class="claim-hint">填寫遺失日期與非照片可見特徵細節，送出後由管理員核對審核。</p>`;
  } else {
    fields.innerHTML = `
      <label>遺失日期
        <input name="lost_date" type="date" required>
      </label>
      <label>補充特徵（選填）
        <textarea name="detail" maxlength="500" rows="3" placeholder="可補充照片看不到的辨識特徵"></textarea>
      </label>
      <p class="claim-hint">填寫遺失日期（若有非照片可見特徵可一併補充），送出後由管理員審核。</p>`;
  }

  const lostDate = fields.querySelector('input[name="lost_date"]');
  if (lostDate) {
    const today = new Date();
    const foundDate = new Date(`${item.found_date}T00:00:00`);
    const lowerDate = new Date(foundDate);
    lowerDate.setDate(lowerDate.getDate() - 30);
    const formatDate = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
    lostDate.max = item.found_date;
    lostDate.min = formatDate(lowerDate);
    lostDate.max = lostDate.max < formatDate(today) ? lostDate.max : formatDate(today);
  }

  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}
