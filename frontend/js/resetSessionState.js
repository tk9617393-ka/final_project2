export function resetSessionState(options) {
  localStorage.removeItem("lost_found_token");

  options.sessionState.currentUser = null;
  options.sessionState.currentItems = [];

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
  document.getElementById("admin-create-panel").hidden = true;

  document.getElementById("login-section").hidden = false;
  document.getElementById("app-section").hidden = true;
  document.getElementById("session-panel").hidden = true;
  document.getElementById("app-header").hidden = true;
}
