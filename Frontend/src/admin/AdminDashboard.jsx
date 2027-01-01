import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { apiRequest } from '../services/api';
import { useAdminSession } from './AdminSessionContext';
import { ORDER_STATUS_LABELS, formatOrderStatusLabel } from './AdminOrderStatusSelect';

function parseMoney(value) {
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value : 0;
  }
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : 0;
  }
  return 0;
}

function formatCurrency(amount) {
  return `₹${parseMoney(amount).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`;
}

function formatDate(dateString) {
  if (!dateString) return '';
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

const ADMIN_SECTIONS = [
  {
    title: 'Orders',
    description: 'Manage customer orders and forward status transitions.',
    to: '/admin/orders',
  },
  {
    title: 'Products',
    description: 'Manage catalogue products and warehouse inventory.',
    to: '/admin/products',
  },
  {
    title: 'Customers',
    description: 'Browse registered customer accounts and order history.',
    to: '/admin/customers',
  },
  {
    title: 'Analytics',
    description: 'Inspect date-range order, revenue, and inventory analytics.',
    to: '/admin/analytics',
    superAdminOnly: true,
  },
  {
    title: 'Settings',
    description: 'Configure store, delivery, rental, deposit, and alert settings.',
    to: '/admin/settings',
    superAdminOnly: true,
  },
];

function AdminDashboard() {
  const { admin, token, logout } = useAdminSession();
  const navigate = useNavigate();
  const location = useLocation();

  const isSuperAdmin = Boolean(admin?.roles?.includes('super_admin'));

  const [dashboard, setDashboard] = useState(null);
  const [recentOrders, setRecentOrders] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [dashboardError, setDashboardError] = useState('');
  const [dashboardRestricted, setDashboardRestricted] = useState(false);
  const [ordersError, setOrdersError] = useState('');
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    if (!token) {
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function loadDashboardData() {
      setIsLoading(true);
      setDashboardError('');
      setDashboardRestricted(false);
      setOrdersError('');

      const ordersPromise = apiRequest('/admin/orders?offset=0&limit=5', {
        token,
        signal: controller.signal,
      });

      const dashboardPromise = isSuperAdmin
        ? apiRequest('/admin/dashboard', {
            token,
            signal: controller.signal,
          })
        : Promise.resolve(null);

      const [dashboardResult, ordersResult] = await Promise.allSettled([
        dashboardPromise,
        ordersPromise,
      ]);

      if (!isActive || controller.signal.aborted) {
        return;
      }

      const rejectedResults = [dashboardResult, ordersResult].filter(
        (result) => result.status === 'rejected'
      );

      const authExpired = rejectedResults.find(
        (result) =>
          result.reason?.status === 401 ||
          (result.reason?.status === 403 &&
            /inactive/i.test(result.reason?.message || ''))
      );
      if (authExpired) {
        logout();
        navigate('/admin/login', {
          replace: true,
          state: { from: location, sessionExpired: true },
        });
        return;
      }

      if (!isSuperAdmin) {
        setDashboard(null);
        setDashboardRestricted(true);
      } else if (dashboardResult.status === 'fulfilled') {
        setDashboard(dashboardResult.value);
      } else if (dashboardResult.reason?.name !== 'AbortError') {
        if (dashboardResult.reason?.status === 403) {
          setDashboardRestricted(true);
        } else {
          setDashboardError(
            dashboardResult.reason?.message ||
              'Unable to load dashboard analytics right now.'
          );
        }
        setDashboard(null);
      }

      if (ordersResult.status === 'fulfilled') {
        setRecentOrders(
          Array.isArray(ordersResult.value?.items) ? ordersResult.value.items : []
        );
      } else if (ordersResult.reason?.name !== 'AbortError') {
        setOrdersError(
          ordersResult.reason?.message ||
            'Unable to load recent orders right now.'
        );
        setRecentOrders([]);
      }

      setIsLoading(false);
    }

    loadDashboardData();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [token, isSuperAdmin, retryCount, logout, navigate, location]);

  const handleRetry = () => {
    setRetryCount((count) => count + 1);
  };

  const overview = dashboard?.overview;
  const revenue = dashboard?.revenue_analytics;
  const inventory = dashboard?.inventory_analytics;
  const countsByStatus = dashboard?.order_analytics?.counts_by_status || {};

  const statusEntries = Object.entries(ORDER_STATUS_LABELS).map(
    ([status, label]) => ({
      status,
      label,
      count: Number(countsByStatus[status] || 0),
    })
  );

  const stats = dashboard
    ? [
        {
          label: 'Orders in period',
          value: Number(overview?.total_orders || 0).toLocaleString('en-IN'),
          note: `${dashboard.start_date} to ${dashboard.end_date} (UTC)`,
        },
        {
          label: 'Net revenue',
          value: formatCurrency(revenue?.net_revenue),
          note: `${formatCurrency(revenue?.gross_successful_payments)} paid · ${formatCurrency(revenue?.completed_refunds)} refunded`,
        },
        {
          label: 'Available inventory',
          value: Number(inventory?.available_quantity || 0).toLocaleString('en-IN'),
          note: `${Number(inventory?.reserved_quantity || 0).toLocaleString('en-IN')} reserved of ${Number(inventory?.total_quantity || 0).toLocaleString('en-IN')} units`,
        },
        {
          label: 'Customers',
          value: Number(overview?.total_customers || 0).toLocaleString('en-IN'),
          note: `${Number(overview?.active_products || 0)} active of ${Number(overview?.total_products || 0)} products`,
        },
      ]
    : [];

  return (
    <div className="admin-page">
      <section className="admin-welcome">
        <p className="admin-eyebrow">OVERVIEW · LIVE BACKEND</p>
        <h1>Welcome to LEASYT Admin</h1>
        <p>
          Monitor platform orders, inventory, revenue, and customer activity
          directly from the LEASYT backend.
        </p>
      </section>

      {isLoading ? (
        <section className="admin-section" role="status" aria-live="polite">
          <div className="admin-empty-state admin-empty-state--compact">
            <h2>Loading dashboard...</h2>
            <p>Fetching platform summary and recent orders.</p>
          </div>
        </section>
      ) : (
        <>
          {dashboardRestricted ? (
            <p className="admin-data-disclosure" role="note">
              Signed in without <code>super_admin</code> permissions. Dashboard
              analytics and settings are restricted to super administrators;
              orders, products, and customer views remain available below.
            </p>
          ) : dashboardError ? (
            <section className="admin-section" role="alert">
              <div className="admin-empty-state admin-empty-state--compact">
                <h2>Unable to load dashboard analytics</h2>
                <p>{dashboardError}</p>
                <button
                  type="button"
                  className="admin-button admin-button--secondary"
                  onClick={handleRetry}
                >
                  Retry
                </button>
              </div>
            </section>
          ) : (
            <section className="admin-stats" aria-label="Platform statistics">
              {stats.map((stat) => (
                <article className="admin-stat-card" key={stat.label}>
                  <span>{stat.label}</span>
                  <strong>{stat.value}</strong>
                  <small>{stat.note}</small>
                </article>
              ))}
            </section>
          )}

          <div className="admin-dashboard-grid">
            <section
              className="admin-section admin-recent-orders"
              aria-labelledby="admin-recent-orders-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-recent-orders-title">Recent orders</h2>
                  <p>Latest customer orders recorded on the server.</p>
                </div>
                <Link className="admin-inline-link" to="/admin/orders">
                  All orders <ArrowRight size={16} aria-hidden="true" />
                </Link>
              </div>

              {ordersError ? (
                <div className="admin-empty-state admin-empty-state--compact" role="alert">
                  <h3>Unable to load recent orders</h3>
                  <p>{ordersError}</p>
                  <button
                    type="button"
                    className="admin-button admin-button--secondary"
                    onClick={handleRetry}
                  >
                    Retry
                  </button>
                </div>
              ) : recentOrders.length ? (
                <div className="admin-recent-list">
                  {recentOrders.map((order) => (
                    <Link
                      className="admin-recent-order"
                      to={`/admin/orders/${encodeURIComponent(order.id)}`}
                      key={order.id}
                    >
                      <span className="admin-recent-order__identity">
                        <strong>{order.order_reference}</strong>
                        <small>
                          {order.customer?.full_name ||
                            order.customer?.email ||
                            'Customer'}
                        </small>
                      </span>
                      <span className="admin-recent-order__meta">
                        <span className="admin-status-pill">
                          {formatOrderStatusLabel(order.status)}
                        </span>
                        <small>
                          {formatCurrency(order.estimated_total)} total
                        </small>
                        <small>{formatDate(order.created_at)}</small>
                      </span>
                    </Link>
                  ))}
                </div>
              ) : (
                <div className="admin-empty-state admin-empty-state--compact">
                  <h3>No orders yet</h3>
                  <p>Customer rental orders will appear here once placed.</p>
                  <Link className="admin-inline-link" to="/">
                    View customer website{' '}
                    <ArrowRight size={16} aria-hidden="true" />
                  </Link>
                </div>
              )}
            </section>

            <section
              className="admin-section admin-status-summary"
              aria-labelledby="admin-status-summary-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-status-summary-title">Order status summary</h2>
                  <p>
                    {dashboard
                      ? `Counts from ${dashboard.start_date} to ${dashboard.end_date} (UTC).`
                      : 'Requires super_admin dashboard access.'}
                  </p>
                </div>
              </div>
              {dashboard ? (
                <ul>
                  {statusEntries.map(({ status, label, count }) => (
                    <li key={status}>
                      <span className="admin-status-pill">{label}</span>
                      <strong>{count}</strong>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="admin-empty-state admin-empty-state--compact">
                  <p>
                    {dashboardRestricted
                      ? 'Status breakdown is available to super_admin accounts.'
                      : 'Status breakdown unavailable.'}
                  </p>
                </div>
              )}
            </section>
          </div>
        </>
      )}

      <section className="admin-section" aria-labelledby="admin-sections-title">
        <div className="admin-section__heading">
          <div>
            <h2 id="admin-sections-title">Admin sections</h2>
            <p>Navigate to each operational area of the admin portal.</p>
          </div>
        </div>
        <div className="admin-section-links">
          {ADMIN_SECTIONS.filter(
            (section) => !section.superAdminOnly || isSuperAdmin
          ).map((section) => (
            <Link
              className="admin-section-link"
              to={section.to}
              key={section.to}
            >
              <span>
                <strong>{section.title}</strong>
                <small>{section.description}</small>
              </span>
              <ArrowRight size={18} aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}

export default AdminDashboard;