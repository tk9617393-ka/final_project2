export function renderItemList(container, items, options) {
  const categoryLabels = { document: "證件票卡", valuable: "3C 貴重品", misc: "一般雜物" };
  const statusLabels = {
    stored: "保管中",
    pending_review: "待審核",
    pending_pickup: "待領取",
    locked: "已鎖定",
    claimed: "已領回",
    closed: "已結案",
  };
  const baseUrl = window.location.port === "8000" ? "" : "http://127.0.0.1:8000";

  if (!items.length) {
    container.innerHTML = `<div class="empty-state">目前沒有符合條件的失物。</div>`;
    return;
  }

  container.innerHTML = items.map((item) => {
    let photoHtml;
    if (item.category === "document") {
      photoHtml = `<div class="document-placeholder"><span>個資保護：禁止公開照片</span></div>`;
    } else if (item.image_url) {
      const imageUrl = item.image_url.startsWith("http") ? item.image_url : `${baseUrl}${item.image_url}`;
      photoHtml = `<img class="item-image" src="${imageUrl}" alt="${item.name}" loading="lazy">`;
      if (item.category === "valuable") {
        photoHtml = `<div class="valuable-placeholder">${photoHtml}<small>僅顯示外觀輪廓</small></div>`;
      }
    } else {
      photoHtml = `<div class="valuable-placeholder">${item.category === "valuable" ? "無公開照片（僅顯示外觀輪廓）" : "尚未提供照片"}</div>`;
    }

    const overdue = item.days_left !== null && item.days_left < 0;
    const deadlineText = item.keep_days === null || item.keep_days === undefined
      ? ""
      : `${overdue ? "已逾期" : `剩餘 ${item.days_left} 天`}（保管 ${item.keep_days} 天）`;

    let actions = "";
    if (options.isResident && item.status === "stored") {
      actions += `<button class="button button-primary claim-button" data-item-id="${item.id}" type="button">我要認領</button>`;
    }

    if (options.isAdmin) {
      if (item.status === "stored" && !options.adminInteractedIds?.has(item.id)) {
        actions += `<button class="button button-danger delete-button" data-item-id="${item.id}" type="button">刪除</button>`;
      }
      if (item.status === "pending_review") {
        actions += `<button class="button button-success status-button" data-item-id="${item.id}" data-status="claimed" type="button">審核通過／領回</button>`;
        actions += `<button class="button button-secondary status-button" data-item-id="${item.id}" data-status="stored" type="button">退回保管中</button>`;
        actions += `<button class="button button-warning status-button" data-item-id="${item.id}" data-status="closed" type="button">移交警局</button>`;
      }
      if (item.status === "pending_pickup") {
        actions += `<button class="button button-success status-button" data-item-id="${item.id}" data-status="claimed" type="button">核對完成／領回</button>`;
        actions += `<button class="button button-secondary status-button" data-item-id="${item.id}" data-status="stored" type="button">退回保管中</button>`;
        actions += `<button class="button button-warning status-button" data-item-id="${item.id}" data-status="closed" type="button">逾期移交警局</button>`;
      }
      if (item.status === "locked") {
        actions += `<button class="button button-secondary status-button" data-item-id="${item.id}" data-status="stored" type="button">解鎖／重新開放</button>`;
        actions += `<button class="button button-warning status-button" data-item-id="${item.id}" data-status="closed" type="button">移交警局</button>`;
      }
    }

    return `
      <article class="item-card">
        <div class="item-photo">${photoHtml}</div>
        <div class="item-body">
          <div class="item-tags">
            <span class="category-tag ${item.category}">${categoryLabels[item.category]}</span>
            <span class="status-tag ${item.status}">${statusLabels[item.status]}</span>
          </div>
          <h3>${item.name}</h3>
          <div class="item-meta">
            <span><strong>拾獲日期：</strong>${item.found_date}</span>
            <span><strong>保管期限：</strong><span class="${overdue ? "overdue" : ""}">${deadlineText || "已結案"}</span></span>
            <span><strong>拾獲地點：</strong>${item.location}</span>
            <span><strong>描述：</strong>${item.description}</span>
          </div>
          ${actions ? `<div class="item-actions">${actions}</div>` : ""}
        </div>
      </article>`;
  }).join("");

  container.querySelectorAll(".item-image").forEach((image) => {
    image.addEventListener("error", () => {
      const holder = image.closest(".item-photo");
      if (holder) {
        holder.innerHTML = `<div class="image-fallback">圖片載入失敗<br>請稍後再試或聯絡管理室</div>`;
      }
    }, { once: true });
  });
}
