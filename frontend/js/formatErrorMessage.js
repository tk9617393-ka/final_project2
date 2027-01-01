export function formatErrorMessage(error) {
  if (error instanceof Error && error.message) return error.message;
  if (typeof error === "string") return error;
  if (error?.detail && typeof error.detail === "string") return error.detail;
  return "操作失敗，請稍後再試";
}
