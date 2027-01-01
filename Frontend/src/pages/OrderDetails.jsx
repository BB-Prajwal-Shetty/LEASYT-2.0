import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, ClipboardList, CreditCard } from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import OrderReceipt from '../components/orders/OrderReceipt';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import './OrderJourney.css';

const AUTH_TOKEN_KEY = 'leasyt_access_token';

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
  return `â‚¹${parseMoney(amount).toLocaleString('en-IN')}`;
}

function formatLabel(value, labelMap) {
  if (!value) return '';
  if (labelMap[value]) return labelMap[value];
  return String(value)
    .replace(/[_-]+/g, ' ')
    .replace(/^\w/, (char) => char.toUpperCase());
}

function formatDateTime(dateString) {
  if (!dateString) return '';

  const normalizedDateString =
    /(?:Z|[+-]\d{2}:\d{2})$/i.test(dateString)
      ? dateString
      : `${dateString}Z`;

  const date = new Date(normalizedDateString);
  if (Number.isNaN(date.getTime())) return '';

  return date.toLocaleString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Kolkata',
  });
}

function OrderDetails() {
  const { orderId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const { user, loading: authLoading, logout } = useAuth();

  const [order, setOrder] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [notFound, setNotFound] = useState(false);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    if (authLoading) {
      return undefined;
    }

    const token = readStoredToken();
    if (!user || !token) {
      setOrder(null);
      navigate('/login', {
        replace: true,
        state: { from: location },
      });
      return undefined;
    }

    const trimmedOrderId = typeof orderId === 'string' ? orderId.trim() : '';
    if (!trimmedOrderId) {
      setOrder(null);
      setIsLoading(false);
      setLoadError('');
      setNotFound(true);
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function fetchOrderDetail() {
      setIsLoading(true);
      setLoadError('');
      setNotFound(false);
      setOrder(null);

      try {
        const data = await apiRequest(
          `/orders/${encodeURIComponent(trimmedOrderId)}`,
          {
            token,
            signal: controller.signal,
          }
        );

        if (!isActive || controller.signal.aborted) {
          return;
        }

        if (data && typeof data === 'object') {
          setOrder(data);
        } else {
          setNotFound(true);
        }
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

        if (err?.status === 404) {
          setNotFound(true);
        } else {
          setLoadError(
            err instanceof Error && err.message
              ? err.message
              : 'Unable to load order details right now.'
          );
        }
      } finally {
        if (isActive && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    fetchOrderDetail();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [authLoading, user, orderId, retryCount, logout, navigate, location]);

  const handleRetry = () => {
    setRetryCount((count) => count + 1);
  };

  const statusHistory = Array.isArray(order?.status_history)
    ? order.status_history
    : [];
  const payments = Array.isArray(order?.payments) ? order.payments : [];

  return (
    <div className="order-journey-page">
      <Header />
      <main className="order-journey-main">
        <div className="order-journey-container">
          {authLoading || isLoading ? (
            <section
              className="order-journey-not-found"
              role="status"
              aria-live="polite"
            >
              <h1>Loading order details...</h1>
              <p>Fetching your rental order from the server.</p>
            </section>
          ) : loadError ? (
            <section className="order-journey-not-found" role="alert">
              <h1>Unable to load order</h1>
              <p>{loadError}</p>
              <div className="order-journey-actions">
                <button
                  type="button"
                  className="order-journey-primary"
                  onClick={handleRetry}
                >
                  Retry
                </button>
                <Link to="/my-orders" className="order-journey-secondary">
                  Go to My Orders
                </Link>
              </div>
            </section>
          ) : notFound || !order ? (
            <section className="order-journey-not-found">
              <h1>Order not found</h1>
              <p>
                We could not find an order matching this link for your account.
              </p>
              <Link to="/my-orders">Go to My Orders</Link>
            </section>
          ) : (
            <>
              <header className="order-detail-heading">
                <Link to="/my-orders" className="order-detail-back">
                  <ArrowLeft size={16} aria-hidden="true" />
                  Back to My Orders
                </Link>
                <p>Order reference Â· {order.order_reference}</p>
                <h1>Order details</h1>
              </header>

              <OrderReceipt order={order} />

              {statusHistory.length > 0 && (
                <section
                  className="order-lifecycle-card"
                  aria-labelledby="order-history-title"
                >
                  <div>
                    <p className="order-lifecycle-eyebrow">Status timeline</p>
                    <h2 id="order-history-title">Order status history</h2>
                    <p>
                      Updates recorded on the server for order{' '}
                      {order.order_reference}.
                    </p>
                  </div>

                  {statusHistory.map((entry, index) => (
                    <div
                      className="order-request-status"
                      key={`${entry.new_status}-${entry.created_at}-${index}`}
                    >
                      <strong>
                        {formatLabel(entry.new_status, ORDER_STATUS_LABELS)}
                        {entry.previous_status
                          ? ` (from ${formatLabel(
                              entry.previous_status,
                              ORDER_STATUS_LABELS
                            )})`
                          : ''}
                      </strong>
                      {entry.note && <span>{entry.note}</span>}
                      {entry.created_at && (
                        <span>{formatDateTime(entry.created_at)}</span>
                      )}
                    </div>
                  ))}
                </section>
              )}

              {payments.length > 0 && (
                <section
                  className="order-lifecycle-card"
                  aria-labelledby="order-payment-title"
                >
                  <div>
                    <p className="order-lifecycle-eyebrow">Payment record</p>
                    <h2 id="order-payment-title">Payment details</h2>
                    <p>
                      Recorded payment selection and status for this prototype
                      order.
                    </p>
                  </div>

                  {payments.map((payment) => (
                    <div className="order-request-status" key={payment.id}>
                      <strong>
                        <CreditCard
                          size={15}
                          aria-hidden="true"
                          style={{
                            verticalAlign: 'text-bottom',
                            marginRight: '6px',
                          }}
                        />
                        {formatLabel(payment.payment_method, PAYMENT_LABELS)} Â·{' '}
                        {formatLabel(payment.status, {})}
                      </strong>
                      <span>
                        Amount: {formatCurrency(payment.amount)} (
                        {payment.currency || 'INR'})
                      </span>
                      {payment.created_at && (
                        <span>
                          Recorded {formatDateTime(payment.created_at)}
                        </span>
                      )}
                    </div>
                  ))}

                  <p className="order-lifecycle-note">
                    <ClipboardList size={15} aria-hidden="true" />
                    Prototype only â€” payment selection is stored, but no live
                    payment transaction is processed.
                  </p>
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

export default OrderDetails;