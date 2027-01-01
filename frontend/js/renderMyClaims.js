const CATEGORY_LABELS = {
  document: "證件／票卡",
  valuable: "3C／貴重品",
  misc: "一般雜物",
};
const OUTCOMES = new Set(["pending", "approved", "cancelled", "rejected", "failed", "closed"]);

function formatLocalDateTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function createStepper(record) {
  const stepper = document.createElement("ol");
  stepper.className = "my-claim-stepper";
  stepper.setAttribute("aria-label", "認領流程進度");

  const steps = [
    { label: "① 已送出認領", state: "complete" },
    {
      label: record.outcome === "pending"
        ? "② 待管理員審核"
        : record.outcome === "approved"
          ? "② 待管理員審核"
          : `② ${record.outcome_label}`,
      state: record.outcome === "pending"
        ? "active"
        : record.outcome === "approved"
          ? "complete"
          : "stopped",
    },
    {
      label: "③ 現場核對領回",
      state: record.outcome === "approved"
        ? "complete"
        : record.outcome === "pending"
          ? "upcoming"
          : "not-reached",
    },
  ];

  steps.forEach((step) => {
    const item = document.createElement("li");
    item.className = `my-claim-step is-${step.state}`;
    item.textContent = step.label;
    stepper.append(item);
  });
  return stepper;
}

function createActionButton(label, action, record, className) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `button ${className}`;
  button.dataset.claimAction = action;
  button.dataset.claimId = String(record.claim_id);
  button.dataset.itemId = String(record.item_id);
  button.textContent = label;
  return button;
}

function createClaimCard(record) {
  const card = document.createElement("article");
  card.className = "my-claim-card";

  const heading = document.createElement("div");
  heading.className = "my-claim-heading";
  const headingMain = document.createElement("div");
  headingMain.className = "my-claim-heading-main";
  const category = document.createElement("span");
  category.className = `category-tag ${record.item_category}`;
  category.textContent = CATEGORY_LABELS[record.item_category] || String(record.item_category);
  const title = document.createElement("h3");
  title.textContent = record.item_name;
  headingMain.append(category, title);

  const outcome = document.createElement("span");
  const outcomeClass = OUTCOMES.has(record.outcome) ? record.outcome : "rejected";
  outcome.className = `my-claim-outcome outcome-${outcomeClass}`;
  outcome.textContent = record.outcome_label;
  heading.append(headingMain, outcome);
  card.append(heading, createStepper(record));

  if (record.outcome === "failed") {
    const failedHint = document.createElement("p");
    failedHint.className = "my-claim-hint";
    failedHint.textContent = "驗證失敗不會佔用每戶 2 筆的認領額度";
    card.append(failedHint);
  }

  const body = document.createElement("div");
  body.className = "my-claim-body";
  const imageArea = document.createElement("div");
  imageArea.className = "my-claim-image-area";
  if (record.item_category !== "document" && record.item_image_url) {
    const image = document.createElement("img");
    const baseUrl = window.location.port === "8000"
      ? window.location.origin
      : window.location.protocol === "file:"
        ? "http://127.0.0.1:8000"
        : `${window.location.protocol}//${window.location.hostname}:8000`;
    image.src = record.item_image_url.startsWith("http")
      ? record.item_image_url
      : `${baseUrl}${record.item_image_url}`;
    image.alt = record.item_name;
    image.className = "my-claim-image";
    image.loading = "lazy";
    imageArea.append(image);
  } else {
    const placeholder = document.createElement("div");
    placeholder.className = "my-claim-image-placeholder";
    placeholder.textContent = "無公開照片";
    imageArea.append(placeholder);
  }

  const details = document.createElement("div");
  details.className = "my-claim-details";
  const addDetail = (label, value) => {
    const line = document.createElement("p");
    const strong = document.createElement("strong");
    strong.textContent = `${label}：`;
    const text = document.createElement("span");
    text.textContent = value == null || value === "" ? "—" : String(value);
    line.append(strong, text);
    details.append(line);
  };
  addDetail("拾獲地點", record.item_location);
  addDetail("拾獲日期", record.item_found_date);
  const note = record.note
    || (record.item_category === "document"
      ? "證件末 4 碼已加密驗證（系統不保存明文）"
      : "無補充說明");
  addDetail("申請內容", note);
  addDetail("送出時間", formatLocalDateTime(record.created_at));
  if (record.reviewed_at) addDetail("更新／結案時間", formatLocalDateTime(record.reviewed_at));
  body.append(imageArea, details);
  card.append(body);

  const actions = document.createElement("div");
  actions.className = "my-claim-actions";
  if (record.can_cancel) {
    actions.append(createActionButton(
      "取消認領",
      "cancel",
      record,
      "button-warning",
    ));
  }
  if (record.locked_for_me) {
    const lockedNotice = document.createElement("p");
    lockedNotice.className = "attempt-lock-notice";
    lockedNotice.textContent = "您已因多次答錯被鎖定此物品，請洽管理室";
    actions.append(lockedNotice);
  } else if (record.can_reclaim) {
    actions.append(createActionButton(
      "重新認領",
      "reclaim",
      record,
      "button-secondary",
    ));
  }
  if (actions.childElementCount) card.append(actions);
  return card;
}

export function renderMyClaims(container, claims, filter = "all") {
  const filtered = claims.filter((claim) => (
    filter === "all"
    || (filter === "pending" && claim.claim_status === "pending")
    || (filter === "approved" && claim.claim_status === "approved")
    || (filter === "rejected" && claim.claim_status === "rejected")
  ));

  if (!filtered.length) {
    const empty = document.createElement("div");
    empty.className = "my-claims-empty";
    const message = document.createElement("p");
    message.textContent = "目前沒有符合條件的認領紀錄";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button button-primary";
    button.dataset.claimAction = "items";
    button.textContent = "前往失物清單";
    empty.append(message, button);
    container.replaceChildren(empty);
    return;
  }

  container.replaceChildren(...filtered.map(createClaimCard));
}
