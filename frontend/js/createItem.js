import { apiRequest } from "./apiRequest.js";

export function createItem(payload) {
  return apiRequest("/api/items", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
