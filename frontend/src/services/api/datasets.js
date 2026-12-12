import apiClient, { apiDownload } from "./client";

export async function getDatasets({ mine = false } = {}) {
  return apiClient(`/api/datasets/${mine ? "?mine=true" : ""}`);
}

export async function getDataset(datasetId) {
  return apiClient(`/api/datasets/${datasetId}`);
}

export async function updateDataset(datasetId, datasetData) {
  return apiClient(`/api/datasets/${datasetId}`, {
    method: "PUT",
    body: JSON.stringify(datasetData),
  });
}

export async function deleteDataset(datasetId) {
  return apiClient(`/api/datasets/${datasetId}`, {
    method: "DELETE",
  });
}

export async function createDataset(datasetData) {
  return apiClient("/api/datasets/", {
    method: "POST",
    body: JSON.stringify(datasetData),
  });
}

// Grant access to a restricted dataset by username.
export async function grantDatasetAccess(datasetId, username) {
  return apiClient(`/api/datasets/${datasetId}/access`, {
    method: "POST",
    body: JSON.stringify({
      username: String(username).trim(),
    }),
  });
}

export async function revokeDatasetAccess(datasetId, userId) {
  return apiClient(
    `/api/datasets/${datasetId}/access/${userId}`,
    {
      method: "DELETE",
    }
  );
}

export async function previewDataset(datasetId, limit = 50) {
  return apiClient(`/api/datasets/${datasetId}/preview?limit=${limit}`);
}

// format: "csv" | "json" | "xlsx"
export async function downloadDataset(datasetId, format = "csv") {
  return apiDownload(
    `/api/datasets/${datasetId}/download?format=${format}`,
    `dataset_${datasetId}.${format}`
  );
}
