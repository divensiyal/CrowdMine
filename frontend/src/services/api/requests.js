import apiClient from "./client";

export async function createRequest(requestData) {
  return apiClient("/api/requests/", {
    method: "POST",
    body: JSON.stringify(requestData),
  });
}

export async function getMyRequests() {
  return apiClient("/api/requests/");
}

export async function getRequest(requestId) {
  return apiClient(`/api/requests/${requestId}`);
}

export async function updateRequest(requestId, requestData) {
  return apiClient(`/api/requests/${requestId}`, {
    method: "PUT",
    body: JSON.stringify(requestData),
  });
}

export async function deleteRequest(requestId) {
  return apiClient(`/api/requests/${requestId}`, {
    method: "DELETE",
  });
}

export async function publishRequest(requestId) {
  return apiClient(`/api/requests/${requestId}/publish`, {
    method: "PUT",
  });
}

export async function closeRequest(requestId) {
  return apiClient(`/api/requests/${requestId}/close`, {
    method: "PUT",
  });
}

// Publishes a closed request again so it can collect more data.
export async function reopenRequest(requestId) {
  return apiClient(`/api/requests/${requestId}/reopen`, {
    method: "PUT",
  });
}

// Other people's published requests, optionally filtered by words
// (q) and by category.
export async function discoverRequests({ q, category } = {}) {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (category) params.set("category", category);
  const query = params.toString();

  return apiClient(`/api/requests/discover${query ? `?${query}` : ""}`);
}