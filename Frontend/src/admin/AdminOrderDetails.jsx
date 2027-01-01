import { useEffect, useRef, useState } from 'react';
import {
  ArrowLeft,
  ClipboardList,
  CreditCard,
  MapPin,
  PackageOpen,
  User,
} from 'lucide-react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { apiRequest } from '../services/api';
import { formatRentalDate } from '../utils/cart';
import { useAdminSession } from './AdminSessionContext';
import AdminOrderStatusSelect, {
  ORDER_STATUS_LABELS,
  formatOrderStatusLabel,
  getAllowedNextStatuses,
} from './AdminOrderStatusSelect';

const PAYMENT_LABELS = {
  upi: 'UPI',
  card: 'Credit or debit card',
  cash: 'Cash on delivery',
  phonepe: 'PhonePe',
  'google-pay': 'Google Pay',
  paytm: 'Paytm',
};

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

function formatDateTime(dateString) {
  if (!dateString) return '';
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function formatPaymentLabel(method) {
  if (!method) return 'Not specified';
  return PAYMENT_LABELS[method] || method;
}

function formatGenericStatus(status) {
  if (!status) return '';
  return String(status)
    .replace(/[_-]+/g, ' ')
    .replace(/^\w/, (char) => char.toUpperCase());
}

function AdminOrderDetails() {
  const { orderId } = useParams();
  const { token, logout } = useAdminSession();
  const navigate = useNavigate();
  const location = useLocation();

  const [order, setOrder] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [notFound, setNotFound] = useState(false);
  const [retryCount, setRetryCount] = useState(0);

  const [statusNote, setStatusNote] = useState('');
  const [isUpdatingStatus, setIsUpdatingStatus] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const isMountedRef = useRef(true);
  const updateAbortRef = useRef(null);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      updateAbortRef.current?.abort();
      updateAbortRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!token) {
      return undefined;
    }

    const trimmedId = typeof orderId === 'string' ? orderId.trim() : '';
    if (!trimmedId) {
      setOrder(null);
      setIsLoading(false);
      setLoadError('');
      setNotFound(true);
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function loadOrderDetail() {
      setIsLoading(true);
      setLoadError('');
      setNotFound(false);
      setFeedback(null);
      setOrder(null);

      try {
        const data = await apiRequest(
          `/admin/orders/${encodeURIComponent(trimmedId)}`,
          {
            token,
            signal: controller.signal,
          }
        );

        if (!isActive || !isMountedRef.current || controller.signal.aborted) {
          return;
        }

        setOrder(data);
      } catch (err) {
        if (
          !isActive ||
          !isMountedRef.current ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        if (
          err?.status === 401 ||
          (err?.status === 403 && /inactive/i.test(err?.message || ''))
        ) {
          logout();
          navigate('/admin/login', {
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
        if (isActive && isMountedRef.current && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadOrderDetail();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [token, orderId, retryCount, logout, navigate, location]);

  const handleStatusChange = async (nextStatus) => {
    if (!order || isUpdatingStatus || !token) {
      return;
    }

    updateAbortRef.current?.abort();
    const controller = new AbortController();
    updateAbortRef.current = controller;

    setIsUpdatingStatus(true);
    setFeedback(null);

    const payload = { status: nextStatus };
    const trimmedNote = statusNote.trim();
    if (trimmedNote) {
      payload.note = trimmedNote;
    }

    try {
      const updatedOrder = await apiRequest(
        `/admin/orders/${encodeURIComponent(order.id)}/status`,
        {
          method: 'PATCH',
          token,
          signal: controller.signal,
          body: payload,
        }
      );

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      setOrder(updatedOrder);
      setStatusNote('');
      setFeedback({
        type: 'success',
        message: `Order status updated to ${
          ORDER_STATUS_LABELS[updatedOrder.status] || updatedOrder.status
        }.`,
      });
    } catch (error) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        error?.name === 'AbortError'
      ) {
        return;
      }

      if (
        error?.status === 401 ||
        (error?.status === 403 && /inactive/i.test(error?.message || ''))
      ) {
        logout();
        navigate('/admin/login', {
          replace: true,
          state: { from: location, sessionExpired: true },
        });
        return;
      }

      setFeedback({
        type: 'error',
        message:
          error instanceof Error && error.message
            ? error.message
            : 'The order status could not be updated.',
      });
    } finally {
      if (updateAbortRef.current === controller) {
        updateAbortRef.current = null;
      }
      if (isMountedRef.current && !controller.signal.aborted) {
        setIsUpdatingStatus(false);
      }
    }
  };

  if (isLoading) {
    return (
      <section className="admin-page admin-order-missing" role="status" aria-live="polite">
        <Link className="admin-back-link" to="/admin/orders">
          <ArrowLeft size={16} aria-hidden="true" />
          Back to orders
        </Link>
        <p className="admin-eyebrow">LOADING ORDER</p>
        <h1>Loading order details...</h1>
        <p>Fetching full order information from the backend.</p>
      </section>
    );
  }

  if (loadError) {
    return (
      <section className="admin-page admin-order-missing" role="alert">
        <Link className="admin-back-link" to="/admin/orders">
          <ArrowLeft size={16} aria-hidden="true" />
          Back to orders
        </Link>
        <p className="admin-eyebrow">ORDER ERROR</p>
        <h1>Unable to load order</h1>
        <p>{loadError}</p>
        <button
          type="button"
          className="admin-button admin-button--secondary"
          style={{ marginTop: '14px' }}
          onClick={() => setRetryCount((count) => count + 1)}
        >
          Retry
        </button>
      </section>
    );
  }

  if (notFound || !order) {
    return (
      <section className="admin-page admin-order-missing">
        <Link className="admin-back-link" to="/admin/orders">
          <ArrowLeft size={16} aria-hidden="true" />
          Back to orders
        </Link>
        <p className="admin-eyebrow">ORDER NOT FOUND</p>
        <h1>Order details unavailable</h1>
        <p>We could not find an order matching this ID.</p>
      </section>
    );
  }

  const address = order.address;
  const addressLines = address
    ? [
        address.address_line_1,
        address.address_line_2,
        address.locality,
        address.landmark,
        address.city,
        address.state,
        address.postal_code,
      ].filter(Boolean)
    : [];
  const items = Array.isArray(order.items) ? order.items : [];
  const statusHistory = Array.isArray(order.status_history)
    ? order.status_history
    : [];
  const payments = Array.isArray(order.payments) ? order.payments : [];
  const refunds = Array.isArray(order.refunds) ? order.refunds : [];
  const canTransition = getAllowedNextStatuses(order.status).length > 0;

  return (
    <section className="admin-page">
      <Link className="admin-back-link" to="/admin/orders">
        <ArrowLeft size={16} aria-hidden="true" />
        Back to orders
      </Link>

      <header className="admin-page-heading admin-order-detail-heading">
        <div>
          <p className="admin-eyebrow">ORDER DETAILS · LIVE BACKEND</p>
          <h1>{order.order_reference}</h1>
          <p>
            Placed {formatDateTime(order.created_at)} ·{' '}
            {order.customer?.email || ''}
          </p>
        </div>
        <div className="admin-order-status-editor">
          <span>Order status</span>
          <AdminOrderStatusSelect
            orderId={order.order_reference || order.id}
            status={order.status}
            onChange={handleStatusChange}
            disabled={isUpdatingStatus}
          />
          {canTransition && (
            <input
              type="text"
              value={statusNote}
              onChange={(event) => setStatusNote(event.target.value)}
              placeholder="Optional status note"
              maxLength={250}
              disabled={isUpdatingStatus}
              aria-label="Optional status update note"
              style={{
                minHeight: '34px',
                padding: '0 8px',
                border: '1px solid #cfd8dd',
                borderRadius: '8px',
                fontSize: '0.75rem',
              }}
            />
          )}
        </div>
      </header>

      {feedback && (
        <p
          className={`admin-feedback admin-feedback--${feedback.type}`}
          role={feedback.type === 'error' ? 'alert' : 'status'}
        >
          {feedback.message}
        </p>
      )}

      <div className="admin-order-detail-grid">
        <div className="admin-order-detail-main">
          <section className="admin-section admin-detail-card">
            <div className="admin-detail-card__heading">
              <PackageOpen size={19} aria-hidden="true" />
              <h2>Rental items</h2>
            </div>
            <div className="admin-detail-items">
              {items.map((item) => (
                <article className="admin-detail-item" key={item.id}>
                  <span className="admin-detail-item__fallback">
                    <PackageOpen size={19} aria-hidden="true" />
                  </span>
                  <div className="admin-detail-item__copy">
                    <h3>{item.product_name || 'Rental item'}</h3>
                    <p>
                      {item.category_name || 'Category'} · {item.quantity}{' '}
                      {item.quantity === 1 ? 'unit' : 'units'}
                      {item.product_sku ? ` · SKU: ${item.product_sku}` : ''}
                    </p>
                    <p>
                      {formatRentalDate(item.rental_start_date)} –{' '}
                      {formatRentalDate(item.rental_end_date)} ·{' '}
                      {item.rental_duration_days}{' '}
                      {item.rental_duration_days === 1 ? 'day' : 'days'}
                    </p>
                    <small>
                      {formatCurrency(item.daily_rental_price)} / day · Deposit{' '}
                      {formatCurrency(item.security_deposit)} / unit
                    </small>
                  </div>
                  <strong>{formatCurrency(item.rental_subtotal)}</strong>
                </article>
              ))}
            </div>
          </section>

          <section className="admin-section admin-detail-card">
            <div className="admin-detail-card__heading">
              <MapPin size={19} aria-hidden="true" />
              <h2>Delivery address</h2>
            </div>
            {address ? (
              <>
                <strong>{address.recipient_name || 'Recipient'}</strong>
                {address.phone && <p>{address.phone}</p>}
                <p>
                  {addressLines.length
                    ? addressLines.join(', ')
                    : 'Address details unavailable'}
                </p>
              </>
            ) : (
              <p>No address snapshot recorded for this order.</p>
            )}
          </section>

          <section className="admin-section admin-detail-card">
            <div className="admin-detail-card__heading">
              <ClipboardList size={19} aria-hidden="true" />
              <h2>Status history</h2>
            </div>
            {statusHistory.length > 0 ? (
              <div style={{ display: 'grid', gap: '10px' }}>
                {statusHistory.map((entry, index) => (
                  <div
                    className="admin-request-status"
                    key={`${entry.new_status}-${entry.created_at}-${index}`}
                    style={{
                      padding: '10px 12px',
                      borderRadius: '8px',
                      background: '#f8fafb',
                      border: '1px solid #edf0f2',
                    }}
                  >
                    <strong style={{ display: 'block', fontSize: '0.82rem' }}>
                      {formatOrderStatusLabel(entry.new_status)}
                      {entry.previous_status
                        ? ` (from ${formatOrderStatusLabel(
                            entry.previous_status
                          )})`
                        : ''}
                    </strong>
                    {entry.note && (
                      <p style={{ margin: '4px 0 0', fontSize: '0.78rem' }}>
                        {entry.note}
                      </p>
                    )}
                    <small style={{ color: '#7a8790', fontSize: '0.72rem' }}>
                      {formatDateTime(entry.created_at)}
                    </small>
                  </div>
                ))}
              </div>
            ) : (
              <p>No status history recorded.</p>
            )}
          </section>
        </div>

        <aside className="admin-order-detail-aside">
          <section className="admin-section admin-detail-card">
            <div className="admin-detail-card__heading">
              <User size={19} aria-hidden="true" />
              <h2>Customer</h2>
            </div>
            <strong>{order.customer?.full_name || 'Customer'}</strong>
            <p>{order.customer?.email || ''}</p>
            {order.customer?.phone && <p>{order.customer.phone}</p>}
            <small>
              Account status:{' '}
              {order.customer?.is_active ? 'Active' : 'Inactive'}
            </small>
          </section>

          <section className="admin-section admin-detail-card">
            <div className="admin-detail-card__heading">
              <CreditCard size={19} aria-hidden="true" />
              <h2>Payment & refunds</h2>
            </div>
            <strong>{formatPaymentLabel(order.payment_method)}</strong>
            {payments.length > 0 ? (
              payments.map((payment) => (
                <p key={payment.id}>
                  Payment: {formatGenericStatus(payment.status)} ·{' '}
                  {formatCurrency(payment.amount)} ({payment.currency})
                </p>
              ))
            ) : (
              <p>No payment record attached.</p>
            )}
            {refunds.length > 0 &&
              refunds.map((refund) => (
                <p key={refund.id}>
                  Refund ({formatGenericStatus(refund.status)}):{' '}
                  {formatCurrency(refund.amount)} — {refund.reason}
                </p>
              ))}
            <small>
              Payment selection is recorded in the prototype; live gateway
              settlement is not connected.
            </small>
          </section>

          <section className="admin-section admin-detail-card admin-price-breakdown">
            <h2>Price breakdown</h2>
            <div>
              <span>Rental charges</span>
              <strong>{formatCurrency(order.rental_subtotal)}</strong>
            </div>
            {parseMoney(order.discount_amount) > 0 && (
              <div>
                <span>
                  Promo discount
                  {order.coupon_code_snapshot
                    ? ` (${order.coupon_code_snapshot})`
                    : ''}
                </span>
                <strong>−{formatCurrency(order.discount_amount)}</strong>
              </div>
            )}
            <div>
              <span>Delivery fee</span>
              <strong>
                {parseMoney(order.delivery_fee) === 0
                  ? 'FREE'
                  : formatCurrency(order.delivery_fee)}
              </strong>
            </div>
            <div>
              <span>Security deposit estimate</span>
              <strong>{formatCurrency(order.security_deposit)}</strong>
            </div>
            <div className="admin-price-breakdown__total">
              <span>Estimated total</span>
              <strong>{formatCurrency(order.estimated_total)}</strong>
            </div>
          </section>
        </aside>
      </div>
    </section>
  );
}

export default AdminOrderDetails;