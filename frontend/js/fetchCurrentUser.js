import { apiRequest } from "./apiRequest.js";

export function fetchCurrentUser() {
  return apiRequest("/api/me");
}
