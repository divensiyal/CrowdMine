const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

const AUTH_STORAGE_KEY = "crowdmine_auth";

function getToken() {
  const storedAuth = localStorage.getItem(AUTH_STORAGE_KEY);

  if (!storedAuth) {
    return null;
  }

  try {
    return JSON.parse(storedAuth).token || null;
  } catch {
    return null;
  }
}

// FastAPI returns validation errors (422) as a list of
// { loc, msg } objects. Turn those into a readable sentence.
export function formatErrorDetail(detail, fallback) {
  if (!detail) {
    return fallback;
  }

  if (typeof detail === "string") {
    return detail;
  }

  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "string") {
          return item;
        }

        const field = Array.isArray(item.loc)
          ? item.loc.filter((part) => part !== "body").join(".")
          : "";

        const message = (item.msg || "").replace(/^Value error, /, "");

        return field ? `${field}: ${message}` : message;
      })
      .join(" ");
  }

  return JSON.stringify(detail);
}

function handleExpiredSession(endpoint, status, hadToken) {
  const isAuthEndpoint = endpoint.startsWith("/api/auth/login") ||
    endpoint.startsWith("/api/auth/register");

  if (status === 401 && hadToken && !isAuthEndpoint) {
    localStorage.removeItem(AUTH_STORAGE_KEY);

    if (window.location.pathname !== "/login") {
      window.location.assign("/login?expired=1");
    }
  }
}

async function request(endpoint, options = {}) {
  const token = getToken();
  const isFormData = options.body instanceof FormData;

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers: {
      ...(!isFormData && {
        "Content-Type": "application/json",
      }),

      ...(token && {
        Authorization: `Bearer ${token}`,
      }),

      ...options.headers,
    },
  });

  if (!response.ok) {
    let data = null;

    try {
      data = await response.json();
    } catch {
      // Non-JSON error body; fall back to a generic message.
    }

    handleExpiredSession(endpoint, response.status, Boolean(token));

    const error = new Error(
      formatErrorDetail(
        data?.detail || data?.error?.message,
        "Something went wrong with the request."
      )
    );

    error.status = response.status;
    error.data = data;

    throw error;
  }

  return response;
}

async function apiClient(endpoint, options = {}) {
  const response = await request(endpoint, options);

  try {
    return await response.json();
  } catch {
    return null;
  }
}

// Download a file from an authenticated endpoint and save it in the browser.
export async function apiDownload(endpoint, fallbackFilename) {
  const response = await request(endpoint);
  const blob = await response.blob();

  const disposition = response.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename="?([^";]+)"?/i);
  const filename = match ? match[1] : fallbackFilename;

  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");

  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();

  URL.revokeObjectURL(url);
}

export default apiClient;
