import apiClient from "./client";

// Checks records while they are being entered, against the data already
// collected for the request. Nothing is saved.
export async function checkRecords(requestId, records) {
  return apiClient("/api/ai-validation/check-records", {
    method: "POST",
    body: JSON.stringify({
      request_id: Number(requestId),
      records,
    }),
  });
}

// The full AI validation report saved when a contribution was uploaded.
export async function getContributionReport(contributionId) {
  return apiClient(
    `/api/ai-validation/contributions/${contributionId}`
  );
}

// The request owner's review queue: contributions with their check
// status, those needing attention first.
export async function getRequestReviewQueue(requestId) {
  return apiClient(
    `/api/ai-validation/requests/${requestId}/contributions`
  );
}

// Checks a file the moment it is chosen, before it is uploaded. Accepts
// CSV, JSON, TXT, ZIP or a single image. Nothing is saved.
export async function precheckFile(requestId, file) {
  let token;

  try {
    token = JSON.parse(localStorage.getItem("crowdmine_auth"))?.token;
  } catch {
    token = null;
  }

  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(
    `${import.meta.env.VITE_API_BASE_URL}/api/ai-validation/precheck?request_id=${requestId}`,
    {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    }
  );

  const data = await response.json().catch(() => null);

  if (!response.ok) {
    const error = new Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Unable to check this file."
    );
    error.status = response.status;
    throw error;
  }

  return data;
}

// Records which unusual values the contributor confirmed as correct, so
// the requester sees "confirmed by contributor" in the report.
export async function confirmFindings(contributionId, confirmations) {
  return apiClient(`/api/ai-validation/contributions/${contributionId}/confirmations`, {
    method: "POST",
    body: JSON.stringify({ confirmations }),
  });
}

function authToken() {
  try {
    return JSON.parse(localStorage.getItem("crowdmine_auth"))?.token;
  } catch {
    return null;
  }
}

// For responses that are files rather than JSON (images, downloads).
async function fetchFile(endpoint) {
  const token = authToken();
  const response = await fetch(`${import.meta.env.VITE_API_BASE_URL}${endpoint}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });

  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const error = new Error(typeof data?.detail === "string" ? data.detail : "Unable to load the file.");
    error.status = response.status;
    throw error;
  }

  return response;
}

// The request owner's review of flagged entries: every flagged row or
// image across contributions, with reasons and the owner's decision.
export async function getFlaggedEntries(requestId) {
  return apiClient(`/api/ai-validation/requests/${requestId}/flagged`);
}

// decisions: [{ contribution_id, row, decision: "removed" | "kept" | null }]
export async function decideFlaggedEntries(requestId, decisions) {
  return apiClient(`/api/ai-validation/requests/${requestId}/flagged/decisions`, {
    method: "POST",
    body: JSON.stringify({ decisions }),
  });
}

// Removes every flagged entry still pending; kept ones stay kept.
export async function removeAllFlaggedEntries(requestId) {
  return apiClient(`/api/ai-validation/requests/${requestId}/flagged/remove-all`, {
    method: "POST",
  });
}

// An object URL for a flagged image; revoke it when no longer shown.
export async function getFlaggedImageUrl(requestId, contributionId, row) {
  const response = await fetchFile(
    `/api/ai-validation/requests/${requestId}/flagged/${contributionId}/${row}/image`
  );
  return URL.createObjectURL(await response.blob());
}

// Downloads all contributed data without the removed entries.
export async function downloadCleanData(requestId) {
  const response = await fetchFile(`/api/ai-validation/requests/${requestId}/clean-data`);
  const disposition = response.headers.get("Content-Disposition") || "";
  const name = disposition.match(/filename="([^"]+)"/)?.[1] || `request_${requestId}_clean.csv`;
  const url = URL.createObjectURL(await response.blob());

  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
