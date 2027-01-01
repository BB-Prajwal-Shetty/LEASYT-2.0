import { useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  PackageOpen,
  ShieldCheck,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import './MyOrders.css';

const AUTH_TOKEN_KEY = 'leasyt_access_token';
const PAGE_SIZE = 10;

const ORDER_STATUS_LABELS = {
  pending: 'Pending',
  confirmed: 'Confirmed',
  processing: 'Processing',
  ready_for_delivery: 'Ready for delivery',
  out_for_delivery: 'Out for delivery',
  delivered: 'Delivered',
  return_requested: 'Return requested',
  returned: 'Returned',
  cancellation_requested: 'Cancellation requested',
  cancelled: 'Cancelled',
  completed: 'Completed',
};

const PAYMENT_LABELS = {
  upi: 'UPI',
  card: 'Credit or debit card',
  cash: 'Cash on delivery',
  phonepe: 'PhonePe',
  'google-pay': 'Google Pay',
  paytm: 'Paytm',
};

function readStoredToken() {
  for (const storage of [localStorage, sessionStorage]) {
    try {
      const token = storage.getItem(AUTH_TOKEN_KEY);
      if (typeof token === 'string' && token.trim()) {
        return token.trim();
      }
    } catch {
      continue;
    }
  }
  return null;
}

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
  return `₹${parseMoney(amount).toLocaleString('en-IN')}`;
}

