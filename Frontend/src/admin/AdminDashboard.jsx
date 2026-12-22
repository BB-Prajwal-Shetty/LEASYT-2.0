import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { getAllDemoOrders, normalizeOrderEmail } from '../utils/orders';
import { STATUS_LABELS } from '../utils/orderLabels';

function formatCurrency(amount) {
  return `₹${Number(amount || 0).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`;
}

function formatDate(dateString) {
  return new Date(dateString).toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

function getOrderStatus(order) {
  return Object.hasOwn(STATUS_LABELS, order.status)
    ? order.status
    : 'demo-confirmed';
}

const ADMIN_SECTIONS = [
  { title: 'Orders', description: 'Review demo order flows and statuses.', to: '/admin/orders' },
  { title: 'Products', description: 'Explore the sample catalogue and demo inventory.', to: '/admin/products' },
  { title: 'Customers', description: 'Browse customers from local demo orders.', to: '/admin/customers' },
  { title: 'Analytics', description: 'Explore local demo order and rental trends.', to: '/admin/analytics' },
  { title: 'Settings', description: 'Edit prototype settings stored in this browser.', to: '/admin/settings' },
];

function AdminDashboard() {
  const orders = useMemo(
    () =>
      getAllDemoOrders().sort(
        (first, second) =>
          Date.parse(second.createdAt) - Date.parse(first.createdAt)
      ),
    []
  );
  const statusCounts = Object.entries(STATUS_LABELS).map(([status, label]) => ({
    status,
    label,
    count: orders.filter((order) => getOrderStatus(order) === status).length,
  }));
  const rentalDays = orders.reduce(
    (total, order) =>
      total +
      order.items.reduce(
        (orderDays, item) =>
          orderDays + (item.rentalDurationDays || item.days) * item.quantity,
        0
      ),
    0
  );
  const customerCount = new Set(
    orders.map((order) => normalizeOrderEmail(order.userEmail)).filter(Boolean)
  ).size;
  const stats = [
    {
      label: 'Demo orders',
      value: orders.length.toLocaleString('en-IN'),
      note: 'Saved in this browser only',
    },
    {
      label: 'Estimated rental charges',
      value: formatCurrency(
        orders.reduce(
          (total, order) => total + order.totals.rentalSubtotal,
          0
        )
      ),
      note: 'Demo subtotal, not revenue',
    },
    {
      label: 'Rental days',
      value: rentalDays.toLocaleString('en-IN'),
      note: 'Units × rental duration from local orders',
    },
    {
      label: 'Demo customers',
      value: customerCount.toLocaleString('en-IN'),
      note: 'Unique emails in local orders',
    },
  ];

  return (
    <div className="admin-page">
      <section className="admin-welcome">
        <p className="admin-eyebrow">OVERVIEW · BROWSER-LOCAL DEMO</p>
        <h1>Welcome to LEASYT Admin</h1>
        <p>
          Review demo orders stored in this browser. These estimates are not
          live business, payment, inventory, or customer data.
        </p>
      </section>

      <section className="admin-stats" aria-label="Browser-local demo statistics">
        {stats.map((stat) => (
          <article className="admin-stat-card" key={stat.label}>
            <span>{stat.label}</span>
            <strong>{stat.value}</strong>
            <small>{stat.note}</small>
          </article>
        ))}
      </section>

      <div className="admin-dashboard-grid">
        <section className="admin-section admin-recent-orders" aria-labelledby="admin-recent-orders-title">
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-recent-orders-title">Recent orders</h2>
              <p>Latest orders saved in this browser’s demo storage.</p>
            </div>
            <Link className="admin-inline-link" to="/admin/orders">
              All orders <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>

          {orders.length ? (
            <div className="admin-recent-list">
              {orders.slice(0, 5).map((order) => (
                <Link
                  className="admin-recent-order"
                  to={`/admin/orders/${encodeURIComponent(order.id)}`}
                  key={`${order.id}-${order.userEmail}`}
                >
                  <span className="admin-recent-order__identity">
                    <strong>{order.id}</strong>
                    <small>
                      {order.address.fullName ||
                        order.address.name ||
                        order.userEmail}
                    </small>
                  </span>
                  <span className="admin-recent-order__meta">
                    <span
                      className={`admin-status-pill admin-status-pill--${getOrderStatus(order)}`}
                    >
                      {STATUS_LABELS[getOrderStatus(order)]}
                    </span>
                    <small>
                      {formatCurrency(order.totals.rentalSubtotal)} rental estimate
                    </small>
                    <small>{formatDate(order.createdAt)}</small>
                  </span>
                </Link>
              ))}
            </div>
          ) : (
            <div className="admin-empty-state admin-empty-state--compact">
              <h3>No demo orders saved</h3>
              <p>
                Complete a customer demo checkout in this browser to see order
                summaries here.
              </p>
              <Link className="admin-inline-link" to="/">
                View customer website <ArrowRight size={16} aria-hidden="true" />
              </Link>
            </div>
          )}
        </section>

        <section className="admin-section admin-status-summary" aria-labelledby="admin-status-summary-title">
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-status-summary-title">Order status summary</h2>
              <p>Counts reflect local demo statuses only.</p>
            </div>
          </div>
          <ul>
            {statusCounts.map(({ status, label, count }) => (
              <li key={status}>
                <span
                  className={`admin-status-pill admin-status-pill--${status}`}
                >
                  {label}
                </span>
                <strong>{count}</strong>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="admin-section" aria-labelledby="admin-sections-title">
        <div className="admin-section__heading">
          <div>
            <h2 id="admin-sections-title">Admin sections</h2>
            <p>Browse each area of this browser-local admin demo.</p>
          </div>
        </div>
        <div className="admin-section-links">
          {ADMIN_SECTIONS.map((section) => (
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

      <p className="admin-data-disclosure" role="note">
        Demo authentication is browser-local and does not protect data. Order
        updates are not centralized and do not trigger customer or service
        actions.
      </p>
    </div>
  );
}

export default AdminDashboard;
