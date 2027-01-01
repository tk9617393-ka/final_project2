import { apiRequest } from "./apiRequest.js";

export function fetchItems(filters = {}) {
  const params = new URLSearchParams();
  if (filters.category) params.set("category", filters.category);
  if (filters.status) params.set("status", filters.status);
  if (filters.keyword) params.set("keyword", filters.keyword);
  const query = params.toString();
  return apiRequest(`/api/items${query ? `?${query}` : ""}`);
}
