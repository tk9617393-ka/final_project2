export function resetSessionState(options) {
  localStorage.removeItem("lost_found_token");

  options.sessionState.currentUser = null;
  options.sessionState.currentItems = [];
  options.sessionState.myClaims = [];

  if (options.stopKeywordSearch) options.stopKeywordSearch();
  if (options.clearPhoto) options.clearPhoto();

  document.getElementById("items-list").innerHTML = "";
  document.getElementById("category-filter").value = "";
  document.getElementById("status-filter").value = "";
  document.getElementById("keyword-filter").value = "";
  document.getElementById("overdue-filter").checked = false;

  document.getElementById("create-item-form").reset();
  const today = new Date();
  const todayString = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  const foundDate = document.getElementById("create-found-date");
  foundDate.value = todayString;
  foundDate.max = todayString;
  if (options.resetCreateCategory) options.resetCreateCategory();

  document.getElementById("login-form").reset();

  const claimDialog = document.getElementById("claim-dialog");
  if (claimDialog.open) claimDialog.close();
  const itemDetailsDialog = document.getElementById("item-details-dialog");
  if (itemDetailsDialog.open) itemDetailsDialog.close();
  document.getElementById("item-details-name").textContent = "";
  document.getElementById("item-details-content").replaceChildren();
  const itemClaimsDialog = document.getElementById("item-claims-dialog");
  if (itemClaimsDialog.open) itemClaimsDialog.close();
  itemClaimsDialog.dataset.itemId = "";
  document.getElementById("item-claims-name").textContent = "";
  document.getElementById("item-claims-content").replaceChildren();
  const itemLogsDialog = document.getElementById("item-logs-dialog");
  if (itemLogsDialog.open) itemLogsDialog.close();
  itemLogsDialog.dataset.itemId = "";
  document.getElementById("item-logs-name").textContent = "";
  document.getElementById("item-logs-content").textContent = "";
  const itemAttemptsDialog = document.getElementById("item-attempts-dialog");
  if (itemAttemptsDialog.open) itemAttemptsDialog.close();
  itemAttemptsDialog.dataset.itemId = "";
  document.getElementById("item-attempts-name").textContent = "";
  document.getElementById("item-attempts-list").replaceChildren();
  document.getElementById("claim-quota-panel").hidden = true;
  document.getElementById("claim-quota-panel").classList.remove("is-full");
  document.getElementById("claim-quota-count").textContent = "";
  document.getElementById("claim-quota-message").textContent = "";
  document.getElementById("my-claims-count-badge").textContent = "";
  document.getElementById("my-claims-count-badge").hidden = true;
  document.getElementById("my-claims-list").replaceChildren();
  document.getElementById("my-claims-quota-panel").classList.remove("is-full");
  document.getElementById("my-claims-quota-count").textContent = "";
  document.getElementById("my-claims-quota-message").textContent = "";
  document.getElementById("my-claims-tab-all-count").textContent = "0";
  document.getElementById("my-claims-tab-pending-count").textContent = "0";
  document.getElementById("my-claims-tab-approved-count").textContent = "0";
  document.getElementById("my-claims-tab-rejected-count").textContent = "0";
  document.querySelectorAll(".my-claims-tab").forEach((tab) => {
    const selected = tab.dataset.claimFilter === "all";
    tab.classList.toggle("is-active", selected);
    tab.setAttribute("aria-selected", String(selected));
  });
  document.getElementById("admin-create-panel").hidden = true;
  document.getElementById("management-dashboard").hidden = false;
  if (options.onReset) options.onReset();
}
