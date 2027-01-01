import { apiRequest } from "./apiRequest.js";

export function fetchMyClaims() {
  return apiRequest("/api/me/claims");
}
