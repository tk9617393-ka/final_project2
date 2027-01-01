import { apiRequest } from "./apiRequest.js";

export function logoutUser() {
  return apiRequest("/api/logout", { method: "POST" });
}
