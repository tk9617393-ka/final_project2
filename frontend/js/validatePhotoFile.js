export function validatePhotoFile(file) {
  if (!file) return null;
  if (!/\.(jpg|jpeg|png|webp)$/i.test(file.name) && !/^image\/(jpeg|png|webp)$/i.test(file.type)) {
    return "僅支援 JPG、JPEG、PNG、WEBP 圖片格式";
  }
  if (file.size > 5 * 1024 * 1024) {
    return "圖片大小不可超過 5MB";
  }
  return null;
}
