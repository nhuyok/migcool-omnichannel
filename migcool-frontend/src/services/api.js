const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.PROD ? "/api" : "http://127.0.0.1:8000/api");

const AUTH_STORAGE_KEY = "migcoolCurrentUser";

async function parseApiResponse(response) {
  const contentType = response.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await response.json() : null;

  if (!response.ok) {
    const error = new Error(`API error: ${response.status}`);
    error.status = response.status;
    error.data = payload;
    throw error;
  }

  return payload;
}

function getAuthHeaders() {
  const currentUser = getCurrentUser();
  if (!currentUser?.token) return {};
  return { Authorization: `Token ${currentUser.token}` };
}

function buildQueryString(params = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, value);
    }
  });
  const queryString = query.toString();
  return queryString ? `?${queryString}` : "";
}

export async function apiRequest(endpoint, options = {}) {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...getAuthHeaders(),
      ...(options.headers || {}),
    },
  });
  return parseApiResponse(response);
}

// ─── Auth ────────────────────────────────────────────────────────────────────

export function getCurrentUser() {
  const rawValue = window.localStorage.getItem(AUTH_STORAGE_KEY);
  if (!rawValue) return null;
  try {
    return JSON.parse(rawValue);
  } catch {
    window.localStorage.removeItem(AUTH_STORAGE_KEY);
    return null;
  }
}

export function saveCurrentUser(user) {
  window.localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(user));
}

export function clearCurrentUser() {
  window.localStorage.removeItem(AUTH_STORAGE_KEY);
}

export function isAuthenticated() {
  return Boolean(getCurrentUser());
}

export function isAdminUser(user = getCurrentUser()) {
  return Boolean(user && (user.is_superuser || user.role === "admin"));
}

export async function loginUser(payload) {
  const user = await apiRequest("/auth/login/", {
    method: "POST",
    body: JSON.stringify({
      username_or_email: payload.usernameOrEmail,
      password: payload.password,
    }),
  });
  saveCurrentUser(user);
  return user;
}

// ─── Users ───────────────────────────────────────────────────────────────────

export function getUsers() {
  return apiRequest("/users/");
}

export function createUser(payload) {
  return apiRequest("/users/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateUser(id, payload) {
  return apiRequest(`/users/${id}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteUser(id) {
  return apiRequest(`/users/${id}/`, {
    method: "DELETE",
  });
}

// ─── Tickets & Dashboard ─────────────────────────────────────────────────────

export function getTickets(params) {
  return apiRequest(`/tickets/${buildQueryString(params)}`);
}

export function updateTicket(id, payload) {
  return apiRequest(`/tickets/${id}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteTicket(id) {
  return apiRequest(`/tickets/${id}/`, {
    method: "DELETE",
  });
}

export function getDashboardMetrics(params = {}) {
  return apiRequest(`/tickets/dashboard/${buildQueryString(params)}`);
}

// ─── Customers ───────────────────────────────────────────────────────────────

export function getCustomers(params) {
  return apiRequest(`/customers/${buildQueryString(params)}`);
}

export function deleteCustomer(id) {
  return apiRequest(`/customers/${id}/`, {
    method: "DELETE",
  });
}

// ─── Conversations ───────────────────────────────────────────────────────────

export function getConversations(params) {
  return apiRequest(`/conversations/${buildQueryString(params)}`);
}

export function getConversationMessages(id) {
  return apiRequest(`/conversations/${id}/messages/`);
}

export function sendConversationMessage(id, payload) {
  return apiRequest(`/conversations/${id}/messages/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// ─── AI Analyses ─────────────────────────────────────────────────────────────

export function getAIAnalysisByTicket(ticketId) {
  return apiRequest(`/ticket-ai-analyses/${buildQueryString({ ticket: ticketId })}`);
}
