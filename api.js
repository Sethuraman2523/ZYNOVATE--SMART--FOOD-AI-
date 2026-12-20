const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1';

function extractErrorMessage(payload, fallback) {
  if (!payload) return fallback;
  if (typeof payload.detail === 'string') return payload.detail;
  if (payload.detail && typeof payload.detail === 'object') {
    if (typeof payload.detail.message === 'string') return payload.detail.message;
    if (Array.isArray(payload.detail) && payload.detail.length > 0) {
      return payload.detail.map((d) => d.msg || JSON.stringify(d)).join('; ');
    }
  }
  if (typeof payload.message === 'string') return payload.message;
  return fallback;
}

async function request(path, options = {}) {
  const token = localStorage.getItem('zynovate_token');
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
    ...options,
  });

  if (response.status === 204) return null;

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(extractErrorMessage(data, `Request failed (HTTP ${response.status})`));
  }
  return data;
}

export const api = {
  // Auth
  login: (email, password) =>
    request('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  logout: () => request('/auth/logout', { method: 'POST' }),
  me: () => request('/auth/me'),

  // Categories & Products
  categories: () => request('/categories'),
  products: (pageSize = 100) => request(`/products?page=1&page_size=${pageSize}`),
  createProduct: (product) =>
    request('/products', { method: 'POST', body: JSON.stringify(product) }),

  // Inventory & Batches
  inventory: (pageSize = 100) => request(`/inventory?page=1&page_size=${pageSize}`),
  batches: (pageSize = 100) => request(`/batches?page=1&page_size=${pageSize}`),
  nearExpiryBatches: () => request('/batches/near-expiry'),
  createBatch: (batch) =>
    request('/batches', { method: 'POST', body: JSON.stringify(batch) }),
  verifyBatch: (batchId, notes = 'Staff safety verification completed') =>
    request(`/batches/${batchId}/verify`, { method: 'POST', body: JSON.stringify({ notes }) }),
  markBatchUnsafe: (batchId, notes = 'Marked unsafe during inspection') =>
    request(`/batches/${batchId}/mark-unsafe`, { method: 'POST', body: JSON.stringify({ notes }) }),

  // Sales
  sales: (pageSize = 50) => request(`/sales?page=1&page_size=${pageSize}`),
  createSale: (payload) =>
    request('/sales', { method: 'POST', body: JSON.stringify(payload) }),

  // AI Demand Prediction
  predictions: (pageSize = 50) => request(`/predictions?page=1&page_size=${pageSize}`),
  createPrediction: (batchId, predictionHorizonHours = 6) =>
    request('/predictions', {
      method: 'POST',
      body: JSON.stringify({
        batch_id: Number(batchId),
        prediction_horizon_hours: predictionHorizonHours,
        lookback_days: 14,
      }),
    }),

  // Dynamic Pricing
  pricingHistory: (pageSize = 50) => request(`/pricing/history?page=1&page_size=${pageSize}`),
  recommendPrice: (batchId, predictionId = null) =>
    request('/pricing/recommend', {
      method: 'POST',
      body: JSON.stringify({
        batch_id: Number(batchId),
        ...(predictionId ? { prediction_id: Number(predictionId) } : {}),
      }),
    }),
  approvePrice: (priceHistoryId, reason = 'Approved by manager') =>
    request(`/pricing/${priceHistoryId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
  rejectPrice: (priceHistoryId, reason = 'Rejected by manager') =>
    request(`/pricing/${priceHistoryId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  // Surplus, Partners & Donations
  surplus: (pageSize = 50) => request(`/surplus?page=1&page_size=${pageSize}`),
  assessSurplus: () => request('/surplus/assess', { method: 'POST' }),
  partners: (pageSize = 50) => request(`/partners?page=1&page_size=${pageSize}`),
  createPartner: (partner) =>
    request('/partners', { method: 'POST', body: JSON.stringify(partner) }),
  verifyPartner: (partnerId) =>
    request(`/partners/${partnerId}/verify`, { method: 'POST' }),
  donations: (pageSize = 50) => request(`/donations?page=1&page_size=${pageSize}`),
  createDonation: (donation) =>
    request('/donations', { method: 'POST', body: JSON.stringify(donation) }),
  acceptDonation: (donationId) =>
    request(`/donations/${donationId}/accept`, { method: 'POST' }),
  collectDonation: (donationId) =>
    request(`/donations/${donationId}/collect`, { method: 'POST' }),
  handoverDonation: (donationId, notes = 'Handover confirmed') =>
    request(`/donations/${donationId}/handover`, {
      method: 'POST',
      body: JSON.stringify({ handover_notes: notes }),
    }),
  cancelDonation: (donationId, reason = 'Cancelled by store') =>
    request(`/donations/${donationId}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  // Notifications
  notifications: (pageSize = 50) => request(`/notifications?page=1&page_size=${pageSize}`),
  markNotificationRead: (notificationId) =>
    request(`/notifications/${notificationId}/read`, { method: 'POST' }),

  // Analytics
  analyticsOverview: (period = 'monthly') => request(`/analytics/overview?period=${period}`),
  analyticsSummary: (days = 30) => request(`/analytics/summary?granularity=daily&days=${days}`),
};
