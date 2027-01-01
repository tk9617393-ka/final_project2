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
import { fetchItemLogs } from "./fetchItemLogs.js";
import { fetchItemAttempts } from "./fetchItemAttempts.js";
import { unlockClaimAttempt } from "./unlockClaimAttempt.js";
import { cancelClaim } from "./cancelClaim.js";
import { fetchClaimQuota } from "./fetchClaimQuota.js";
import { fetchMyClaims } from "./fetchMyClaims.js";
import { logoutUser } from "./logoutUser.js";
import { validatePhotoFile } from "./validatePhotoFile.js";
import { openCameraCapture } from "./openCameraCapture.js";
import { playSplashAnimation } from "./playSplashAnimation.js";
import { formatErrorMessage } from "./formatErrorMessage.js";
import { resetSessionState } from "./resetSessionState.js";
import { showToast } from "./showToast.js";
import { renderItemList } from "./renderItemList.js";
import { renderMyClaims } from "./renderMyClaims.js";
import { openClaimModal } from "./openClaimModal.js";

export async function initializeApp() {
  const sessionState = {
    currentUser: null,
    currentItems: [],
    myClaims: [],
  };

  let activeListMode = "general";
  let activeMyClaimsFilter = "all";
  let pendingPageAfterLogin = null;
  let currentPage = "home";
  let itemLoadSequence = 0;
  let quotaLoadSequence = 0;
  let myClaimsLoadSequence = 0;
  let activeDetailsItemId = null;
  let activeClaimsItemId = null;
  let activeLogsItemId = null;
  let activeAttemptsItemId = null;
  let activeAttemptRecords = [];

  const homeSection = document.getElementById("home-section");
  const loginSection = document.getElementById("login-section");
  const appSection = document.getElementById("app-section");
  const myClaimsSection = document.getElementById("my-claims-section");
  const managementSection = document.getElementById("management-section");
  const managementDashboard = document.getElementById("management-dashboard");
  const sessionName = document.getElementById("session-name");
  const sessionUnit = document.getElementById("session-unit");
  const sessionRole = document.getElementById("session-role");
  const loginNavButton = document.getElementById("login-nav-button");
  const loginForm = document.getElementById("login-form");
  const logoutButton = document.getElementById("logout-button");
  const itemsList = document.getElementById("items-list");
  const claimQuotaPanel = document.getElementById("claim-quota-panel");
  const claimQuotaCount = document.getElementById("claim-quota-count");
  const claimQuotaMessage = document.getElementById("claim-quota-message");
  const myClaimsCountBadge = document.getElementById("my-claims-count-badge");
  const myClaimsQuotaPanel = document.getElementById("my-claims-quota-panel");
  const myClaimsQuotaCount = document.getElementById("my-claims-quota-count");
  const myClaimsQuotaMessage = document.getElementById("my-claims-quota-message");
  const myClaimsList = document.getElementById("my-claims-list");
  const itemsPageEyebrow = document.getElementById("items-page-eyebrow");
  const itemsPageTitle = document.getElementById("items-page-title");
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
  const itemDetailsDialog = document.getElementById("item-details-dialog");
  const itemDetailsName = document.getElementById("item-details-name");
  const itemDetailsContent = document.getElementById("item-details-content");
  const itemClaimsDialog = document.getElementById("item-claims-dialog");
  const itemClaimsName = document.getElementById("item-claims-name");
  const itemClaimsContent = document.getElementById("item-claims-content");
  const itemLogsDialog = document.getElementById("item-logs-dialog");
  const itemLogsName = document.getElementById("item-logs-name");
  const itemLogsContent = document.getElementById("item-logs-content");
  const itemAttemptsDialog = document.getElementById("item-attempts-dialog");
  const itemAttemptsName = document.getElementById("item-attempts-name");
  const itemAttemptsList = document.getElementById("item-attempts-list");
  let photoPreviewUrl = null;
  let activePhotoFile = null;
  let stopCameraCapture = null;

  const pageSections = {
    home: homeSection,
    login: loginSection,
    items: appSection,
    "my-claims": myClaimsSection,
    management: managementSection,
  };

  const showPage = (page, activeNav = page) => {
    Object.entries(pageSections).forEach(([pageName, section]) => {
      section.hidden = pageName !== page;
    });
    document.querySelectorAll(".nav-button").forEach((button) => {
      if (button.dataset.page === activeNav) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });
    currentPage = page;
    if (page !== "my-claims") myClaimsLoadSequence += 1;
    const showQuota = sessionState.currentUser?.role === "resident" && page === "items";
    claimQuotaPanel.hidden = !showQuota;
    window.scrollTo(0, 0);
  };

  const updateSessionDisplay = (user) => {
    const isAdmin = user?.role === "admin";
    sessionName.textContent = user ? user.display_name : "訪客";
    sessionUnit.textContent = user ? (user.unit ? `戶號 ${user.unit}` : user.username) : "";
    sessionUnit.hidden = !user;
    sessionRole.textContent = user ? (isAdmin ? "管理員" : "住戶") : "";
    sessionRole.className = `role-tag ${user ? user.role : ""}`;
    sessionRole.hidden = !user;
    loginNavButton.hidden = Boolean(user);
    logoutButton.hidden = !user;
    document.getElementById("my-claims-nav-button").hidden = user?.role !== "resident";
    claimQuotaPanel.hidden = user?.role !== "resident" || currentPage !== "items";
    if (user?.role !== "resident") {
      claimQuotaPanel.classList.remove("is-full");
      claimQuotaCount.textContent = "";
      claimQuotaMessage.textContent = "";
    }
    itemClaimsDialog.hidden = !isAdmin;
    itemLogsDialog.hidden = !isAdmin;
    itemAttemptsDialog.hidden = !isAdmin;
    document.querySelectorAll(".admin-only").forEach((element) => {
      element.hidden = !isAdmin;
    });
    document.querySelectorAll(".guest-only").forEach((element) => {
      element.hidden = Boolean(user);
    });
    document.querySelectorAll(".resident-only").forEach((element) => {
      element.hidden = user?.role !== "resident";
    });
  };

  const applySession = (user) => {
    if (
      sessionState.currentUser
      && (sessionState.currentUser.id !== user.id || sessionState.currentUser.role !== user.role)
    ) {
      itemLoadSequence += 1;
      quotaLoadSequence += 1;
      myClaimsLoadSequence += 1;
      if (itemDetailsDialog.open) itemDetailsDialog.close();
      if (itemClaimsDialog.open) itemClaimsDialog.close();
      if (itemLogsDialog.open) itemLogsDialog.close();
      if (itemAttemptsDialog.open) itemAttemptsDialog.close();
      itemDetailsName.textContent = "";
      itemDetailsContent.replaceChildren();
      itemClaimsDialog.dataset.itemId = "";
      itemClaimsName.textContent = "";
      itemClaimsContent.replaceChildren();
      itemLogsDialog.dataset.itemId = "";
      itemLogsName.textContent = "";
      itemLogsContent.replaceChildren();
      itemAttemptsDialog.dataset.itemId = "";
      itemAttemptsName.textContent = "";
      itemAttemptsList.replaceChildren();
      sessionState.myClaims = [];
      activeMyClaimsFilter = "all";
      myClaimsList.replaceChildren();
      myClaimsCountBadge.textContent = "";
      myClaimsCountBadge.hidden = true;
      myClaimsQuotaPanel.classList.remove("is-full");
      myClaimsQuotaCount.textContent = "";
      myClaimsQuotaMessage.textContent = "";
      document.querySelectorAll(".my-claims-tab").forEach((tab) => {
        const selected = tab.dataset.claimFilter === "all";
        tab.classList.toggle("is-active", selected);
        tab.setAttribute("aria-selected", String(selected));
      });
      claimQuotaPanel.hidden = true;
      claimQuotaPanel.classList.remove("is-full");
      claimQuotaCount.textContent = "";
      claimQuotaMessage.textContent = "";
      activeDetailsItemId = null;
      activeClaimsItemId = null;
      activeLogsItemId = null;
      activeAttemptsItemId = null;
      activeAttemptRecords = [];
      if (currentPage === "my-claims") showPage("home");
    }
    sessionState.currentUser = user;
    updateSessionDisplay(user);
    if (user?.role === "resident") void refreshClaimQuota();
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
      onReset: () => {
        itemLoadSequence += 1;
        quotaLoadSequence += 1;
        myClaimsLoadSequence += 1;
        activeDetailsItemId = null;
        activeClaimsItemId = null;
        activeLogsItemId = null;
        activeAttemptsItemId = null;
        activeAttemptRecords = [];
        activeMyClaimsFilter = "all";
        activeListMode = "general";
        pendingPageAfterLogin = null;
        managementDashboard.hidden = false;
        adminCreatePanel.hidden = true;
        updateSessionDisplay(null);
        showPage("home");
      },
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

  const updateMyClaimsTabCounts = (claims) => {
    const counts = {
      all: claims.length,
      pending: claims.filter((claim) => claim.claim_status === "pending").length,
      approved: claims.filter((claim) => claim.claim_status === "approved").length,
      rejected: claims.filter((claim) => claim.claim_status === "rejected").length,
    };
    Object.entries(counts).forEach(([filter, count]) => {
      document.getElementById(`my-claims-tab-${filter}-count`).textContent = String(count);
    });
  };

  const displayMyClaims = () => {
    renderMyClaims(myClaimsList, sessionState.myClaims, activeMyClaimsFilter);
  };

  const refreshClaimQuota = async () => {
    if (sessionState.currentUser?.role !== "resident") {
      claimQuotaPanel.hidden = true;
      myClaimsCountBadge.textContent = "";
      myClaimsCountBadge.hidden = true;
      return;
    }

    const requestSequence = ++quotaLoadSequence;
    const showOnItems = currentPage === "items";
    const showOnMyClaims = currentPage === "my-claims";
    claimQuotaPanel.hidden = !showOnItems;
    if (showOnItems) {
      claimQuotaPanel.classList.remove("is-full");
      claimQuotaCount.textContent = "進行中認領：載入中";
      claimQuotaMessage.textContent = "";
    }
    if (showOnMyClaims) {
      myClaimsQuotaPanel.classList.remove("is-full");
      myClaimsQuotaCount.textContent = "進行中認領：載入中";
      myClaimsQuotaMessage.textContent = "";
    }

    try {
      const quota = await fetchClaimQuota();
      if (
        requestSequence !== quotaLoadSequence
        || sessionState.currentUser?.role !== "resident"
      ) return;
      const count = quota.active_count;
      const isFull = count >= quota.max_active_claims;
      myClaimsCountBadge.textContent = String(count);
      myClaimsCountBadge.hidden = count === 0;
      if (currentPage === "items") {
        claimQuotaCount.textContent = `進行中認領：${count} / ${quota.max_active_claims}`;
        claimQuotaPanel.classList.toggle("is-full", isFull);
        claimQuotaMessage.textContent = isFull
          ? "已達上限，需先取消或等待管理員審核完成"
          : "";
      }
      if (currentPage === "my-claims") {
        myClaimsQuotaCount.textContent = `進行中認領：${count} / ${quota.max_active_claims}`;
        myClaimsQuotaPanel.classList.toggle("is-full", isFull);
        myClaimsQuotaMessage.textContent = isFull
          ? "已達上限，需先取消或等待管理員審核完成"
          : "";
      }
    } catch (error) {
      if (
        requestSequence !== quotaLoadSequence
        || sessionState.currentUser?.role !== "resident"
      ) return;
      const message = formatErrorMessage(error);
      if (currentPage === "items") {
        claimQuotaCount.textContent = "進行中認領：暫時無法載入";
        claimQuotaMessage.textContent = message;
      }
      if (currentPage === "my-claims") {
        myClaimsQuotaCount.textContent = "進行中認領：暫時無法載入";
        myClaimsQuotaMessage.textContent = message;
      }
      showToast(message);
    }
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

  const loadItems = async ({ forceGeneral = false, refreshQuota = true } = {}) => {
    if (!sessionState.currentUser) return;
    if (refreshQuota) void refreshClaimQuota();
    const requestSequence = ++itemLoadSequence;
    try {
      const useOverdueEndpoint = !forceGeneral
        && (activeListMode === "overdue"
          || (activeListMode === "general"
            && overdueFilter.checked
            && sessionState.currentUser.role === "admin"));
      const filters = useOverdueEndpoint
        ? null
        : {
            category: categoryFilter.value,
            status: statusFilter.value,
            keyword: keywordFilter.value.trim(),
          };
      const items = useOverdueEndpoint ? await fetchOverdueItems() : await fetchItems(filters);
      if (requestSequence !== itemLoadSequence || !sessionState.currentUser) return;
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

      if (requestSequence !== itemLoadSequence || !sessionState.currentUser) return;
      renderItemList(itemsList, sessionState.currentItems, {
        isAdmin: sessionState.currentUser.role === "admin",
        isResident: sessionState.currentUser.role === "resident",
        adminInteractedIds: interactedIds,
      });
    } catch (error) {
      if (requestSequence !== itemLoadSequence) return;
      const message = formatErrorMessage(error);
      showToast(message);
      if (message.includes("登入") || message.includes("尚未")) resetToLogin();
    }
  };

  const loadMyClaims = async () => {
    if (sessionState.currentUser?.role !== "resident" || currentPage !== "my-claims") return;
    const requestSequence = ++myClaimsLoadSequence;
    const loading = document.createElement("p");
    loading.className = "muted";
    loading.textContent = "正在載入認領紀錄...";
    myClaimsList.replaceChildren(loading);

    try {
      const claims = await fetchMyClaims();
      if (
        requestSequence !== myClaimsLoadSequence
        || sessionState.currentUser?.role !== "resident"
        || currentPage !== "my-claims"
      ) return;
      sessionState.myClaims = claims;
      const pendingCount = claims.filter((claim) => claim.claim_status === "pending").length;
      myClaimsCountBadge.textContent = String(pendingCount);
      myClaimsCountBadge.hidden = pendingCount === 0;
      updateMyClaimsTabCounts(claims);
      displayMyClaims();
    } catch (error) {
      if (
        requestSequence !== myClaimsLoadSequence
        || sessionState.currentUser?.role !== "resident"
        || currentPage !== "my-claims"
      ) return;
      const message = document.createElement("p");
      message.className = "my-claims-empty";
      message.textContent = formatErrorMessage(error);
      myClaimsList.replaceChildren(message);
      showToast(formatErrorMessage(error));
    }
  };

  const stopCamera = () => {
    if (stopCameraCapture) {
      stopCameraCapture();
      stopCameraCapture = null;
    }
  };

  const navigateTo = (page, listMode = "general") => {
    if (page === "login") {
      pendingPageAfterLogin = null;
      showPage("login");
      return;
    }

    if ((page === "items" || page === "my-claims" || page === "management") && !sessionState.currentUser) {
      pendingPageAfterLogin = { page, listMode };
      showPage("login");
      return;
    }

    if (page === "my-claims" && sessionState.currentUser?.role !== "resident") {
      showToast("我的認領僅限住戶帳號查看");
      showPage("home");
      return;
    }

    if (page === "items" && listMode !== "general" && sessionState.currentUser.role !== "admin") {
      showToast("權限不足，僅限管理員執行此操作");
      showPage("home");
      return;
    }

    if (page === "management" && sessionState.currentUser.role !== "admin") {
      showToast("權限不足，僅限管理員執行此操作");
      showPage("home");
      return;
    }

    if (currentPage === "management") {
      stopCamera();
      adminCreatePanel.hidden = true;
      managementDashboard.hidden = true;
    }

    if (page === "home") {
      pendingPageAfterLogin = null;
      showPage("home");
      return;
    }

    if (page === "management") {
      managementDashboard.hidden = false;
      adminCreatePanel.hidden = true;
      showPage("management");
      return;
    }

    if (page === "my-claims") {
      showPage("my-claims");
      void refreshClaimQuota();
      void loadMyClaims();
      return;
    }

    activeListMode = listMode;
    itemsPageEyebrow.textContent = listMode === "general" ? "失物清冊" : "管理員操作";
    itemsPageTitle.textContent = listMode === "overdue"
      ? "逾期清單"
      : listMode === "review"
        ? "審核／紀錄／狀態處理"
        : "物品列表";
    showPage("items", listMode === "general" ? "items" : "management");
    void loadItems({ forceGeneral: listMode !== "overdue" });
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

  document.querySelectorAll("[data-page]").forEach((button) => {
    button.addEventListener("click", (event) => {
      event.preventDefault();
      navigateTo(button.dataset.page);
    });
  });

  document.querySelectorAll(".my-claims-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      if (sessionState.currentUser?.role !== "resident") return;
      activeMyClaimsFilter = tab.dataset.claimFilter;
      document.querySelectorAll(".my-claims-tab").forEach((candidate) => {
        const selected = candidate === tab;
        candidate.classList.toggle("is-active", selected);
        candidate.setAttribute("aria-selected", String(selected));
      });
      displayMyClaims();
    });
  });

  document.getElementById("manager-overdue-button").addEventListener("click", () => {
    navigateTo("items", "overdue");
  });

  document.getElementById("manager-review-button").addEventListener("click", () => {
    statusFilter.value = "";
    overdueFilter.checked = false;
    navigateTo("items", "review");
  });

  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;
    try {
      const result = await loginUser(username, password);
      localStorage.setItem("lost_found_token", result.access_token);
      const user = await fetchCurrentUser();
      applySession(user);
      const destination = pendingPageAfterLogin;
      pendingPageAfterLogin = null;
      if (destination) navigateTo(destination.page, destination.listMode);
      else showPage("home");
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
    if (sessionState.currentUser?.role !== "admin") {
      showToast("權限不足，僅限管理員執行此操作");
      return;
    }
    managementDashboard.hidden = true;
    adminCreatePanel.hidden = false;
  });
  closeCreateButton.addEventListener("click", () => {
    stopCamera();
    adminCreatePanel.hidden = true;
    managementDashboard.hidden = false;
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
      managementDashboard.hidden = false;
      showToast("失物已成功上架", "success");
      await loadItems({ forceGeneral: true });
    } catch (error) {
      showToast(formatErrorMessage(error));
    } finally {
      createSubmitButton.disabled = false;
      createSubmitButton.textContent = "確認上架";
    }
  });

  const showItemDetails = (item, openDialog = true) => {
    const categoryLabels = { document: "證件／票卡", valuable: "3C／貴重品", misc: "一般雜物" };
    const statusLabels = {
      stored: "保管中",
      pending_review: "待管理員審核",
      pending_pickup: "待領取",
      locked: "整件已鎖定",
      claimed: "已領回",
      closed: "已移交警局",
    };
    const fields = [
      ["分類", categoryLabels[item.category] || item.category],
      ["狀態", statusLabels[item.status] || item.status],
      ["拾獲日期", item.found_date],
      ["保管期限", item.keep_days == null ? "—" : `${item.keep_days} 天`],
      ["拾獲地點", item.location],
      ["描述", item.description],
    ];
    if (sessionState.currentUser?.role === "resident" && item.locked_for_me === true) {
      fields.push(["認領狀態", "您已鎖定此物品（不影響其他住戶），請洽管理室解除鎖定。"]);
    } else if (
      sessionState.currentUser?.role === "resident"
      && item.claimed_by_me === true
      && ["pending_review", "pending_pickup"].includes(item.status)
    ) {
      fields.push(["我的認領申請", "已送出，等待管理員審核。"]);
    } else if (item.status === "locked") {
      fields.push(["認領狀態", "此物品目前為整物鎖定，請洽管理室處理。"]);
    }
    activeDetailsItemId = item.id;
    itemDetailsName.textContent = item.name;
    itemDetailsContent.textContent = "";
    fields.forEach(([label, value]) => {
      const term = document.createElement("dt");
      const description = document.createElement("dd");
      term.textContent = label;
      description.textContent = value == null ? "—" : String(value);
      itemDetailsContent.append(term, description);
    });
    if (openDialog && !itemDetailsDialog.open) {
      if (typeof itemDetailsDialog.showModal === "function") itemDetailsDialog.showModal();
      else itemDetailsDialog.setAttribute("open", "");
    }
  };

  const formatLocalDateTime = (value) => {
    if (!value) return "—";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
  };

  const formatUserIdentity = (username, unit, id, missingIdLabel = "ID: —") => {
    if (username) return unit ? `${username}（${unit}）` : username;
    if (id !== null && id !== undefined) return `ID: ${id}`;
    return missingIdLabel;
  };

  const claimStatusLabels = {
    pending: "待審核",
    approved: "已核准",
    rejected: "未通過或已取消",
  };

  const createClaimRecordElement = (record) => {
    const article = document.createElement("article");
    article.className = "claim-review-record";

    const status = document.createElement("span");
    status.className = `claim-status-tag ${record.status}`;
    status.textContent = claimStatusLabels[record.status] || record.status;

    const meta = document.createElement("div");
    meta.className = "claim-review-meta";
    const claimant = document.createElement("span");
    claimant.textContent = `認領人：${formatUserIdentity(
      record.claimant_username,
      record.claimant_unit,
      record.claimant_id,
    )}`;
    const created = document.createElement("time");
    created.dateTime = record.created_at;
    created.textContent = `申請時間：${formatLocalDateTime(record.created_at)}`;
    meta.append(claimant, created);

    const note = document.createElement("p");
    note.textContent = record.note || "無補充說明";
    article.append(status, meta, note);
    return article;
  };

  const renderItemClaims = (claims) => {
    itemClaimsContent.replaceChildren();
    const latestPending = claims
      .filter((claim) => claim.status === "pending")
      .sort((left, right) => new Date(right.created_at) - new Date(left.created_at))[0];

    const pendingHeading = document.createElement("h4");
    pendingHeading.textContent = "最新待審核申請";
    itemClaimsContent.append(pendingHeading);
    if (latestPending) {
      itemClaimsContent.append(createClaimRecordElement(latestPending));
    } else {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "目前沒有待審核中的認領申請。";
      itemClaimsContent.append(empty);
    }

    const history = claims
      .filter((claim) => claim.id !== latestPending?.id)
      .sort((left, right) => new Date(right.created_at) - new Date(left.created_at));
    if (history.length) {
      const details = document.createElement("details");
      details.className = "claim-history";
      const summary = document.createElement("summary");
      summary.textContent = `歷史認領紀錄（${history.length}）`;
      details.append(summary);
      history.forEach((claim) => details.append(createClaimRecordElement(claim)));
      itemClaimsContent.append(details);
    }
  };

  const showItemClaims = async (item) => {
    if (sessionState.currentUser?.role !== "admin") {
      showToast("權限不足，僅限管理員查看認領／審核內容");
      return;
    }
    activeClaimsItemId = item.id;
    itemClaimsDialog.dataset.itemId = String(item.id);
    itemClaimsName.textContent = item.name;
    itemClaimsContent.replaceChildren();
    const loading = document.createElement("p");
    loading.className = "muted";
    loading.textContent = "載入中...";
    itemClaimsContent.append(loading);
    if (typeof itemClaimsDialog.showModal === "function") itemClaimsDialog.showModal();
    else itemClaimsDialog.setAttribute("open", "");

    try {
      const claims = await fetchItemClaims(item.id);
      if (
        sessionState.currentUser?.role !== "admin"
        || activeClaimsItemId !== item.id
      ) return;
      renderItemClaims(claims);
    } catch (error) {
      if (activeClaimsItemId === item.id) {
        itemClaimsContent.replaceChildren();
        const message = document.createElement("p");
        message.className = "attempt-error";
        message.textContent = formatErrorMessage(error);
        itemClaimsContent.append(message);
      }
      showToast(formatErrorMessage(error));
    }
  };

  const closeItemClaimsDialog = () => {
    if (itemClaimsDialog.open && typeof itemClaimsDialog.close === "function") itemClaimsDialog.close();
    else itemClaimsDialog.removeAttribute("open");
    activeClaimsItemId = null;
    itemClaimsDialog.dataset.itemId = "";
    itemClaimsName.textContent = "";
    itemClaimsContent.replaceChildren();
  };

  const actionLabels = {
    create_item: "上架物品",
    update_item: "修改資料",
    delete_item: "刪除物品",
    submit_claim: "送出認領",
    claim_failed: "認領驗證失敗",
    claim_locked: "連錯鎖定帳號",
    unlock_claim_attempt: "解除單戶鎖定",
    cancel_claim: "住戶取消認領",
    change_status: "狀態變更",
  };

  const renderItemLogs = (logs) => {
    itemLogsContent.replaceChildren();
    if (!logs.length) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "目前沒有操作紀錄。";
      itemLogsContent.append(empty);
      return;
    }

    [...logs]
      .sort((left, right) => new Date(left.created_at) - new Date(right.created_at))
      .forEach((log) => {
        const entry = document.createElement("article");
        entry.className = "timeline-entry";
        const dot = document.createElement("span");
        dot.className = "timeline-dot";
        dot.setAttribute("aria-hidden", "true");
        const body = document.createElement("div");
        body.className = "timeline-body";
        const heading = document.createElement("h4");
        heading.textContent = actionLabels[log.action] || log.action;
        const time = document.createElement("time");
        time.className = "timeline-time";
        time.dateTime = log.created_at;
        time.textContent = formatLocalDateTime(log.created_at);
        const actor = document.createElement("span");
        actor.className = "timeline-time";
        actor.textContent = `操作者：${formatUserIdentity(
          log.actor_username,
          log.actor_unit,
          log.actor_id,
          "系統",
        )}`;
        const detail = document.createElement("p");
        detail.className = "timeline-detail";
        detail.textContent = log.detail || "無補充說明";
        body.append(heading, time, actor, detail);
        entry.append(dot, body);
        itemLogsContent.append(entry);
      });
  };

  const refreshItemLogs = async (itemId) => {
    const logs = await fetchItemLogs(itemId);
    if (
      sessionState.currentUser?.role !== "admin"
      || activeLogsItemId !== itemId
    ) return;
    renderItemLogs(logs);
  };

  const showItemLogs = async (item) => {
    if (sessionState.currentUser?.role !== "admin") {
      showToast("權限不足，僅限管理員查看紀錄");
      return;
    }
    activeLogsItemId = item.id;
    itemLogsDialog.dataset.itemId = String(item.id);
    itemLogsName.textContent = item.name;
    itemLogsContent.textContent = "載入中...";
    if (typeof itemLogsDialog.showModal === "function") itemLogsDialog.showModal();
    else itemLogsDialog.setAttribute("open", "");
    try {
      await refreshItemLogs(item.id);
    } catch (error) {
      closeItemLogsDialog();
      showToast(formatErrorMessage(error));
    }
  };

  const closeItemLogsDialog = () => {
    if (itemLogsDialog.open && typeof itemLogsDialog.close === "function") itemLogsDialog.close();
    else itemLogsDialog.removeAttribute("open");
    activeLogsItemId = null;
    itemLogsDialog.dataset.itemId = "";
    itemLogsName.textContent = "";
    itemLogsContent.textContent = "";
  };

  const renderItemAttempts = (records) => {
    itemAttemptsList.replaceChildren();
    if (!records.length) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "目前沒有認領嘗試紀錄。";
      itemAttemptsList.append(empty);
      return;
    }

    records.forEach((record) => {
      const row = document.createElement("article");
      row.className = "attempt-record";
      const header = document.createElement("div");
      header.className = "attempt-record-header";
      const identity = document.createElement("strong");
      identity.className = "attempt-record-identity";
      identity.textContent = formatUserIdentity(
        record.username,
        record.unit,
        record.claimant_id,
      );

      const locked = record.locked_at !== null;
      const state = document.createElement("span");
      state.className = `attempt-state-tag ${locked ? "locked" : record.wrong_count > 0 ? "counting" : "normal"}`;
      state.textContent = locked
        ? `已鎖定 · ${formatLocalDateTime(record.locked_at)}`
        : record.wrong_count > 0
          ? "錯誤累計中"
          : "已解除／正常";
      header.append(identity, state);

      const meta = document.createElement("div");
      meta.className = "attempt-record-meta";
      const wrongCount = document.createElement("span");
      wrongCount.textContent = `錯誤次數：${record.wrong_count}`;
      const updatedAt = document.createElement("span");
      updatedAt.textContent = `更新時間：${formatLocalDateTime(record.updated_at)}`;
      meta.append(wrongCount, updatedAt);

      const unlockButton = document.createElement("button");
      unlockButton.className = "button button-secondary unlock-attempt-button";
      unlockButton.type = "button";
      unlockButton.dataset.claimantId = String(record.claimant_id);
      unlockButton.disabled = !locked && record.wrong_count <= 0;
      unlockButton.textContent = unlockButton.disabled ? "已解除" : "解除鎖定";

      row.append(header, meta, unlockButton);
      itemAttemptsList.append(row);
    });
  };

  const refreshItemAttempts = async (itemId) => {
    const records = await fetchItemAttempts(itemId);
    if (
      sessionState.currentUser?.role !== "admin"
      || activeAttemptsItemId !== itemId
    ) return;
    activeAttemptRecords = records;
    renderItemAttempts(records);
  };

  const showItemAttempts = async (item) => {
    if (sessionState.currentUser?.role !== "admin") {
      showToast("權限不足，僅限管理員查看認領嘗試紀錄");
      return;
    }
    activeAttemptsItemId = item.id;
    activeAttemptRecords = [];
    itemAttemptsDialog.dataset.itemId = String(item.id);
    itemAttemptsName.textContent = item.name;
    itemAttemptsList.replaceChildren();
    const loading = document.createElement("p");
    loading.className = "muted";
    loading.textContent = "載入中...";
    itemAttemptsList.append(loading);
    if (typeof itemAttemptsDialog.showModal === "function") itemAttemptsDialog.showModal();
    else itemAttemptsDialog.setAttribute("open", "");
    try {
      await refreshItemAttempts(item.id);
    } catch (error) {
      if (activeAttemptsItemId === item.id) {
        itemAttemptsList.replaceChildren();
        const message = document.createElement("p");
        message.className = "attempt-error";
        message.textContent = formatErrorMessage(error);
        itemAttemptsList.append(message);
      }
      showToast(formatErrorMessage(error));
    }
  };

  const closeItemAttemptsDialog = () => {
    if (itemAttemptsDialog.open && typeof itemAttemptsDialog.close === "function") itemAttemptsDialog.close();
    else itemAttemptsDialog.removeAttribute("open");
    activeAttemptsItemId = null;
    activeAttemptRecords = [];
    itemAttemptsDialog.dataset.itemId = "";
    itemAttemptsName.textContent = "";
    itemAttemptsList.replaceChildren();
  };

  myClaimsList.addEventListener("click", async (event) => {
    const target = event.target.closest("[data-claim-action]");
    if (!target) return;
    const action = target.dataset.claimAction;
    if (action === "items") {
      navigateTo("items");
      return;
    }
    if (sessionState.currentUser?.role !== "resident") {
      showToast("我的認領僅限住戶帳號操作");
      return;
    }

    const claim = sessionState.myClaims.find(
      (entry) => entry.claim_id === Number(target.dataset.claimId),
    );
    if (!claim) return;

    if (action === "cancel") {
      if (!claim.can_cancel) return;
      if (!window.confirm(
        "確定要取消這筆認領申請嗎？取消後物品將恢復為保管中，認領額度也會立即釋放。",
      )) return;
      target.disabled = true;
      try {
        const result = await cancelClaim(claim.item_id);
        showToast(result.message, "success");
        await Promise.all([
          loadMyClaims(),
          loadItems({ refreshQuota: false }),
        ]);
        await refreshClaimQuota();
      } catch (error) {
        showToast(formatErrorMessage(error));
        if (target.isConnected) target.disabled = false;
      }
      return;
    }

    if (action === "reclaim") {
      if (!claim.can_reclaim || claim.locked_for_me) return;
      const today = new Date();
      const foundDate = claim.item_found_date
        || `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
      openClaimModal({
        id: claim.item_id,
        name: claim.item_name,
        category: claim.item_category,
        found_date: foundDate,
      }, sessionState.currentUser);
    }
  });

  itemsList.addEventListener("click", async (event) => {
    const target = event.target.closest("button");
    if (!target) return;
    const itemId = Number(target.dataset.itemId);
    const item = sessionState.currentItems.find((entry) => entry.id === itemId);
    if (!item) return;

    if (target.classList.contains("details-button")) {
      showItemDetails(item);
      return;
    }

    if (target.classList.contains("logs-button")) {
      await showItemLogs(item);
      return;
    }

    if (target.classList.contains("claims-button")) {
      await showItemClaims(item);
      return;
    }

    if (target.classList.contains("attempts-button")) {
      await showItemAttempts(item);
      return;
    }

    if (target.classList.contains("cancel-claim-button")) {
      if (sessionState.currentUser?.role !== "resident" || item.claimed_by_me !== true) {
        showToast("權限不足或目前沒有可取消的本人認領申請");
        return;
      }
      if (!window.confirm(`確定取消「${item.name}」的認領申請嗎？物品將恢復為保管中。`)) return;
      const detailsOpen = itemDetailsDialog.open && activeDetailsItemId === item.id;
      target.disabled = true;
      try {
        const result = await cancelClaim(item.id);
        showToast(result.message, "success");
        if (detailsOpen) showItemDetails(result.item, false);
        await loadItems();
      } catch (error) {
        showToast(formatErrorMessage(error));
        if (target.isConnected) target.disabled = false;
      }
      return;
    }

    if (target.classList.contains("claim-button")) {
      if (!sessionState.currentUser || sessionState.currentUser.role !== "resident") {
        showToast("權限不足，請使用住戶帳號認領");
        return;
      }
      if (item.locked_for_me === true) {
        showToast("您已鎖定此物品，不影響其他住戶；請洽管理室解除鎖定");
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
      const irreversibleWarning = status === "closed" ? "結案後無法復原。" : "";
      if (!window.confirm(`確定要將「${item.name}」${statusText}嗎？${irreversibleWarning}`)) return;
      try {
        await updateItemStatus(itemId, status);
        showToast("物品狀態已更新", "success");
        await loadItems();
      } catch (error) {
        showToast(formatErrorMessage(error));
      }
    }
  });

  itemAttemptsDialog.addEventListener("click", async (event) => {
    const target = event.target.closest(".unlock-attempt-button");
    if (!target) return;
    if (sessionState.currentUser?.role !== "admin") {
      showToast("權限不足，僅限管理員解除認領鎖定");
      return;
    }

    const itemId = activeAttemptsItemId;
    const claimantId = Number(target.dataset.claimantId);
    const record = activeAttemptRecords.find((entry) => entry.claimant_id === claimantId);
    if (itemId === null || !record) return;
    const identity = formatUserIdentity(
      record.username,
      record.unit,
      record.claimant_id,
    );
    if (!window.confirm(
      `確認解除 ${identity} 對此物品的認領鎖定？解除後錯誤次數會歸 0，並寫入稽核紀錄。`,
    )) return;

    target.disabled = true;
    try {
      await unlockClaimAttempt(itemId, claimantId);
    } catch (error) {
      showToast(formatErrorMessage(error));
      if (target.isConnected) target.disabled = false;
      return;
    }

    showToast(`已解除 ${identity} 的認領鎖定`, "success");
    try {
      await refreshItemAttempts(itemId);
    } catch (error) {
      showToast(formatErrorMessage(error));
    }
    if (itemLogsDialog.open && activeLogsItemId === itemId) {
      try {
        await refreshItemLogs(itemId);
      } catch (error) {
        showToast(formatErrorMessage(error));
      }
    }
    await loadItems();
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
      const detail = claimFields.querySelector('textarea[name="detail"]');
      if (detail?.value.trim()) payload.detail = detail.value.trim();
    }

    try {
      const result = await submitClaim(itemId, payload);
      claimDialog.close();
      showToast(result.message, "success");
      if (currentPage === "my-claims") {
        await Promise.all([loadMyClaims(), loadItems()]);
      } else {
        await loadItems();
      }
    } catch (error) {
      showToast(formatErrorMessage(error));
      if (currentPage === "my-claims") void loadMyClaims();
      if (error?.status === 409) {
        await loadItems();
        claimDialog.close();
      }
    }
  });

  document.getElementById("close-claim-button").addEventListener("click", () => claimDialog.close());
  document.getElementById("cancel-claim-button").addEventListener("click", () => claimDialog.close());
  document.getElementById("close-item-details-button").addEventListener("click", () => {
    itemDetailsDialog.close();
    activeDetailsItemId = null;
  });
  document.getElementById("close-item-claims-button").addEventListener("click", closeItemClaimsDialog);
  document.getElementById("close-item-logs-button").addEventListener("click", closeItemLogsDialog);
  document.getElementById("close-item-attempts-button").addEventListener("click", closeItemAttemptsDialog);
  document.getElementById("open-item-attempts-from-logs-button").addEventListener("click", async () => {
    if (sessionState.currentUser?.role !== "admin" || activeLogsItemId === null) {
      showToast("權限不足，僅限管理員查看認領嘗試紀錄");
      return;
    }
    await showItemAttempts({ id: activeLogsItemId, name: itemLogsName.textContent });
  });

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
    showPage("home");
  } catch (error) {
    showToast(formatErrorMessage(error));
    resetToLogin();
  }
}

playSplashAnimation();
initializeApp();
