import { apiRequest } from "./apiRequest.js";

export function deleteItem(itemId) {
  return apiRequest(`/api/items/${itemId}`, { method: "DELETE" });
}
