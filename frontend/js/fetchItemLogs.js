import { apiRequest } from "./apiRequest.js";

export function fetchItemLogs(itemId) {
  return apiRequest(`/api/items/${itemId}/logs`);
}
