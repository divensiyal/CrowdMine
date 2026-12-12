import apiClient from "./client";

export async function createContribution(contributionData) {
  return apiClient("/api/contributions/", {
    method: "POST",
    body: JSON.stringify(contributionData),
  });
}

// Records typed into the dynamic form generated from the schema.
export async function submitFormContribution(requestId, records, notes) {
  return apiClient("/api/contributions/form", {
    method: "POST",
    body: JSON.stringify({
      request_id: Number(requestId),
      records,
      notes: notes || null,
    }),
  });
}

export async function getMyContributions() {
  return apiClient("/api/contributions/");
}

export async function getContribution(contributionId) {
  return apiClient(`/api/contributions/${contributionId}`);
}

// decision: "accept" | "reject"
export async function reviewContribution(contributionId, decision, notes) {
  return apiClient(`/api/contributions/${contributionId}/review`, {
    method: "PUT",
    body: JSON.stringify({
      decision,
      notes: notes || null,
    }),
  });
}

export async function withdrawContribution(contributionId) {
  return apiClient(`/api/contributions/${contributionId}`, {
    method: "DELETE",
  });
}
