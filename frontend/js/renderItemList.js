export function renderItemList(container, items, options) {
  const categoryLabels = { document: "證件票卡", valuable: "3C 貴重品", misc: "一般雜物" };
  const statusLabels = {
    stored: "保管中",
    pending_review: "待管理員審核",
    pending_pickup: "待領取",
    locked: "整件已鎖定",
    claimed: "已領回",
    closed: "已移交警局",
  };
  const baseUrl = window.location.port === "8000"
    ? window.location.origin
    : window.location.protocol === "file:"
      ? "http://127.0.0.1:8000"
      : `${window.location.protocol}//${window.location.hostname}:8000`;

  if (!items.length) {
    const emptyState = document.createElement("div");
    emptyState.className = "empty-state";
    emptyState.textContent = "目前沒有符合條件的失物。";
    container.replaceChildren(emptyState);
    return;
  }

  const createActionButton = (className, label, item, attributes = {}) => {
    const button = document.createElement("button");
    button.className = `button ${attributes.variant || "button-secondary"} ${className}`;
    button.type = "button";
    button.dataset.itemId = String(item.id);
    button.textContent = label;
    if (attributes.status) button.dataset.status = attributes.status;
    if (attributes.disabled) button.disabled = true;
    if (attributes.title) button.title = attributes.title;
    if (attributes.ariaLabel) button.setAttribute("aria-label", attributes.ariaLabel);
    return button;
  };

  const cards = items.map((item) => {
    const lockedForMe = options.isResident && item.locked_for_me === true;
    const hasMyPendingClaim = options.isResident
      && item.claimed_by_me === true
      && ["pending_review", "pending_pickup"].includes(item.status);
    const overdue = item.days_left !== null && item.days_left < 0;
    const deadlineText = item.keep_days === null || item.keep_days === undefined
      ? ""
      : `${overdue ? "已逾期" : `剩餘 ${item.days_left} 天`}（保管 ${item.keep_days} 天）`;

    const card = document.createElement("article");
    card.className = "item-card";

    const photo = document.createElement("div");
    photo.className = "item-photo";
    if (item.category === "document") {
      const placeholder = document.createElement("div");
      placeholder.className = "document-placeholder";
      const message = document.createElement("span");
      message.textContent = "個資保護：禁止公開照片";
      placeholder.append(message);
      photo.append(placeholder);
    } else if (item.image_url) {
      const image = document.createElement("img");
      image.className = "item-image";
      image.src = item.image_url.startsWith("http") ? item.image_url : `${baseUrl}${item.image_url}`;
      image.alt = item.name == null ? "失物照片" : String(item.name);
      image.loading = "lazy";
      image.addEventListener("error", () => {
        const fallback = document.createElement("div");
        fallback.className = "image-fallback";
        fallback.append("圖片載入失敗", document.createElement("br"), "請稍後再試或聯絡管理室");
        photo.replaceChildren(fallback);
      }, { once: true });

      if (item.category === "valuable") {
        const wrapper = document.createElement("div");
        wrapper.className = "valuable-placeholder";
        const note = document.createElement("small");
        note.textContent = "僅顯示外觀輪廓";
        wrapper.append(image, note);
        photo.append(wrapper);
      } else {
        photo.append(image);
      }
    } else {
      const placeholder = document.createElement("div");
      placeholder.className = "valuable-placeholder";
      placeholder.textContent = item.category === "valuable"
        ? "無公開照片（僅顯示外觀輪廓）"
        : "尚未提供照片";
      photo.append(placeholder);
    }

    const body = document.createElement("div");
    body.className = "item-body";

    const tags = document.createElement("div");
    tags.className = "item-tags";
    const categoryTag = document.createElement("span");
    categoryTag.className = `category-tag ${item.category}`;
    categoryTag.textContent = categoryLabels[item.category] || String(item.category || "");
    const statusTag = document.createElement("span");
    statusTag.className = `status-tag ${item.status}`;
    statusTag.textContent = statusLabels[item.status] || String(item.status || "");
    tags.append(categoryTag, statusTag);
    if (hasMyPendingClaim) {
      const myClaimTag = document.createElement("span");
      myClaimTag.className = "my-claim-tag";
      myClaimTag.textContent = "我的認領申請";
      tags.append(myClaimTag);
    }

    const title = document.createElement("h3");
    title.textContent = item.name == null ? "" : String(item.name);
    body.append(tags, title);

    if (lockedForMe || item.status === "locked") {
      const lockNotice = document.createElement("p");
      lockNotice.className = lockedForMe ? "attempt-lock-notice" : "whole-item-lock-notice";
      lockNotice.setAttribute("role", "status");
      lockNotice.textContent = lockedForMe
        ? "您已鎖定此物品（不影響其他住戶），請洽管理室解除鎖定。"
        : "此物品目前為整物鎖定，請洽管理室處理。";
      body.append(lockNotice);
    }

    const meta = document.createElement("div");
    meta.className = "item-meta";
    const addMeta = (label, value, className = "") => {
      const line = document.createElement("span");
      const strong = document.createElement("strong");
      strong.textContent = `${label}：`;
      const text = document.createElement("span");
      if (className) text.className = className;
      text.textContent = value == null ? "—" : String(value);
      line.append(strong, text);
      meta.append(line);
    };
    addMeta("拾獲日期", item.found_date);
    addMeta("保管期限", deadlineText || "已結案", overdue ? "overdue" : "");
    addMeta("拾獲地點", item.location);
    addMeta("描述", item.description);
    body.append(meta);

    const actions = document.createElement("div");
    actions.className = "item-actions";
    actions.append(createActionButton("details-button", "查看詳情", item));
    if (options.isAdmin) {
      actions.append(createActionButton("logs-button", "操作紀錄／時間軸", item));
      actions.append(createActionButton("attempts-button", "嘗試／鎖定紀錄", item));
      if (["pending_review", "pending_pickup"].includes(item.status)) {
        actions.append(createActionButton("claims-button", "查看認領／審核內容", item));
      }
    }

    if (hasMyPendingClaim) {
      actions.append(createActionButton("cancel-claim-button", "取消認領", item, { variant: "button-warning" }));
    } else if (options.isResident && item.status === "stored") {
      actions.append(lockedForMe
        ? createActionButton("claim-button", "認領已暫停（僅此戶）", item, {
          variant: "button-primary",
          disabled: true,
          title: "您已鎖定此物品，不影響其他住戶；請洽管理室解除鎖定",
          ariaLabel: "認領已暫停：您已鎖定此物品，不影響其他住戶，請洽管理室解除鎖定",
        })
        : createActionButton("claim-button", "我要認領", item, { variant: "button-primary" }));
    }

    if (options.isAdmin) {
      if (item.status === "stored" && !options.adminInteractedIds?.has(item.id)) {
        actions.append(createActionButton("delete-button", "刪除", item, { variant: "button-danger" }));
      }
      if (item.status === "pending_review") {
        actions.append(createActionButton("status-button", "審核通過／領回", item, {
          variant: "button-success",
          status: "claimed",
        }));
        actions.append(createActionButton("status-button", "退回保管中", item, {
          status: "stored",
        }));
        actions.append(createActionButton("status-button", "移交警局", item, {
          variant: "button-warning",
          status: "closed",
        }));
      }
      if (item.status === "pending_pickup") {
        actions.append(createActionButton("status-button", "核對完成／領回", item, {
          variant: "button-success",
          status: "claimed",
        }));
        actions.append(createActionButton("status-button", "退回保管中", item, {
          status: "stored",
        }));
        actions.append(createActionButton("status-button", "逾期移交警局", item, {
          variant: "button-warning",
          status: "closed",
        }));
      }
      if (item.status === "locked") {
        actions.append(createActionButton("status-button", "解鎖／重新開放", item, {
          status: "stored",
        }));
        actions.append(createActionButton("status-button", "移交警局", item, {
          variant: "button-warning",
          status: "closed",
        }));
      }
    }

    body.append(actions);
    card.append(photo, body);
    return card;
  });

  container.replaceChildren(...cards);
}
