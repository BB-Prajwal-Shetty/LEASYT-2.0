import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Search } from 'lucide-react';
import AdminOrderStatusSelect from './AdminOrderStatusSelect';
import { getAllDemoOrders, updateDemoOrderStatus } from '../utils/orders';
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

function AdminOrders() {
  const [orders, setOrders] = useState(() =>
    getAllDemoOrders().sort(
      (first, second) => Date.parse(second.createdAt) - Date.parse(first.createdAt)
    )
  );
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [updatingId, setUpdatingId] = useState('');
  const [feedback, setFeedback] = useState(null);

  const filteredOrders = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return orders.filter((order) => {
      const matchesStatus =
        statusFilter === 'all' || getOrderStatus(order) === statusFilter;
      const searchableText = [
        order.id,
        order.userEmail,
        order.address.fullName,
        order.address.name,
        order.address.phone,
        ...order.items.map((item) => item.name),
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return (
        matchesStatus &&
        (!normalizedQuery || searchableText.includes(normalizedQuery))
      );
    });
  }, [orders, query, statusFilter]);

  const handleStatusChange = (orderId, status) => {
    setUpdatingId(orderId);
    setFeedback(null);
    try {
      const updatedOrder = updateDemoOrderStatus(orderId, status);
      setOrders((currentOrders) =>
        currentOrders.map((order) =>
          order.id === updatedOrder.id ? updatedOrder : order
        )
      );
      setFeedback({
        type: 'success',
        message: `Demo status for ${orderId} saved in this browser.`,
      });
    } catch (error) {
      setFeedback({
        type: 'error',
        message: error.message || 'The demo order status could not be saved.',
      });
    } finally {
      setUpdatingId('');
    }
  };

  return (
    <section className="admin-page">
      <header className="admin-page-heading">
        <div>
          <p className="admin-eyebrow">ORDER MANAGEMENT · BROWSER DEMO</p>
          <h1>Orders</h1>
          <p>Review and update orders saved in this browser only.</p>
        </div>
        <span className="admin-result-count">
          {filteredOrders.length} of {orders.length} orders
        </span>
      </header>

      <section className="admin-section admin-orders-panel" aria-label="Order filters and results">
        <div className="admin-order-filters">
          <label className="admin-search-field">
            <Search size={18} aria-hidden="true" />
            <span className="admin-sr-only">Search orders</span>
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search reference, customer or product"
            />
          </label>
          <label className="admin-filter-field">
            <span>Status</span>
            <select
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
            >
              <option value="all">All statuses</option>
              {Object.entries(STATUS_LABELS).map(([value, label]) => (
                <option value={value} key={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>

        {feedback && (
          <p
            className={`admin-feedback admin-feedback--${feedback.type}`}
            role={feedback.type === 'error' ? 'alert' : 'status'}
          >
            {feedback.message}
          </p>
        )}

        {filteredOrders.length > 0 ? (
          <div className="admin-table-scroll">
            <table className="admin-orders-table">
              <thead>
                <tr>
                  <th scope="col">Order</th>
                  <th scope="col">Customer</th>
                  <th scope="col">Placed</th>
                  <th scope="col">Items</th>
                  <th scope="col">Estimate</th>
                  <th scope="col">Status</th>
                  <th scope="col"><span className="admin-sr-only">Details</span></th>
                </tr>
              </thead>
              <tbody>
                {filteredOrders.map((order) => (
                  <tr key={`${order.id}-${order.userEmail}`}>
                    <td>
                      <Link
                        className="admin-order-reference"
                        to={`/admin/orders/${encodeURIComponent(order.id)}`}
                      >
                        {order.id}
                      </Link>
                    </td>
                    <td>
                      <span className="admin-table-primary">
                        {order.address.fullName ||
                          order.address.name ||
                          'Customer details unavailable'}
                      </span>
                      <small className="admin-table-secondary">
                        {order.userEmail}
                      </small>
                    </td>
                    <td>{formatDate(order.createdAt)}</td>
                    <td>
                      {order.items.length}{' '}
                      {order.items.length === 1 ? 'line' : 'lines'}
                    </td>
                    <td>{formatCurrency(order.totals.estimatedTotalPayable)}</td>
                    <td>
                      <AdminOrderStatusSelect
                        orderId={order.id}
                        status={getOrderStatus(order)}
                        onChange={(status) =>
                          handleStatusChange(order.id, status)
                        }
                        disabled={updatingId === order.id}
                      />
                    </td>
                    <td>
                      <Link
                        className="admin-table-action"
                        to={`/admin/orders/${encodeURIComponent(order.id)}`}
                        aria-label={`View details for order ${order.id}`}
                      >
                        <ArrowRight size={17} aria-hidden="true" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="admin-empty-state">
            <h2>{orders.length === 0 ? 'No demo orders yet' : 'No matching orders'}</h2>
            <p>
              {orders.length === 0
                ? 'Orders appear here after a customer demo checkout is saved in this same browser.'
                : 'Try a different search or status filter.'}
            </p>
            {(query || statusFilter !== 'all') && orders.length > 0 && (
              <button
                type="button"
                className="admin-button admin-button--secondary"
                onClick={() => {
                  setQuery('');
                  setStatusFilter('all');
                }}
              >
                Clear filters
              </button>
            )}
          </div>
        )}
      </section>

      <p className="admin-data-disclosure" role="note">
        Browser-local demo data only. Status changes are not sent to LEASYT,
        customers, delivery partners, or payment services.
      </p>
    </section>
  );
}

export default AdminOrders;
