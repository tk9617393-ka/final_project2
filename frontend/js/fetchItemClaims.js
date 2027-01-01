import { apiRequest } from "./apiRequest.js";

export function fetchItemClaims(itemId) {
  return apiRequest(`/api/items/${itemId}/claims`);
}
