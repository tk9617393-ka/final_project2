import { apiRequest } from "./apiRequest.js";

export function fetchItemAttempts(itemId) {
  return apiRequest(`/api/items/${itemId}/attempts`);
}
