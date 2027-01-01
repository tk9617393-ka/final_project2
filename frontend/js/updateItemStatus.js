import { apiRequest } from "./apiRequest.js";

export function updateItemStatus(itemId, status) {
  return apiRequest(`/api/items/${itemId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });
}
