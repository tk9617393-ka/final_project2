import { apiRequest } from "./apiRequest.js";

export function submitClaim(itemId, payload) {
  return apiRequest(`/api/items/${itemId}/claims`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
