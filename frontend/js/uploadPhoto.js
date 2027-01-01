import { apiRequest } from "./apiRequest.js";

export function uploadPhoto(file, category) {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest(`/api/upload?category=${encodeURIComponent(category)}`, {
    method: "POST",
    body: formData,
  });
}
