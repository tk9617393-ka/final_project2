import { apiRequest } from "./apiRequest.js";

export function cancelClaim(itemId) {
  return apiRequest(`/api/items/${itemId}/claims/cancel`, {
    method: "POST",
  });
}
