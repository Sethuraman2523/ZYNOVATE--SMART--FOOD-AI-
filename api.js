const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api';

async function request(path, options = {}) {
  const token = localStorage.getItem('zynovate_token');
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers },
    ...options,
  });
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail || 'Unable to reach the backend');
  return response.status === 204 ? null : response.json();
}

export const api = {
  login: (email, password) => request('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  inventory: () => request('/inventory'),
  createProduct: (product) => request('/products', { method: 'POST', body: JSON.stringify(product) }),
  prediction: () => request('/predictions/latest'),
  prices: () => request('/pricing/recommendations'),
  donations: () => request('/donations'),
};
