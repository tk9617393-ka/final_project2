import { apiRequest } from "./apiRequest.js";

export function unlockClaimAttempt(itemId, claimantId) {
  return apiRequest(`/api/items/${itemId}/attempts/${claimantId}/unlock`, {
    method: "POST",
  });
}
