import apiClient from "./client";

// Public information; these work without logging in.

export async function searchPublic(query) {
  return apiClient(`/api/public/search?q=${encodeURIComponent(query)}`);
}

export async function getPublicProfile(username) {
  return apiClient(`/api/public/users/${encodeURIComponent(username)}`);
}

export async function getCategories() {
  return apiClient("/api/public/categories");
}
