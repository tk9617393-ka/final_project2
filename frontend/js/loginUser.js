import { apiRequest } from "./apiRequest.js";

export function loginUser(username, password) {
  return apiRequest("/api/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}
