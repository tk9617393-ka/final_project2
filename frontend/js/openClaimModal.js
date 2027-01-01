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
        <input name="verification_answer" minlength="4" maxlength="4" pattern="[0-9A-Za-z]{4}" required placeholder="例如 1234">
      </label>
      <p class="claim-hint">輸入錯誤達 3 次將自動鎖定物品。</p>`;
  } else if (item.category === "valuable") {
    fields.innerHTML = `
      <label>遺失日期
        <input name="lost_date" type="date" required>
      </label>
      <label>特徵細節
        <textarea name="detail" maxlength="500" rows="3" required placeholder="描述外觀、配件、刻印或辨識特徵"></textarea>
      </label>
      <p class="claim-hint">送出後將由管理員現場終審。</p>`;
  } else {
    fields.innerHTML = `
      <label>遺失日期
        <input name="lost_date" type="date" required>
      </label>
      <p class="claim-hint">將直接帶入目前登入戶號登記，請至管理室現場核對領取。</p>`;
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
