import { loginUser } from "./loginUser.js";
import { fetchCurrentUser } from "./fetchCurrentUser.js";
import { fetchItems } from "./fetchItems.js";
import { fetchOverdueItems } from "./fetchOverdueItems.js";
import { createItem } from "./createItem.js";
import { uploadPhoto } from "./uploadPhoto.js";
import { submitClaim } from "./submitClaim.js";
import { updateItemStatus } from "./updateItemStatus.js";
import { deleteItem } from "./deleteItem.js";
import { fetchItemClaims } from "./fetchItemClaims.js";
import { logoutUser } from "./logoutUser.js";
import { validatePhotoFile } from "./validatePhotoFile.js";
import { openCameraCapture } from "./openCameraCapture.js";
import { playSplashAnimation } from "./playSplashAnimation.js";
import { formatErrorMessage } from "./formatErrorMessage.js";
import { resetSessionState } from "./resetSessionState.js";
import { showToast } from "./showToast.js";
import { renderItemList } from "./renderItemList.js";
import { openClaimModal } from "./openClaimModal.js";

export async function initializeApp() {
  const sessionState = {
    currentUser: null,
    currentItems: [],
  };

  const loginSection = document.getElementById("login-section");
  const appSection = document.getElementById("app-section");
  const sessionPanel = document.getElementById("session-panel");
  const sessionName = document.getElementById("session-name");
  const sessionUnit = document.getElementById("session-unit");
  const sessionRole = document.getElementById("session-role");
  const loginForm = document.getElementById("login-form");
  const logoutButton = document.getElementById("logout-button");
  const itemsList = document.getElementById("items-list");
  const categoryFilter = document.getElementById("category-filter");
  const statusFilter = document.getElementById("status-filter");
  const keywordFilter = document.getElementById("keyword-filter");
  const overdueFilter = document.getElementById("overdue-filter");
  const adminCreatePanel = document.getElementById("admin-create-panel");
  const openCreateButton = document.getElementById("open-create-button");
  const closeCreateButton = document.getElementById("close-create-button");
  const createForm = document.getElementById("create-item-form");
  const createCategory = document.getElementById("create-category");
  const createFoundDate = document.getElementById("create-found-date");
  const verificationQuestionField = document.getElementById("verification-question-field");
  const verificationAnswerField = document.getElementById("verification-answer-field");
  const createVerificationAnswer = document.getElementById("create-verification-answer");
  const createPhotoField = document.getElementById("create-photo-field");
  const capturePhotoFile = document.getElementById("capture-photo-file");
  const createPhotoFile = document.getElementById("create-photo-file");
  const fieldCameraButton = document.getElementById("field-camera-button");
  const fieldGalleryButton = document.getElementById("field-gallery-button");
  const createPhotoRule = document.getElementById("create-photo-rule");
  const photoPreview = document.getElementById("photo-preview");
  const photoPreviewImage = document.getElementById("photo-preview-image");
  const clearPhotoButton = document.getElementById("clear-photo-button");
  const photoFileError = document.getElementById("photo-file-error");
  const createSubmitButton = document.getElementById("create-submit-button");
  const claimDialog = document.getElementById("claim-dialog");
  const claimForm = document.getElementById("claim-form");
  const claimFields = document.getElementById("claim-fields");
  let photoPreviewUrl = null;
  let activePhotoFile = null;
  let stopCameraCapture = null;

  const applySession = (user) => {
    sessionState.currentUser = user;
    loginSection.hidden = true;
    appSection.hidden = false;
    sessionPanel.hidden = false;
    document.getElementById("app-header").hidden = false;
    sessionName.textContent = user.display_name;
    sessionUnit.textContent = user.unit ? `戶號 ${user.unit}` : user.username;
    sessionRole.textContent = user.role === "admin" ? "管理員" : "住戶";
    sessionRole.className = `role-tag ${user.role}`;
    document.querySelectorAll(".admin-only").forEach((element) => {
      element.hidden = user.role !== "admin";
    });
  };

  let keywordTimer = null;

  const resetToLogin = () => {
    resetSessionState({
      sessionState,
      clearPhoto: clearPhotoPreview,
      stopKeywordSearch: () => {
        window.clearTimeout(keywordTimer);
        keywordTimer = null;
      },
      resetCreateCategory: updateCreateCategory,
    });
  };

  window.addEventListener("session-expired", resetToLogin);

  const getFilteredList = (items) => {
    let result = [...items];
    if (categoryFilter.value) result = result.filter((item) => item.category === categoryFilter.value);
    if (statusFilter.value) result = result.filter((item) => item.status === statusFilter.value);
    if (keywordFilter.value.trim()) {
      const keyword = keywordFilter.value.trim().toLowerCase();
      result = result.filter((item) => `${item.name} ${item.location}`.toLowerCase().includes(keyword));
    }
    if (overdueFilter.checked) {
      result = result.filter((item) => item.days_left !== null && item.days_left < 0 && !["claimed", "closed"].includes(item.status));
    }
    return result;
  };

  const clearPhotoPreview = () => {
    if (stopCameraCapture) {
      stopCameraCapture();
      stopCameraCapture = null;
    }
    createPhotoFile.value = "";
    capturePhotoFile.value = "";
    activePhotoFile = null;
    photoFileError.textContent = "";
    photoPreview.hidden = true;
    photoPreviewImage.removeAttribute("src");
    if (photoPreviewUrl) {
      URL.revokeObjectURL(photoPreviewUrl);
      photoPreviewUrl = null;
    }
  };

  const applySelectedPhoto = (file) => {
    const validationError = validatePhotoFile(file);
    if (validationError) {
      clearPhotoPreview();
      photoFileError.textContent = validationError;
      return false;
    }

    activePhotoFile = file;
    if (photoPreviewUrl) URL.revokeObjectURL(photoPreviewUrl);
    photoPreviewUrl = URL.createObjectURL(file);
    photoPreviewImage.src = photoPreviewUrl;
    photoPreview.hidden = false;
    photoFileError.textContent = "";
    return true;
  };

  const loadItems = async () => {
    try {
      const filters = overdueFilter.checked && sessionState.currentUser.role === "admin"
        ? null
        : {
            category: categoryFilter.value,
            status: statusFilter.value,
            keyword: keywordFilter.value.trim(),
          };
      const items = filters ? await fetchItems(filters) : await fetchOverdueItems();
      sessionState.currentItems = getFilteredList(items);

      const interactedIds = new Set();
      if (sessionState.currentUser.role === "admin") {
        const storedItems = sessionState.currentItems.filter((item) => item.status === "stored");
        await Promise.all(storedItems.map(async (item) => {
          try {
            const claims = await fetchItemClaims(item.id);
            if (claims.length) interactedIds.add(item.id);
          } catch (_error) {
            // 後端仍會在刪除時做最終規則校驗。
          }
        }));
      }

      renderItemList(itemsList, sessionState.currentItems, {
        isAdmin: sessionState.currentUser.role === "admin",
        isResident: sessionState.currentUser.role === "resident",
        adminInteractedIds: interactedIds,
      });
    } catch (error) {
      const message = formatErrorMessage(error);
      showToast(message);
      if (message.includes("登入") || message.includes("尚未")) resetToLogin();
    }
  };

  const updateCreateCategory = () => {
    const category = createCategory.value;
    const today = new Date();
    createFoundDate.max = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
    if (stopCameraCapture) {
      stopCameraCapture();
      stopCameraCapture = null;
    }

    if (category === "document") {
      verificationQuestionField.hidden = false;
      verificationAnswerField.hidden = false;
      createVerificationAnswer.required = true;
      createPhotoField.hidden = true;
      fieldCameraButton.disabled = true;
      fieldGalleryButton.disabled = true;
      createPhotoFile.value = "";
      capturePhotoFile.value = "";
      clearPhotoPreview();
      createPhotoRule.textContent = "個資保護：證件／票卡類禁止上傳公開照片";
    } else if (category === "valuable") {
      verificationQuestionField.hidden = true;
      verificationAnswerField.hidden = true;
      createVerificationAnswer.required = false;
      createVerificationAnswer.value = "";
      createPhotoField.hidden = false;
      fieldCameraButton.disabled = false;
      fieldGalleryButton.disabled = false;
      createPhotoRule.textContent = "僅限拍攝外觀輪廓，避免洩漏序號或內部特徵";
    } else {
      verificationQuestionField.hidden = true;
      verificationAnswerField.hidden = true;
      createVerificationAnswer.required = false;
      createVerificationAnswer.value = "";
      createPhotoField.hidden = false;
      fieldCameraButton.disabled = false;
      fieldGalleryButton.disabled = false;
      createPhotoRule.textContent = "開放手機直拍實物照上架，方便住戶看圖認領";
    }
  };

  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;
    try {
      const result = await loginUser(username, password);
      localStorage.setItem("lost_found_token", result.access_token);
      const user = await fetchCurrentUser();
      applySession(user);
      await loadItems();
      showToast("登入成功", "success");
    } catch (error) {
      showToast(formatErrorMessage(error));
    }
  });

  logoutButton.addEventListener("click", async () => {
    try {
      await logoutUser();
    } catch (_error) {
      // 登出仍需在前端清除本機憑證。
    }
    resetToLogin();
    showToast("已成功登出", "success");
  });

  [categoryFilter, statusFilter, overdueFilter].forEach((element) => {
    element.addEventListener("change", loadItems);
  });
  keywordFilter.addEventListener("input", () => {
    window.clearTimeout(keywordTimer);
    keywordTimer = window.setTimeout(loadItems, 300);
  });

  openCreateButton.addEventListener("click", () => {
    adminCreatePanel.hidden = false;
  });
  closeCreateButton.addEventListener("click", () => {
    if (stopCameraCapture) {
      stopCameraCapture();
      stopCameraCapture = null;
    }
    adminCreatePanel.hidden = true;
  });
  createCategory.addEventListener("change", updateCreateCategory);

  capturePhotoFile.addEventListener("change", () => {
    applySelectedPhoto(capturePhotoFile.files[0]);
  });

  createPhotoFile.addEventListener("change", () => {
    applySelectedPhoto(createPhotoFile.files[0]);
  });

  fieldGalleryButton.addEventListener("click", () => {
    if (createCategory.value === "document") return;
    createPhotoFile.click();
  });

  fieldCameraButton.addEventListener("click", () => {
    if (createCategory.value === "document") return;
    const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent)
      || window.matchMedia("(pointer: coarse)").matches;
    if (isMobile) {
      capturePhotoFile.click();
      return;
    }
    stopCameraCapture = openCameraCapture((file) => {
      applySelectedPhoto(file);
    }, (message) => {
      photoFileError.textContent = message;
    });
  });

  clearPhotoButton.addEventListener("click", clearPhotoPreview);

  createForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!sessionState.currentUser || sessionState.currentUser.role !== "admin") {
      showToast("權限不足，僅限管理員執行此操作");
      return;
    }

    const categoryBeforeSubmit = createCategory.value;
    if (categoryBeforeSubmit === "document") {
      clearPhotoPreview();
    }

    if (categoryBeforeSubmit !== "document" && activePhotoFile) {
      const validationError = validatePhotoFile(activePhotoFile);
      if (validationError) {
        photoFileError.textContent = validationError;
        return;
      }
    }

    createSubmitButton.disabled = true;
    createSubmitButton.textContent = "上傳中...";

    try {
      const formData = new FormData(createForm);
      const category = formData.get("category");
      let imageUrl = null;

      if (category !== "document" && activePhotoFile) {
        const upload = await uploadPhoto(activePhotoFile, category);
        imageUrl = upload.image_url;
      }

      const payload = {
        name: String(formData.get("name") || "").trim(),
        category,
        description: String(formData.get("description") || "").trim(),
        location: String(formData.get("location") || "").trim(),
        found_date: String(formData.get("found_date")),
      };
      if (imageUrl) payload.image_url = imageUrl;
      if (category === "document") {
        payload.verification_question = String(formData.get("verification_question") || "").trim() || null;
        payload.verification_answer = String(formData.get("verification_answer") || "").trim();
      }

      await createItem(payload);
      createForm.reset();
      clearPhotoPreview();
      const today = new Date();
      createFoundDate.value = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
      updateCreateCategory();
      adminCreatePanel.hidden = true;
      showToast("失物已成功上架", "success");
      await loadItems();
    } catch (error) {
      showToast(formatErrorMessage(error));
    } finally {
      createSubmitButton.disabled = false;
      createSubmitButton.textContent = "確認上架";
    }
  });

  itemsList.addEventListener("click", async (event) => {
    const target = event.target.closest("button");
    if (!target) return;
    const itemId = Number(target.dataset.itemId);
    const item = sessionState.currentItems.find((entry) => entry.id === itemId);

    if (target.classList.contains("claim-button")) {
      if (!sessionState.currentUser || sessionState.currentUser.role !== "resident") {
        showToast("權限不足，請使用住戶帳號認領");
        return;
      }
      openClaimModal(item, sessionState.currentUser);
    }

    if (target.classList.contains("delete-button")) {
      if (!window.confirm(`確定要刪除「${item.name}」嗎？此操作無法復原。`)) return;
      try {
        await deleteItem(itemId);
        showToast("物品已刪除", "success");
        await loadItems();
      } catch (error) {
        showToast(formatErrorMessage(error));
      }
    }

    if (target.classList.contains("status-button")) {
      const status = target.dataset.status;
      const statusText = {
        claimed: "核對完成並結案領回",
        stored: "退回保管中",
        closed: "移交警局並結案",
      }[status];
      if (!window.confirm(`確定要將「${item.name}」${statusText}嗎？`)) return;
      try {
        await updateItemStatus(itemId, status);
        showToast("物品狀態已更新", "success");
        await loadItems();
      } catch (error) {
        showToast(formatErrorMessage(error));
      }
    }
  });

  claimForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const itemId = Number(claimFields.dataset.itemId);
    const category = claimFields.dataset.category;
    const payload = {};
    if (category === "document") {
      payload.verification_answer = claimFields.querySelector('input[name="verification_answer"]').value;
    } else {
      payload.lost_date = claimFields.querySelector('input[name="lost_date"]').value;
      if (category === "valuable") {
        payload.detail = claimFields.querySelector('textarea[name="detail"]').value.trim();
      }
    }

    try {
      const result = await submitClaim(itemId, payload);
      claimDialog.close();
      showToast(result.message, "success");
      await loadItems();
    } catch (error) {
      showToast(formatErrorMessage(error));
    }
  });

  document.getElementById("close-claim-button").addEventListener("click", () => claimDialog.close());
  document.getElementById("cancel-claim-button").addEventListener("click", () => claimDialog.close());

  const today = new Date();
  const todayString = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  createFoundDate.value = todayString;
  createFoundDate.max = todayString;
  updateCreateCategory();

  const token = localStorage.getItem("lost_found_token");
  if (!token) {
    resetToLogin();
    return;
  }

  try {
    const user = await fetchCurrentUser();
    applySession(user);
    await loadItems();
  } catch (error) {
    showToast(formatErrorMessage(error));
    resetToLogin();
  }
}

playSplashAnimation();
initializeApp();
