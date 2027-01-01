import { apiRequest } from "./apiRequest.js";

export function fetchOverdueItems() {
  return apiRequest("/api/items/overdue");
}
