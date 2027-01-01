import { apiRequest } from "./apiRequest.js";

export function fetchClaimQuota() {
  return apiRequest("/api/me/claims/summary");
}
