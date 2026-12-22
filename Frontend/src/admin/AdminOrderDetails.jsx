import { useState } from 'react';
import { ArrowLeft, CreditCard, MapPin, PackageOpen } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import AdminOrderStatusSelect from './AdminOrderStatusSelect';
import {
  calculateItemRental,
  calculateRentalEndDate,
  formatRentalDate,
} from '../utils/cart';
import {
  getDemoOrderById,
  updateDemoOrderStatus,
} from '../utils/orders';
import { PAYMENT_LABELS, STATUS_LABELS } from '../utils/orderLabels';

function formatCurrency(amount) {
  return `₹${Number(amount || 0).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`;
}

function formatDate(dateString) {
  return new Date(dateString).toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

function getOrderStatus(order) {
  return Object.hasOwn(STATUS_LABELS, order.status)
    ? order.status
    : 'demo-confirmed';
}

function AdminOrderDetails() {
  const { orderId } = useParams();
  const [savedOrder, setSavedOrder] = useState(() => ({
    id: orderId,
    value: getDemoOrderById(orderId),
  }));
  const [savedFeedback, setSavedFeedback] = useState(null);
  const order =
    savedOrder.id === orderId ? savedOrder.value : getDemoOrderById(orderId);
  const feedback =
    savedFeedback?.id === orderId ? savedFeedback.value : null;

  const handleStatusChange = (status) => {
    setSavedFeedback(null);
    try {
      setSavedOrder({
        id: orderId,
        value: updateDemoOrderStatus(orderId, status),
      });
      setSavedFeedback({
        id: orderId,
        value: {
          type: 'success',
          message: 'The demo status was saved in this browser.',
        },
      });
    } catch (error) {
      setSavedFeedback({
        id: orderId,
        value: {
          type: 'error',
          message: error.message || 'The demo order status could not be saved.',
        },
      });
    }
  };

  if (!order) {
    return (
      <section className="admin-page admin-order-missing">
        <Link className="admin-back-link" to="/admin/orders">
          <ArrowLeft size={16} aria-hidden="true" />
          Back to orders
        </Link>
        <p className="admin-eyebrow">ORDER NOT FOUND</p>
        <h1>Order details unavailable</h1>
        <p>
          This order is not present in the browser-local demo data. It may have
          been cleared or saved in a different browser.
        </p>
      </section>
    );
  }

  const addressLines = [
    order.address.addressLine1,
    order.address.addressLine2,
    order.address.locality,
    order.address.landmark,
    order.address.city,
    order.address.state,
    order.address.pinCode,
  ].filter(Boolean);
  const paymentLabel =
    PAYMENT_LABELS[order.paymentMethod] || order.paymentMethod || 'Not specified';

  return (
    <section className="admin-page">
      <Link className="admin-back-link" to="/admin/orders">
        <ArrowLeft size={16} aria-hidden="true" />
        Back to orders
      </Link>

      <header className="admin-page-heading admin-order-detail-heading">
        <div>
          <p className="admin-eyebrow">BROWSER-LOCAL DEMO ORDER</p>
          <h1>{order.id}</h1>
          <p>Saved {formatDate(order.createdAt)} · {order.userEmail}</p>
        </div>
        <div className="admin-order-status-editor">
          <span>Order status</span>
          <AdminOrderStatusSelect
            orderId={order.id}
            status={getOrderStatus(order)}
            onChange={handleStatusChange}
          />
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
              {order.items.map((item, index) => {
                const duration = item.rentalDurationDays || item.days;
                return (
                  <article
                    className="admin-detail-item"
                    key={`${item.id}-${index}`}
                  >
                    {item.image ? (
                      <img src={item.image} alt="" loading="lazy" />
                    ) : (
                      <span className="admin-detail-item__fallback">
                        <PackageOpen size={19} aria-hidden="true" />
                      </span>
                    )}
                    <div className="admin-detail-item__copy">
                      <h3>{item.name || 'Rental listing'}</h3>
                      <p>
                        {item.category || 'Demo catalogue'} · {item.quantity}{' '}
                        {item.quantity === 1 ? 'unit' : 'units'}
                      </p>
                      <p>
                        {formatRentalDate(item.startDate)} –{' '}
                        {calculateRentalEndDate(item.startDate, duration)} ·{' '}
                        {duration} {duration === 1 ? 'day' : 'days'}
                      </p>
                      <small>
                        {formatCurrency(item.dailyPrice)} / day · Sample
                        deposit {formatCurrency(item.deposit)} / unit
                      </small>
                    </div>
                    <strong>
                      {formatCurrency(
                        calculateItemRental({ ...item, days: duration })
                      )}
                    </strong>
                  </article>
                );
              })}
            </div>
          </section>

          <section className="admin-section admin-detail-card">
            <div className="admin-detail-card__heading">
              <MapPin size={19} aria-hidden="true" />
              <h2>Delivery address</h2>
            </div>
            <strong>
              {order.address.fullName || order.address.name || 'Name not provided'}
            </strong>
            {order.address.phone && <p>{order.address.phone}</p>}
            <p>{addressLines.length ? addressLines.join(', ') : 'Address details unavailable'}</p>
            <small>Saved for this demo only. Delivery is not scheduled.</small>
          </section>
        </div>

        <aside className="admin-order-detail-aside">
          <section className="admin-section admin-detail-card">
            <div className="admin-detail-card__heading">
              <CreditCard size={19} aria-hidden="true" />
              <h2>Payment selection</h2>
            </div>
            <strong>{paymentLabel}</strong>
            <p>No payment was processed or requested.</p>
          </section>

          <section className="admin-section admin-detail-card admin-price-breakdown">
            <h2>Price breakdown</h2>
            <div>
              <span>Rental charges</span>
              <strong>{formatCurrency(order.totals.rentalSubtotal)}</strong>
            </div>
            {order.totals.discountAmount > 0 && (
              <div>
                <span>Demo discount{order.coupon?.code ? ` (${order.coupon.code})` : ''}</span>
                <strong>−{formatCurrency(order.totals.discountAmount)}</strong>
              </div>
            )}
            <div>
              <span>Sample delivery fee</span>
              <strong>
                {order.totals.deliveryFee === 0
                  ? 'FREE · demo'
                  : formatCurrency(order.totals.deliveryFee)}
              </strong>
            </div>
            <div>
              <span>Sample security deposit estimate</span>
              <strong>{formatCurrency(order.totals.totalSecurityDeposit)}</strong>
            </div>
            <div className="admin-price-breakdown__total">
              <span>Estimated total payable</span>
              <strong>{formatCurrency(order.totals.estimatedTotalPayable)}</strong>
            </div>
          </section>
        </aside>
      </div>

      <p className="admin-data-disclosure" role="note">
        Statuses describe this browser demo only. No customer notification,
        payment, delivery, return pickup, tracking, or refund action is triggered.
      </p>
    </section>
  );
}

export default AdminOrderDetails;