function formatOrderDate(dateString) {
  if (!dateString) return '';
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

function formatOrderStatus(status) {
  if (!status) return 'Pending';
  if (ORDER_STATUS_LABELS[status]) {
    return ORDER_STATUS_LABELS[status];
  }
  return String(status)
    .replace(/[_-]+/g, ' ')
    .replace(/^\w/, (char) => char.toUpperCase());
}

function formatPaymentMethod(method) {
  if (!method) return 'Not specified';
  return PAYMENT_LABELS[method] || method;
}

function MyOrders() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, loading: authLoading, logout } = useAuth();

  const [orders, setOrders] = useState([]);
  const [totalOrders, setTotalOrders] = useState(0);
  const [currentPage, setCurrentPage] = useState(1);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [retryCount, setRetryCount] = useState(0);

  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  useEffect(() => {
    if (authLoading) {
      return undefined;
    }

    const token = readStoredToken();
    if (!user || !token) {
      navigate('/login', {
        replace: true,
        state: { from: location },
      });
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function loadOrders() {
      setIsLoading(true);
      setLoadError('');

      const offset = (currentPage - 1) * PAGE_SIZE;
      const params = new URLSearchParams({
        offset: String(offset),
        limit: String(PAGE_SIZE),
      });

      try {
        const data = await apiRequest(`/orders?${params.toString()}`, {
          token,
          signal: controller.signal,
        });

        if (!isActive || controller.signal.aborted) {
          return;
        }

        const items = Array.isArray(data?.items) ? data.items : [];
        const total =
          typeof data?.total === 'number' && Number.isFinite(data.total)
            ? Math.max(0, data.total)
            : items.length;

        setOrders(items);
        setTotalOrders(total);
      } catch (err) {
        if (
          !isActive ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        if (err?.status === 401 || err?.status === 403) {
          logout();
          navigate('/login', {
            replace: true,
            state: { from: location, sessionExpired: true },
          });
          return;
        }

        setOrders([]);
        setTotalOrders(0);
        setLoadError(
          err instanceof Error && err.message
            ? err.message
            : 'Unable to load your orders right now.'
        );
      } finally {
        if (isActive && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadOrders();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [authLoading, user, currentPage, retryCount, logout, navigate, location]);

  const totalPages = Math.max(1, Math.ceil(totalOrders / PAGE_SIZE));

  useEffect(() => {
    if (!isLoading && !loadError && totalOrders > 0 && currentPage > totalPages) {
      setCurrentPage(totalPages);
    }
  }, [isLoading, loadError, totalOrders, currentPage, totalPages]);

  const statuses = useMemo(
    () => [...new Set(orders.map((order) => order.status).filter(Boolean))],
    [orders]
  );

  const visibleOrders = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return orders.filter((order) => {
      const matchesStatus =
        statusFilter === 'all' || order.status === statusFilter;
      const matchesQuery =
        !normalizedQuery ||
        (order.order_reference || '').toLowerCase().includes(normalizedQuery) ||
        (order.id || '').toLowerCase().includes(normalizedQuery);
      return matchesStatus && matchesQuery;
    });
  }, [orders, query, statusFilter]);

  const handleRetry = () => {
    setRetryCount((count) => count + 1);
  };

  return (
    <div className="orders-page">
      <Header />
      <main className="orders-main">
        <div className="orders-container">
          <header className="orders-page-heading">
            <div>
              <span className="orders-eyebrow">
                <ClipboardList size={15} />
                Your rental activity
              </span>
              <h1>My Orders</h1>
              <p>Review your LEASYT rental orders and their details.</p>
            </div>
            {!isLoading && !loadError && totalOrders > 0 && (
              <span className="orders-count">
                {totalOrders} {totalOrders === 1 ? 'order' : 'orders'}
              </span>
            )}
          </header>

          {authLoading || isLoading ? (
            <section className="orders-empty" role="status" aria-live="polite">
              <span className="orders-empty-icon">
                <ClipboardList size={34} />
              </span>
              <span className="orders-empty-eyebrow">Loading</span>
              <h2>Loading your orders...</h2>
              <p>Fetching your rental order history.</p>
            </section>
          ) : loadError ? (
            <section className="orders-empty" role="alert">
              <span className="orders-empty-icon">
                <AlertCircle size={34} />
              </span>
              <span className="orders-empty-eyebrow">Unable to load</span>
              <h2>Could not load your orders</h2>
              <p>{loadError}</p>
              <button
                type="button"
                className="orders-primary-button"
                onClick={handleRetry}
              >
                Retry
              </button>
            </section>
          ) : totalOrders === 0 ? (
            <section className="orders-empty">
              <span className="orders-empty-icon">
                <PackageOpen size={34} />
              </span>
              <span className="orders-empty-eyebrow">Nothing here yet</span>
              <h2>Your rental history starts here</h2>
              <p>
                Once you place an order, its reference, status, and price
                breakdown will appear on this page.
              </p>
              <Link to="/" className="orders-primary-button">
                Browse rentals
                <ArrowRight size={17} />
              </Link>
            </section>
          ) : (
            <>
              <section className="orders-filters" aria-label="Filter orders">
                <label>
                  Search by order reference
                  <input
                    type="search"
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="e.g. ORD-"
                  />
                </label>
                <label>
                  Status
                  <select
                    value={statusFilter}
                    onChange={(event) => setStatusFilter(event.target.value)}
                  >
                    <option value="all">All statuses</option>
                    {statuses.map((status) => (
                      <option key={status} value={status}>
                        {formatOrderStatus(status)}
                      </option>
                    ))}
                  </select>
                </label>
              </section>

              {visibleOrders.length > 0 ? (
                <>
                  <div className="orders-list">
                    {visibleOrders.map((order) => (
                      <article className="order-card" key={order.id}>
                        <header className="order-card-header">
                          <div className="order-card-id">
                            <span>Order reference</span>
                            <h2>
                              <Link
                                to={`/orders/${encodeURIComponent(order.id)}`}
                              >
                                {order.order_reference}
                              </Link>
                            </h2>
                          </div>
                          <div className="order-card-meta">
                            <span className="order-status">
                              {formatOrderStatus(order.status)}
                            </span>
                            <span className="order-date">
                              <CalendarDays size={15} />
                              {formatOrderDate(order.created_at)}
                            </span>
                          </div>
                        </header>

                        <div className="order-card-body">
                          <div className="order-info-grid">
                            <section className="order-info-block">
                              <h3>
                                <PackageOpen size={16} />
                                Items summary
                              </h3>
                              <p>
                                {order.item_count}{' '}
                                {order.item_count === 1 ? 'unit' : 'units'} in
                                this order
                              </p>
                              <p className="order-demo-disclaimer">
                                Open order details to view individual items and
                                rental dates.
                              </p>
                            </section>

                            <section className="order-info-block">
                              <h3>
                                <ShieldCheck size={16} />
                                Payment selection
                              </h3>
                              <p>{formatPaymentMethod(order.payment_method)}</p>
                              <p className="order-demo-disclaimer">
                                Prototype only — no payment was processed.
                              </p>
                            </section>
                          </div>

                          <section className="order-price-breakdown">
                            <h3>Price breakdown</h3>
                            <div>
                              <span>Rental charges</span>
                              <strong>
                                {formatCurrency(order.rental_subtotal)}
                              </strong>
                            </div>
                            {parseMoney(order.discount_amount) > 0 && (
                              <div className="order-discount-row">
                                <span>
                                  Promo discount
                                  {order.coupon_code_snapshot
                                    ? ` (${order.coupon_code_snapshot})`
                                    : ''}
                                </span>
                                <strong>
                                  −{formatCurrency(order.discount_amount)}
                                </strong>
                              </div>
                            )}
                            <div>
                              <span>Bengaluru delivery</span>
                              <strong>
                                {parseMoney(order.delivery_fee) === 0
                                  ? 'FREE'
                                  : formatCurrency(order.delivery_fee)}
                              </strong>
                            </div>
                            <div className="order-deposit-row">
                              <span>
                                Security deposit estimate
                                <small>
                                  No deposit is collected or refunded in this
                                  prototype.
                                </small>
                              </span>
                              <strong>
                                {formatCurrency(order.security_deposit)}
                              </strong>
                            </div>
                            <div className="order-total-row">
                              <span>Estimated total</span>
                              <strong>
                                {formatCurrency(order.estimated_total)}
                              </strong>
                            </div>
                          </section>

                          <Link
                            to={`/orders/${encodeURIComponent(order.id)}`}
                            className="order-card-detail-link"
                          >
                            View full order details
                            <ArrowRight size={16} aria-hidden="true" />
                          </Link>
                        </div>
                      </article>
                    ))}
                  </div>

                  {totalPages > 1 && (
                    <nav
                      aria-label="Orders pagination"
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        flexWrap: 'wrap',
                        gap: '12px',
                        marginTop: '8px',
                      }}
                    >
                      <span style={{ color: 'var(--color-text-muted)' }}>
                        Page <strong>{currentPage}</strong> of{' '}
                        <strong>{totalPages}</strong>
                      </span>
                      <div style={{ display: 'flex', gap: '8px' }}>
                        <button
                          type="button"
                          onClick={() => {
                            setStatusFilter('all');
                            setCurrentPage((page) => Math.max(1, page - 1));
                          }}
                          disabled={currentPage <= 1 || isLoading}
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px',
                            padding: '8px 14px',
                            border: '1px solid var(--color-grey-border)',
                            borderRadius: 'var(--radius-sm)',
                            background: 'var(--color-white)',
                            color: 'var(--color-navy)',
                            fontWeight: 600,
                            cursor:
                              currentPage <= 1 || isLoading
                                ? 'not-allowed'
                                : 'pointer',
                            opacity: currentPage <= 1 || isLoading ? 0.55 : 1,
                          }}
                        >
                          <ChevronLeft size={15} aria-hidden="true" />
                          Previous
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setStatusFilter('all');
                            setCurrentPage((page) =>
                              Math.min(totalPages, page + 1)
                            );
                          }}
                          disabled={currentPage >= totalPages || isLoading}
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px',
                            padding: '8px 14px',
                            border: '1px solid var(--color-grey-border)',
                            borderRadius: 'var(--radius-sm)',
                            background: 'var(--color-white)',
                            color: 'var(--color-navy)',
                            fontWeight: 600,
                            cursor:
                              currentPage >= totalPages || isLoading
                                ? 'not-allowed'
                                : 'pointer',
                            opacity:
                              currentPage >= totalPages || isLoading ? 0.55 : 1,
                          }}
                        >
                          Next
                          <ChevronRight size={15} aria-hidden="true" />
                        </button>
                      </div>
                    </nav>
                  )}
                </>
              ) : (
                <section className="orders-filter-empty" role="status">
                  <h2>No orders match these filters</h2>
                  <p>
                    Clear the search or status selection to view your orders.
                  </p>
                  <button
                    type="button"
                    onClick={() => {
                      setQuery('');
                      setStatusFilter('all');
                    }}
                  >
                    Clear filters
                  </button>
                </section>
              )}
            </>
          )}
        </div>
      </main>
      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default MyOrders;