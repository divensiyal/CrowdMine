import apiClient from "./client";

// Upload a CSV / TSV / Excel / JSON file as a contribution.
// The backend validates it against the request schema and returns
// { contribution_id, status, validation } where validation is the
// full pipeline report.
export async function uploadContributionFile(requestId, file, notes) {
  const formData = new FormData();

  formData.append("file", file);

  if (notes) {
    formData.append("notes", notes);
  }

  return apiClient(`/api/uploads/?request_id=${requestId}`, {
    method: "POST",
    body: formData,
  });
}
