import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from './api';

const nav = [
  ['overview', 'Overview', '▦'],
  ['inventory', 'Inventory & Batches', '□'],
  ['prediction', 'AI Prediction', '✦'],
  ['pricing', 'Dynamic Pricing', '◈'],
  ['donations', 'Surplus & Donations', '♡'],
  ['notifications', 'Notifications', '◔'],
  ['analytics', 'Analytics', '◫'],
];

const Icon = ({ name }) => <span className="icon">{name}</span>;

function fmtMoney(val) {
  const num = Number(val ?? 0);
  return `₹ ${Number.isFinite(num) ? num.toFixed(2) : '0.00'}`;
}

function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleString();
}

function statusBadgeClass(status) {
  const s = String(status || '').toUpperCase();
  if (['EXPIRED', 'UNSAFE', 'RECALLED', 'REJECTED', 'CANCELLED', 'CRITICAL', 'HIGH'].includes(s)) return 'urgent';
  if (['NEAR_EXPIRY', 'PENDING', 'REQUESTED', 'ACCEPTED', 'COLLECTED', 'SCHEDULED', 'MEDIUM', 'LOW_STOCK'].includes(s)) return 'watch';
  return 'healthy';
}

export default function App() {
  const [user, setUser] = useState(() => {
    try {
      const raw = localStorage.getItem('zynovate_user');
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [page, setPage] = useState('overview');
  const [notice, setNotice] = useState('');
  const [errorBanner, setErrorBanner] = useState('');
  const [loading, setLoading] = useState(false);

  const [categories, setCategories] = useState([]);
  const [products, setProducts] = useState([]);
  const [inventory, setInventory] = useState([]);
  const [batches, setBatches] = useState([]);
  const [nearExpiry, setNearExpiry] = useState([]);
  const [predictions, setPredictions] = useState([]);
  const [pricingHistory, setPricingHistory] = useState([]);
  const [surplusList, setSurplusList] = useState([]);
  const [partners, setPartners] = useState([]);
  const [donations, setDonations] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [analyticsOverview, setAnalyticsOverview] = useState(null);
  const [analyticsSummary, setAnalyticsSummary] = useState(null);

  const notify = useCallback((msg) => {
    setErrorBanner('');
    setNotice(msg);
  }, []);

  const reportError = useCallback((err) => {
    const msg = err?.message || String(err) || 'An unexpected error occurred.';
    setErrorBanner(msg);
  }, []);

  const refreshAll = useCallback(async () => {
    if (!localStorage.getItem('zynovate_token')) return;
    setLoading(true);
    try {
      const results = await Promise.allSettled([
        api.categories(),
        api.products(),
        api.inventory(),
        api.batches(),
        api.nearExpiryBatches(),
        api.predictions(),
        api.pricingHistory(),
        api.surplus(),
        api.partners(),
        api.donations(),
        api.notifications(),
        api.analyticsOverview('monthly'),
        api.analyticsSummary(30),
      ]);

      const val = (idx, fallback) =>
        results[idx].status === 'fulfilled' && results[idx].value != null
          ? results[idx].value
          : fallback;

      setCategories(Array.isArray(val(0, [])) ? val(0, []) : []);
      setProducts(val(1, { items: [] }).items || []);
      setInventory(val(2, { items: [] }).items || []);
      setBatches(val(3, { items: [] }).items || []);
      setNearExpiry(Array.isArray(val(4, [])) ? val(4, []) : []);
      setPredictions(val(5, { items: [] }).items || []);
      setPricingHistory(val(6, { items: [] }).items || []);
      setSurplusList(val(7, { items: [] }).items || []);
      setPartners(val(8, { items: [] }).items || []);
      setDonations(val(9, { items: [] }).items || []);
      setNotifications(val(10, { items: [] }).items || []);
      setAnalyticsOverview(val(11, null));
      setAnalyticsSummary(val(12, null));
    } catch (err) {
      reportError(err);
    } finally {
      setLoading(false);
    }
  }, [reportError]);

  useEffect(() => {
    if (user) refreshAll();
  }, [user, refreshAll]);

  const handleSignOut = async () => {
    try {
      await api.logout();
    } catch {
      // Ignore logout network error on signout
    }
    localStorage.removeItem('zynovate_token');
    localStorage.removeItem('zynovate_user');
    setUser(null);
  };

  const unreadCount = useMemo(
    () => notifications.filter((n) => !n.is_read).length,
    [notifications]
  );

  const content = useMemo(() => {
    const props = {
      user,
      categories,
      products,
      inventory,
      batches,
      nearExpiry,
      predictions,
      pricingHistory,
      surplusList,
      partners,
      donations,
      notifications,
      analyticsOverview,
      analyticsSummary,
      refreshAll,
      notify,
      reportError,
      setPage,
    };

    switch (page) {
      case 'overview':
        return <Overview {...props} />;
      case 'inventory':
        return <InventoryPage {...props} />;
      case 'prediction':
        return <PredictionPage {...props} />;
      case 'pricing':
        return <PricingPage {...props} />;
      case 'donations':
        return <DonationsPage {...props} />;
      case 'notifications':
        return <NotificationsPage {...props} />;
      case 'analytics':
        return <AnalyticsPage {...props} />;
      default:
        return <Overview {...props} />;
    }
  }, [
    page,
    user,
    categories,
    products,
    inventory,
    batches,
    nearExpiry,
    predictions,
    pricingHistory,
    surplusList,
    partners,
    donations,
    notifications,
    analyticsOverview,
    analyticsSummary,
    refreshAll,
    notify,
    reportError,
  ]);

  if (!user) {
    return (
      <Login
        onLogin={(userData) => {
          localStorage.setItem('zynovate_user', JSON.stringify(userData));
          setUser(userData);
        }}
      />
    );
  }

  const currentNav = nav.find((x) => x[0] === page);

  return (
    <div className="shell">
      <aside>
        <div className="brand">
          <b>Z</b>
          <span>
            FreshPulse AI<small>ZYNOVATE SMART FOOD</small>
          </span>
        </div>
        <nav>
          {nav.map(([key, label, glyph]) => (
            <button
              className={page === key ? 'active' : ''}
              onClick={() => setPage(key)}
              key={key}
            >
              <Icon name={glyph} />
              {label}
              {key === 'notifications' && unreadCount > 0 ? ` (${unreadCount})` : ''}
            </button>
          ))}
        </nav>
        <div className="side-bottom">
          <div className="user-dot">{(user.full_name || user.email || 'Z')[0].toUpperCase()}</div>
          <span>
            {user.full_name || user.email}
            <small>{user.role || 'STAFF'}</small>
          </span>
          <button className="logout" onClick={handleSignOut}>
            Sign out
          </button>
        </div>
      </aside>
      <main>
        <header>
          <div>
            <p className="eyebrow">REAL-TIME DYNAMIC FOOD PRICING & SURPLUS CLEARANCE</p>
            <h1>{currentNav?.[1] || 'Dashboard'}</h1>
          </div>
          <div className="header-right">
            <span className="live">
              <i /> {loading ? 'Syncing…' : 'Backend connected'}
            </span>
            <button className="mini" onClick={refreshAll}>
              ↻ Refresh
            </button>
            <span className="date">{new Date().toLocaleDateString()}</span>
          </div>
        </header>

        {notice && (
          <div className="toast">
            {notice}
            <button onClick={() => setNotice('')}>×</button>
          </div>
        )}
        {errorBanner && (
          <div className="toast toast-error">
            {errorBanner}
            <button onClick={() => setErrorBanner('')}>×</button>
          </div>
        )}

        {content}
      </main>
    </div>
  );
}

function Login({ onLogin }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    if (!email.trim() || !password) {
      setError('Enter your email and password to sign in.');
      return;
    }
    setSubmitting(true);
    try {
      const result = await api.login(email.trim(), password);
      if (!result?.access_token || !result?.user) {
        throw new Error('Authentication response missing access token.');
      }
      localStorage.setItem('zynovate_token', result.access_token);
      onLogin(result.user);
    } catch (err) {
      setError(err.message || 'Invalid credentials or backend unavailable.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login">
      <section className="login-copy">
        <div className="brand">
          <b>Z</b>
          <span>
            FreshPulse AI<small>ZYNOVATE SMART FOOD</small>
          </span>
        </div>
        <div>
          <p className="eyebrow">SMARTER FOOD. LESS WASTE.</p>
          <h1>
            Give every item
            <br />a better ending.
          </h1>
          <p>
            XGBoost demand forecasting, food-safety-enforced dynamic pricing, and verified
            surplus donation workflows in one platform.
          </p>
        </div>
        <div className="impact">
          <span>✦</span>
          <div>
            <strong>AI that acts before food expires</strong>
            <small>Live FastAPI + XGBoost + Dynamic Pricing + Surplus Clearance.</small>
          </div>
        </div>
      </section>
      <section className="login-card">
        <form onSubmit={submit}>
          <p className="eyebrow">WELCOME BACK</p>
          <h2>Sign in to FreshPulse AI</h2>
          <label>
            Email
            <input
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@store.com"
              type="email"
              required
            />
          </label>
          <label>
            Password
            <input
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              type="password"
              required
            />
          </label>
          {error && <p className="error">{error}</p>}
          <button className="primary" disabled={submitting}>
            {submitting ? 'Signing in…' : 'Sign in →'}
          </button>
          <p className="demo">Authenticates directly against the FastAPI backend (/api/v1/auth/login).</p>
        </form>
      </section>
    </div>
  );
}

function Metric({ label, value, detail, tone = 'green' }) {
  return (
    <div className={`metric ${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </div>
  );
}

function Overview({
  user,
  inventory,
  nearExpiry,
  predictions,
  analyticsOverview,
  setPage,
}) {
  const measured = analyticsOverview?.measured;
  const predicted = analyticsOverview?.predicted;
  const estimated = analyticsOverview?.estimated;

  return (
    <>
      <section className="hero">
        <div>
          <p className="eyebrow">WELCOME, {(user?.full_name || 'TEAM').toUpperCase()}</p>
          <h2>Make the most of today’s inventory.</h2>
          <p>
            There are <b>{nearExpiry.length} near-expiry batches</b> and{' '}
            <b>{inventory.length} tracked products</b> currently in the store database.
          </p>
          <button className="primary" onClick={() => setPage('prediction')}>
            Run AI Demand Forecast →
          </button>
        </div>
        <div className="hero-stat">
          <span>Measured Sales Revenue</span>
          <strong>{fmtMoney(measured?.total_sales_revenue)}</strong>
          <small>Markdown revenue: {fmtMoney(measured?.revenue_from_markdown_sales)}</small>
        </div>
      </section>

      <section className="metrics">
        <Metric
          label="Active Products (Measured)"
          value={measured?.active_products_count ?? inventory.length}
          detail={`Available qty: ${measured?.total_available_inventory ?? 0}`}
          tone="green"
        />
        <Metric
          label="Near-Expiry Batches (Measured)"
          value={nearExpiry.length}
          detail="Requires pricing or donation review"
          tone="orange"
        />
        <Metric
          label="Predicted Surplus (Predicted)"
          value={predicted?.total_predicted_surplus_units ?? 0}
          detail={`${predicted?.predictions_count ?? predictions.length} ML forecasts`}
          tone="blue"
        />
        <Metric
          label="Donated Units (Measured)"
          value={measured?.safely_donated_quantity ?? 0}
          detail={`Est. waste reduction: ${estimated?.estimated_waste_reduction_percent ?? 0}%`}
          tone="purple"
        />
      </section>

      <section className="grid-two">
        <div className="panel">
          <div className="panel-title">
            <div>
              <p className="eyebrow">PRIORITY QUEUE</p>
              <h3>Near-expiry batches</h3>
            </div>
            <button className="text-btn" onClick={() => setPage('inventory')}>
              View all inventory
            </button>
          </div>
          {nearExpiry.length === 0 ? (
            <p className="empty-state">No near-expiry batches right now.</p>
          ) : (
            nearExpiry.slice(0, 6).map((b) => (
              <div className="priority" key={b.id}>
                <span className="product-icon">◉</span>
                <div>
                  <b>
                    {b.product_name || `Product #${b.product_id}`} ({b.batch_code})
                  </b>
                  <small>
                    {b.remaining_quantity} left · Expires {fmtDate(b.expires_at)}
                  </small>
                </div>
                <span className={`badge ${statusBadgeClass(b.status)}`}>{b.status}</span>
                <button onClick={() => setPage('pricing')} className="mini">
                  Price
                </button>
              </div>
            ))
          )}
        </div>

        <div className="panel">
          <p className="eyebrow">MEASURED VS PREDICTED</p>
          <h3>Surplus & Recovery Snapshot</h3>
          <div className="snapshot-list">
            <div className="priority">
              <div>
                <b>Markdown Units Sold (Measured)</b>
                <small>Actual discounted sales recorded</small>
              </div>
              <b>{measured?.safely_sold_markdown_quantity ?? 0}</b>
            </div>
            <div className="priority">
              <div>
                <b>Donated Units Handed Over (Measured)</b>
                <small>Confirmed partner handovers</small>
              </div>
              <b>{measured?.safely_donated_quantity ?? 0}</b>
            </div>
            <div className="priority">
              <div>
                <b>Discarded Expired Units (Measured)</b>
                <small>Recorded waste</small>
              </div>
              <b>{measured?.discarded_expired_quantity ?? 0}</b>
            </div>
            <div className="priority">
              <div>
                <b>Est. Revenue Recovery (Estimated)</b>
                <small>Computed from markdown sales</small>
              </div>
              <b>{fmtMoney(estimated?.estimated_revenue_recovered)}</b>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}

function InventoryPage({
  categories,
  products,
  inventory,
  batches,
  refreshAll,
  notify,
  reportError,
}) {
  const [search, setSearch] = useState('');
  const [showProductModal, setShowProductModal] = useState(false);
  const [showBatchModal, setShowBatchModal] = useState(false);
  const [saleBatch, setSaleBatch] = useState(null);
  const [saleQty, setSaleQty] = useState('1');

  const [prodForm, setProdForm] = useState({
    name: '',
    sku: '',
    category_id: categories[0]?.id || '',
    unit: 'packs',
    original_price: '60',
    min_selling_price: '30',
    max_discount_percent: '50',
  });

  const [batchForm, setBatchForm] = useState({
    batch_code: '',
    product_id: products[0]?.id || '',
    initial_quantity: '50',
    unit_cost: '30',
    original_price: '60',
    expires_hours: '24',
    is_safety_verified: false,
  });

  useEffect(() => {
    if (categories.length && !prodForm.category_id) {
      setProdForm((f) => ({ ...f, category_id: categories[0].id }));
    }
  }, [categories, prodForm.category_id]);

  useEffect(() => {
    if (products.length && !batchForm.product_id) {
      setBatchForm((f) => ({ ...f, product_id: products[0].id }));
    }
  }, [products, batchForm.product_id]);

  const createProduct = async (e) => {
    e.preventDefault();
    try {
      await api.createProduct({
        name: prodForm.name.trim(),
        sku: prodForm.sku.trim(),
        category_id: Number(prodForm.category_id),
        unit: prodForm.unit.trim() || 'unit',
        original_price: Number(prodForm.original_price),
        min_selling_price: Number(prodForm.min_selling_price),
        max_discount_percent: Number(prodForm.max_discount_percent),
      });
      setShowProductModal(false);
      setProdForm({ ...prodForm, name: '', sku: '' });
      await refreshAll();
      notify('Product created successfully.');
    } catch (err) {
      reportError(err);
    }
  };

  const createBatch = async (e) => {
    e.preventDefault();
    try {
      const hours = Math.max(1, Number(batchForm.expires_hours) || 24);
      const now = Date.now();
      const expiresAt = new Date(now + hours * 3600 * 1000).toISOString();
      const cutoffAt = new Date(now + Math.max(0.5, hours - 2) * 3600 * 1000).toISOString();

      await api.createBatch({
        batch_code: batchForm.batch_code.trim(),
        product_id: Number(batchForm.product_id),
        initial_quantity: Number(batchForm.initial_quantity),
        unit_cost: Number(batchForm.unit_cost),
        original_price: Number(batchForm.original_price),
        expires_at: expiresAt,
        safe_selling_cutoff_at: cutoffAt,
        is_safety_verified: Boolean(batchForm.is_safety_verified),
      });
      setShowBatchModal(false);
      setBatchForm({ ...batchForm, batch_code: '' });
      await refreshAll();
      notify('Batch registered in inventory.');
    } catch (err) {
      reportError(err);
    }
  };

  const verifyBatch = async (batchId) => {
    try {
      await api.verifyBatch(batchId);
      await refreshAll();
      notify(`Batch #${batchId} safety verified.`);
    } catch (err) {
      reportError(err);
    }
  };

  const markUnsafe = async (batchId) => {
    try {
      await api.markBatchUnsafe(batchId);
      await refreshAll();
      notify(`Batch #${batchId} marked unsafe.`);
    } catch (err) {
      reportError(err);
    }
  };

  const submitSale = async (e) => {
    e.preventDefault();
    if (!saleBatch) return;
    try {
      await api.createSale({
        items: [{ batch_id: saleBatch.id, quantity: Number(saleQty) }],
        payment_method: 'CARD',
      });
      setSaleBatch(null);
      await refreshAll();
      notify(`Sale recorded for batch ${saleBatch.batch_code}.`);
    } catch (err) {
      reportError(err);
    }
  };

  const filteredBatches = batches.filter((b) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      String(b.batch_code).toLowerCase().includes(q) ||
      String(b.product_name || '').toLowerCase().includes(q) ||
      String(b.sku || '').toLowerCase().includes(q)
    );
  });

  return (
    <>
      <div className="page-actions">
        <div>
          <p>Create products, register batches, verify food safety, and record sales.</p>
        </div>
        <div className="action-group">
          <button className="outline" onClick={() => setShowProductModal(true)}>
            + Add Product
          </button>
          <button className="primary" onClick={() => setShowBatchModal(true)}>
            + Add Batch
          </button>
        </div>
      </div>

      {showProductModal && (
        <div className="modal-backdrop">
          <form className="modal" onSubmit={createProduct}>
            <button type="button" className="close" onClick={() => setShowProductModal(false)}>
              ×
            </button>
            <p className="eyebrow">CATALOG</p>
            <h2>Create Product</h2>
            <div className="form-grid">
              <label>
                Product Name
                <input
                  required
                  value={prodForm.name}
                  onChange={(e) => setProdForm({ ...prodForm, name: e.target.value })}
                  placeholder="Whole Wheat Bread"
                />
              </label>
              <label>
                SKU
                <input
                  required
                  value={prodForm.sku}
                  onChange={(e) => setProdForm({ ...prodForm, sku: e.target.value })}
                  placeholder="BAK-001"
                />
              </label>
              <label>
                Category
                <select
                  value={prodForm.category_id}
                  onChange={(e) => setProdForm({ ...prodForm, category_id: e.target.value })}
                >
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Unit
                <input
                  required
                  value={prodForm.unit}
                  onChange={(e) => setProdForm({ ...prodForm, unit: e.target.value })}
                />
              </label>
              <label>
                Original Price (₹)
                <input
                  type="number"
                  step="0.01"
                  required
                  value={prodForm.original_price}
                  onChange={(e) => setProdForm({ ...prodForm, original_price: e.target.value })}
                />
              </label>
              <label>
                Min Selling Price (₹)
                <input
                  type="number"
                  step="0.01"
                  required
                  value={prodForm.min_selling_price}
                  onChange={(e) => setProdForm({ ...prodForm, min_selling_price: e.target.value })}
                />
              </label>
            </div>
            <button className="primary">Save Product →</button>
          </form>
        </div>
      )}

      {showBatchModal && (
        <div className="modal-backdrop">
          <form className="modal" onSubmit={createBatch}>
            <button type="button" className="close" onClick={() => setShowBatchModal(false)}>
              ×
            </button>
            <p className="eyebrow">BATCH REGISTRATION</p>
            <h2>Add Inventory Batch</h2>
            <div className="form-grid">
              <label>
                Product
                <select
                  value={batchForm.product_id}
                  onChange={(e) => setBatchForm({ ...batchForm, product_id: e.target.value })}
                >
                  {products.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.sku})
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Batch Code
                <input
                  required
                  value={batchForm.batch_code}
                  onChange={(e) => setBatchForm({ ...batchForm, batch_code: e.target.value })}
                  placeholder="BATCH-101"
                />
              </label>
              <label>
                Initial Quantity
                <input
                  type="number"
                  step="0.01"
                  required
                  value={batchForm.initial_quantity}
                  onChange={(e) => setBatchForm({ ...batchForm, initial_quantity: e.target.value })}
                />
              </label>
              <label>
                Original Price (₹)
                <input
                  type="number"
                  step="0.01"
                  required
                  value={batchForm.original_price}
                  onChange={(e) => setBatchForm({ ...batchForm, original_price: e.target.value })}
                />
              </label>
              <label>
                Unit Cost (₹)
                <input
                  type="number"
                  step="0.01"
                  required
                  value={batchForm.unit_cost}
                  onChange={(e) => setBatchForm({ ...batchForm, unit_cost: e.target.value })}
                />
              </label>
              <label>
                Expires In (Hours)
                <input
                  type="number"
                  min="1"
                  required
                  value={batchForm.expires_hours}
                  onChange={(e) => setBatchForm({ ...batchForm, expires_hours: e.target.value })}
                />
              </label>
            </div>
            <button className="primary">Register Batch →</button>
          </form>
        </div>
      )}

      {saleBatch && (
        <div className="modal-backdrop">
          <form className="modal" onSubmit={submitSale}>
            <button type="button" className="close" onClick={() => setSaleBatch(null)}>
              ×
            </button>
            <p className="eyebrow">POINT OF SALE</p>
            <h2>Record Sale: {saleBatch.product_name}</h2>
            <p>
              Batch <b>{saleBatch.batch_code}</b> · Price: <b>{fmtMoney(saleBatch.current_price)}</b>{' '}
              · Available: <b>{saleBatch.remaining_quantity}</b>
            </p>
            <label>
              Quantity to Sell
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                value={saleQty}
                onChange={(e) => setSaleQty(e.target.value)}
              />
            </label>
            <button className="primary" style={{ marginTop: 14 }}>
              Confirm Sale →
            </button>
          </form>
        </div>
      )}

      <div className="panel table-panel">
        <div className="panel-title">
          <div>
            <p className="eyebrow">BATCHES & SAFETY</p>
            <h3>{filteredBatches.length} batches</h3>
          </div>
          <input
            className="search"
            placeholder="Search batch or product…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        {filteredBatches.length === 0 ? (
          <p className="empty-state">No batches found. Create a product and add a batch to begin.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Batch</th>
                  <th>Product</th>
                  <th>Remaining</th>
                  <th>Price</th>
                  <th>Expires</th>
                  <th>Safety</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredBatches.map((b) => (
                  <tr key={b.id}>
                    <td>
                      <b>{b.batch_code}</b>
                    </td>
                    <td>{b.product_name || `Product #${b.product_id}`}</td>
                    <td>
                      {b.remaining_quantity} / {b.initial_quantity}
                    </td>
                    <td>{fmtMoney(b.current_price)}</td>
                    <td>{fmtDate(b.expires_at)}</td>
                    <td>
                      <span className={`badge ${statusBadgeClass(b.status)}`}>{b.status}</span>{' '}
                      <small>{b.is_safety_verified ? 'Verified' : 'Unverified'}</small>
                    </td>
                    <td>
                      <div className="row-actions">
                        {!b.is_safety_verified && (
                          <button className="mini" onClick={() => verifyBatch(b.id)}>
                            Verify
                          </button>
                        )}
                        <button
                          className="mini"
                          onClick={() => {
                            setSaleBatch(b);
                            setSaleQty('1');
                          }}
                        >
                          Sell
                        </button>
                        {!b.is_unsafe && (
                          <button className="mini danger-btn" onClick={() => markUnsafe(b.id)}>
                            Unsafe
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="panel table-panel">
        <p className="eyebrow">PRODUCT INVENTORY SUMMARY</p>
        <h3>{inventory.length} products tracked</h3>
        {inventory.length === 0 ? (
          <p className="empty-state">No inventory summary records yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Product</th>
                  <th>SKU</th>
                  <th>Available</th>
                  <th>Reserved (Donation)</th>
                  <th>Low Stock Threshold</th>
                </tr>
              </thead>
              <tbody>
                {inventory.map((inv) => (
                  <tr key={inv.id}>
                    <td>
                      <b>{inv.product_name || `Product #${inv.product_id}`}</b>
                    </td>
                    <td>{inv.sku || '—'}</td>
                    <td>{inv.available_quantity}</td>
                    <td>{inv.reserved_for_donation_quantity}</td>
                    <td>{inv.low_stock_threshold}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

function PredictionPage({ batches, predictions, refreshAll, notify, reportError }) {
  const [selectedBatchId, setSelectedBatchId] = useState(batches[0]?.id || '');
  const [running, setRunning] = useState(false);

  useEffect(() => {
    if (batches.length && !selectedBatchId) setSelectedBatchId(batches[0].id);
  }, [batches, selectedBatchId]);

  const runForecast = async () => {
    if (!selectedBatchId) return;
    setRunning(true);
    try {
      await api.createPrediction(selectedBatchId, 6);
      await refreshAll();
      notify('XGBoost 6-hour demand forecast completed.');
    } catch (err) {
      reportError(err);
    } finally {
      setRunning(false);
    }
  };

  return (
    <>
      <section className="page-actions">
        <div>
          <p>
            Powered by the trained XGBoost Regressor (6-hour horizon). Note: model trained on
            synthetic retail dataset.
          </p>
        </div>
        <div className="action-group">
          <select
            value={selectedBatchId}
            onChange={(e) => setSelectedBatchId(e.target.value)}
            disabled={batches.length === 0}
          >
            {batches.length === 0 ? (
              <option value="">No batches available</option>
            ) : (
              batches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.product_name} ({b.batch_code}) — {b.remaining_quantity} left
                </option>
              ))
            )}
          </select>
          <button
            className="primary"
            onClick={runForecast}
            disabled={running || !selectedBatchId}
          >
            {running ? 'Running XGBoost…' : '✦ Run XGBoost Forecast'}
          </button>
        </div>
      </section>

      <div className="panel table-panel">
        <p className="eyebrow">PREDICTION LOG</p>
        <h3>{predictions.length} recorded forecasts</h3>
        {predictions.length === 0 ? (
          <p className="empty-state">
            No predictions yet. Select a batch above and click Run XGBoost Forecast.
          </p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Product / Batch</th>
                  <th>Predicted Demand (6h)</th>
                  <th>Expected Surplus</th>
                  <th>Model</th>
                  <th>Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {predictions.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <b>{p.product_name || `Product #${p.product_id}`}</b>{' '}
                      <small>({p.batch_code || `Batch #${p.batch_id}`})</small>
                    </td>
                    <td>{p.predicted_demand}</td>
                    <td>
                      <b>{p.expected_surplus_quantity}</b>
                    </td>
                    <td>{p.model_version}</td>
                    <td>{fmtDate(p.prediction_timestamp)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

function PricingPage({ batches, pricingHistory, refreshAll, notify, reportError }) {
  const [selectedBatchId, setSelectedBatchId] = useState(batches[0]?.id || '');
  const [running, setRunning] = useState(false);

  useEffect(() => {
    if (batches.length && !selectedBatchId) setSelectedBatchId(batches[0].id);
  }, [batches, selectedBatchId]);

  const requestRecommendation = async () => {
    if (!selectedBatchId) return;
    setRunning(true);
    try {
      await api.recommendPrice(selectedBatchId);
      await refreshAll();
      notify('Dynamic pricing recommendation generated.');
    } catch (err) {
      reportError(err);
    } finally {
      setRunning(false);
    }
  };

  const approve = async (id) => {
    try {
      await api.approvePrice(id);
      await refreshAll();
      notify(`Price recommendation #${id} approved and applied to batch.`);
    } catch (err) {
      reportError(err);
    }
  };

  const reject = async (id) => {
    try {
      await api.rejectPrice(id);
      await refreshAll();
      notify(`Price recommendation #${id} rejected.`);
    } catch (err) {
      reportError(err);
    }
  };

  return (
    <>
      <section className="hero pricing-hero">
        <div>
          <p className="eyebrow">DYNAMIC PRICING & FOOD SAFETY ENGINE</p>
          <h2>Safety-verified markdown optimization.</h2>
          <p>
            Evaluates candidate discounts using ML demand forecasts and transparent elasticity
            assumptions while enforcing cost floor, max discount, and expiry cutoffs.
          </p>
        </div>
        <div className="action-group">
          <select
            value={selectedBatchId}
            onChange={(e) => setSelectedBatchId(e.target.value)}
            disabled={batches.length === 0}
          >
            {batches.length === 0 ? (
              <option value="">No batches available</option>
            ) : (
              batches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.product_name} ({b.batch_code})
                </option>
              ))
            )}
          </select>
          <button
            className="primary"
            onClick={requestRecommendation}
            disabled={running || !selectedBatchId}
          >
            {running ? 'Optimizing…' : '◈ Recommend Price'}
          </button>
        </div>
      </section>

      <div className="panel table-panel">
        <div className="panel-title">
          <div>
            <p className="eyebrow">PRICING RECOMMENDATIONS & HISTORY</p>
            <h3>{pricingHistory.length} entries</h3>
          </div>
          <span className="safety">● Food safety guardrails active</span>
        </div>
        {pricingHistory.length === 0 ? (
          <p className="empty-state">
            No pricing recommendations yet. Run a demand forecast first, then click Recommend Price.
          </p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Product / Batch</th>
                  <th>Previous</th>
                  <th>Recommended</th>
                  <th>Discount</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {pricingHistory.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <b>{item.product_name || `Product #${item.product_id}`}</b>{' '}
                      <small>({item.batch_code || `Batch #${item.batch_id}`})</small>
                    </td>
                    <td>{fmtMoney(item.previous_price)}</td>
                    <td>
                      <b>{fmtMoney(item.recommended_price)}</b>
                    </td>
                    <td>{item.discount_percentage}%</td>
                    <td>
                      <span className={`badge ${statusBadgeClass(item.status)}`}>
                        {item.status}
                      </span>
                    </td>
                    <td>
                      {item.status === 'PENDING' ? (
                        <div className="row-actions">
                          <button className="mini" onClick={() => approve(item.id)}>
                            Approve
                          </button>
                          <button className="mini danger-btn" onClick={() => reject(item.id)}>
                            Reject
                          </button>
                        </div>
                      ) : (
                        <small>{item.approved_price ? fmtMoney(item.approved_price) : '—'}</small>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

function DonationsPage({
  batches,
  surplusList,
  partners,
  donations,
  refreshAll,
  notify,
  reportError,
}) {
  const [showPartnerModal, setShowPartnerModal] = useState(false);
  const [showDonationModal, setShowDonationModal] = useState(false);
  const [partnerForm, setPartnerForm] = useState({
    organization_name: '',
    registration_number: '',
    contact_person: '',
    email: '',
    phone: '',
    address: '',
  });
  const [donationForm, setDonationForm] = useState({
    batch_id: batches[0]?.id || '',
    partner_id: partners[0]?.id || '',
    quantity: '5',
  });

  useEffect(() => {
    if (batches.length && !donationForm.batch_id) {
      setDonationForm((f) => ({ ...f, batch_id: batches[0].id }));
    }
  }, [batches, donationForm.batch_id]);

  useEffect(() => {
    if (partners.length && !donationForm.partner_id) {
      setDonationForm((f) => ({ ...f, partner_id: partners[0].id }));
    }
  }, [partners, donationForm.partner_id]);

  const assessSurplus = async () => {
    try {
      await api.assessSurplus();
      await refreshAll();
      notify('Surplus assessment completed.');
    } catch (err) {
      reportError(err);
    }
  };

  const createPartner = async (e) => {
    e.preventDefault();
    try {
      await api.createPartner(partnerForm);
      setShowPartnerModal(false);
      setPartnerForm({
        organization_name: '',
        registration_number: '',
        contact_person: '',
        email: '',
        phone: '',
        address: '',
      });
      await refreshAll();
      notify('Donation partner registered.');
    } catch (err) {
      reportError(err);
    }
  };

  const verifyPartner = async (id) => {
    try {
      await api.verifyPartner(id);
      await refreshAll();
      notify(`Partner #${id} verified.`);
    } catch (err) {
      reportError(err);
    }
  };

  const createDonation = async (e) => {
    e.preventDefault();
    try {
      await api.createDonation({
        batch_id: Number(donationForm.batch_id),
        partner_id: donationForm.partner_id ? Number(donationForm.partner_id) : null,
        quantity: Number(donationForm.quantity),
      });
      setShowDonationModal(false);
      await refreshAll();
      notify('Donation request created.');
    } catch (err) {
      reportError(err);
    }
  };

  const transitionDonation = async (id, action) => {
    try {
      if (action === 'accept') await api.acceptDonation(id);
      if (action === 'collect') await api.collectDonation(id);
      if (action === 'handover') await api.handoverDonation(id);
      if (action === 'cancel') await api.cancelDonation(id);
      await refreshAll();
      notify(`Donation #${id} updated (${action}).`);
    } catch (err) {
      reportError(err);
    }
  };

  return (
    <>
      <section className="page-actions">
        <div>
          <p>Assess surplus, verify NGO partners, and manage safe donation handovers.</p>
        </div>
        <div className="action-group">
          <button className="outline" onClick={assessSurplus}>
            Assess Surplus
          </button>
          <button className="outline" onClick={() => setShowPartnerModal(true)}>
            + Register Partner
          </button>
          <button className="primary" onClick={() => setShowDonationModal(true)}>
            + Create Donation
          </button>
        </div>
      </section>

      {showPartnerModal && (
        <div className="modal-backdrop">
          <form className="modal" onSubmit={createPartner}>
            <button type="button" className="close" onClick={() => setShowPartnerModal(false)}>
              ×
            </button>
            <p className="eyebrow">PARTNER ONBOARDING</p>
            <h2>Register Donation Partner</h2>
            <div className="form-grid">
              <label>
                Organization Name
                <input
                  required
                  value={partnerForm.organization_name}
                  onChange={(e) =>
                    setPartnerForm({ ...partnerForm, organization_name: e.target.value })
                  }
                />
              </label>
              <label>
                Registration No.
                <input
                  required
                  value={partnerForm.registration_number}
                  onChange={(e) =>
                    setPartnerForm({ ...partnerForm, registration_number: e.target.value })
                  }
                />
              </label>
              <label>
                Contact Person
                <input
                  required
                  value={partnerForm.contact_person}
                  onChange={(e) =>
                    setPartnerForm({ ...partnerForm, contact_person: e.target.value })
                  }
                />
              </label>
              <label>
                Email
                <input
                  type="email"
                  required
                  value={partnerForm.email}
                  onChange={(e) => setPartnerForm({ ...partnerForm, email: e.target.value })}
                />
              </label>
              <label>
                Phone
                <input
                  required
                  value={partnerForm.phone}
                  onChange={(e) => setPartnerForm({ ...partnerForm, phone: e.target.value })}
                />
              </label>
              <label>
                Address
                <input
                  required
                  value={partnerForm.address}
                  onChange={(e) => setPartnerForm({ ...partnerForm, address: e.target.value })}
                />
              </label>
            </div>
            <button className="primary">Save Partner →</button>
          </form>
        </div>
      )}

      {showDonationModal && (
        <div className="modal-backdrop">
          <form className="modal" onSubmit={createDonation}>
            <button type="button" className="close" onClick={() => setShowDonationModal(false)}>
              ×
            </button>
            <p className="eyebrow">DONATION REQUEST</p>
            <h2>Create Donation Request</h2>
            <div className="form-grid">
              <label>
                Verified Batch
                <select
                  value={donationForm.batch_id}
                  onChange={(e) => setDonationForm({ ...donationForm, batch_id: e.target.value })}
                >
                  {batches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.product_name} ({b.batch_code}) — {b.remaining_quantity} left
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Verified Partner
                <select
                  value={donationForm.partner_id}
                  onChange={(e) => setDonationForm({ ...donationForm, partner_id: e.target.value })}
                >
                  <option value="">Unassigned (Available)</option>
                  {partners.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.organization_name} {p.is_verified ? '(Verified)' : '(Unverified)'}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Quantity
                <input
                  type="number"
                  step="0.01"
                  min="0.01"
                  required
                  value={donationForm.quantity}
                  onChange={(e) => setDonationForm({ ...donationForm, quantity: e.target.value })}
                />
              </label>
            </div>
            <button className="primary">Create Donation →</button>
          </form>
        </div>
      )}

      <div className="grid-two">
        <div className="panel">
          <p className="eyebrow">SURPLUS RECORDS ({surplusList.length})</p>
          <h3>Eligible Surplus</h3>
          {surplusList.length === 0 ? (
            <p className="empty-state">No surplus records assessed yet.</p>
          ) : (
            surplusList.slice(0, 6).map((s) => (
              <div className="priority" key={s.id}>
                <div>
                  <b>
                    {s.product_name || `Product #${s.product_id}`} ({s.batch_code})
                  </b>
                  <small>
                    Surplus: {s.estimated_surplus_quantity} · Urgency: {s.urgency_level}
                  </small>
                </div>
                <span className={`badge ${statusBadgeClass(s.urgency_level)}`}>
                  {s.is_eligible_for_donation ? 'Eligible' : 'Hold'}
                </span>
              </div>
            ))
          )}
        </div>

        <div className="panel">
          <p className="eyebrow">DONATION PARTNERS ({partners.length})</p>
          <h3>Partner Verification</h3>
          {partners.length === 0 ? (
            <p className="empty-state">No donation partners registered yet.</p>
          ) : (
            partners.map((p) => (
              <div className="priority" key={p.id}>
                <div>
                  <b>{p.organization_name}</b>
                  <small>
                    {p.contact_person} · {p.address}
                  </small>
                </div>
                <span className={`badge ${p.is_verified ? 'healthy' : 'watch'}`}>
                  {p.is_verified ? 'Verified' : 'Pending'}
                </span>
                {!p.is_verified && (
                  <button className="mini" onClick={() => verifyPartner(p.id)}>
                    Verify
                  </button>
                )}
              </div>
            ))
          )}
        </div>
      </div>

      <div className="panel table-panel">
        <p className="eyebrow">DONATION WORKFLOW</p>
        <h3>{donations.length} donation requests</h3>
        {donations.length === 0 ? (
          <p className="empty-state">No donation requests created yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Product / Batch</th>
                  <th>Partner</th>
                  <th>Quantity</th>
                  <th>Status</th>
                  <th>Workflow Actions</th>
                </tr>
              </thead>
              <tbody>
                {donations.map((d) => (
                  <tr key={d.id}>
                    <td>
                      <b>{d.donation_code}</b>
                    </td>
                    <td>
                      {d.product_name} ({d.batch_code})
                    </td>
                    <td>{d.partner_name || 'Unassigned'}</td>
                    <td>{d.quantity}</td>
                    <td>
                      <span className={`badge ${statusBadgeClass(d.status)}`}>{d.status}</span>
                    </td>
                    <td>
                      <div className="row-actions">
                        {(d.status === 'REQUESTED' || d.status === 'AVAILABLE') && (
                          <button
                            className="mini"
                            onClick={() => transitionDonation(d.id, 'accept')}
                          >
                            Accept
                          </button>
                        )}
                        {(d.status === 'ACCEPTED' || d.status === 'SCHEDULED') && (
                          <button
                            className="mini"
                            onClick={() => transitionDonation(d.id, 'collect')}
                          >
                            Collect
                          </button>
                        )}
                        {d.status === 'COLLECTED' && (
                          <button
                            className="mini"
                            onClick={() => transitionDonation(d.id, 'handover')}
                          >
                            Handover
                          </button>
                        )}
                        {!['HANDED_OVER', 'CANCELLED', 'REJECTED'].includes(d.status) && (
                          <button
                            className="mini danger-btn"
                            onClick={() => transitionDonation(d.id, 'cancel')}
                          >
                            Cancel
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

function NotificationsPage({ notifications, refreshAll, notify, reportError }) {
  const markRead = async (id) => {
    try {
      await api.markNotificationRead(id);
      await refreshAll();
      notify('Notification marked as read.');
    } catch (err) {
      reportError(err);
    }
  };

  return (
    <div className="panel table-panel">
      <div className="panel-title">
        <div>
          <p className="eyebrow">SYSTEM ALERTS & NOTIFICATIONS</p>
          <h3>{notifications.length} notifications</h3>
        </div>
      </div>
      {notifications.length === 0 ? (
        <p className="empty-state">No notifications recorded yet.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Title</th>
                <th>Message</th>
                <th>Channel</th>
                <th>Status</th>
                <th>Created</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {notifications.map((n) => (
                <tr key={n.id}>
                  <td>
                    <b>{n.title}</b>
                  </td>
                  <td>{n.message}</td>
                  <td>{n.channel}</td>
                  <td>
                    <span className={`badge ${n.is_read ? 'healthy' : 'watch'}`}>
                      {n.is_read ? 'Read' : 'Unread'}
                    </span>
                  </td>
                  <td>{fmtDate(n.created_at)}</td>
                  <td>
                    {!n.is_read && (
                      <button className="mini" onClick={() => markRead(n.id)}>
                        Mark read
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function AnalyticsPage({ analyticsOverview, analyticsSummary }) {
  const measured = analyticsOverview?.measured;
  const predicted = analyticsOverview?.predicted;
  const estimated = analyticsOverview?.estimated;
  const buckets = analyticsSummary?.buckets || [];

  return (
    <>
      <section className="metrics">
        <Metric
          label="Measured Sales Revenue"
          value={fmtMoney(measured?.total_sales_revenue)}
          detail={`${measured?.total_units_sold ?? 0} total units sold`}
          tone="green"
        />
        <Metric
          label="Measured Markdown Revenue"
          value={fmtMoney(measured?.revenue_from_markdown_sales)}
          detail={`${measured?.safely_sold_markdown_quantity ?? 0} markdown units`}
          tone="blue"
        />
        <Metric
          label="Measured Donated Units"
          value={measured?.safely_donated_quantity ?? 0}
          detail={`Discarded: ${measured?.discarded_expired_quantity ?? 0} units`}
          tone="purple"
        />
        <Metric
          label="Estimated Waste Reduction"
          value={`${estimated?.estimated_waste_reduction_percent ?? 0}%`}
          detail={`Predicted surplus: ${predicted?.total_predicted_surplus_units ?? 0} units`}
          tone="orange"
        />
      </section>

      <div className="grid-two">
        <div className="panel">
          <p className="eyebrow">TRANSPARENCY & DISCLOSURE</p>
          <h3>Measured vs. Predicted vs. Estimated</h3>
          <p>
            <b>Measured:</b> Actual recorded sales ({fmtMoney(measured?.total_sales_revenue)}),
            markdown sales ({fmtMoney(measured?.revenue_from_markdown_sales)}), donated units (
            {measured?.safely_donated_quantity ?? 0}), and discarded units (
            {measured?.discarded_expired_quantity ?? 0}).
          </p>
          <p>
            <b>Predicted:</b> XGBoost 6-hour surplus forecasts (
            {predicted?.total_predicted_surplus_units ?? 0} units across{' '}
            {predicted?.predictions_count ?? 0} runs).
          </p>
          <p>
            <b>Estimated:</b> Potential revenue recovered (
            {fmtMoney(estimated?.estimated_revenue_recovered)}) and waste reduction percentage (
            {estimated?.estimated_waste_reduction_percent ?? 0}%) computed from measured outcomes.
          </p>
        </div>

        <div className="panel">
          <p className="eyebrow">DAILY SUMMARY BUCKETS</p>
          <h3>Recent Activity ({buckets.length} days)</h3>
          {buckets.length === 0 ? (
            <p className="empty-state">No time-series transactions recorded yet.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Period</th>
                    <th>Sales</th>
                    <th>Markdowns</th>
                    <th>Donated</th>
                  </tr>
                </thead>
                <tbody>
                  {buckets.slice(-7).map((b, idx) => (
                    <tr key={b.bucket || b.period || idx}>
                      <td>{b.bucket || b.period || '—'}</td>
                      <td>{fmtMoney(b.sales_revenue)}</td>
                      <td>{b.markdown_units_sold}</td>
                      <td>{b.donated_quantity}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
