import {
  CreditCard,
  MapPin,
  PackageOpen,
  ShieldCheck,
} from 'lucide-react';
import { formatRentalDate } from '../../utils/cart';
import './OrderReceipt.css';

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

function formatLabel(value, labelMap) {
  if (!value) return '';
  if (labelMap[value]) return labelMap[value];
  return String(value)
    .replace(/[_-]+/g, ' ')
    .replace(/^\w/, (char) => char.toUpperCase());
}

function OrderReceipt({ order }) {
  const paymentLabel = order.payment_method
    ? formatLabel(order.payment_method, PAYMENT_LABELS)
    : 'Not specified';
  const statusLabel = order.status
    ? formatLabel(order.status, ORDER_STATUS_LABELS)
    : 'Pending';

  const latestPayment =
    Array.isArray(order.payments) && order.payments.length > 0
      ? order.payments[order.payments.length - 1]
      : null;
  const rawPaymentStatus = order.payment_status ?? latestPayment?.status ?? null;
  const paymentStatusLabel = rawPaymentStatus
    ? formatLabel(rawPaymentStatus, {})
    : null;

  const address = order.address || {};
  const addressLines = [
    address.address_line_1,
    address.address_line_2,
    address.locality,
    address.landmark,
    address.city,
    address.state,
    address.postal_code,
  ].filter(Boolean);

  const items = Array.isArray(order.items) ? order.items : [];
  const discountAmount = parseMoney(order.discount_amount);
  const deliveryFee = parseMoney(order.delivery_fee);

  return (
    <article className="order-receipt">
      <header className="order-receipt__header">
        <div>
          <span className="order-receipt__eyebrow">Order reference</span>
          <h2>{order.order_reference}</h2>
        </div>
        <div className="order-receipt__status">
          <span>{statusLabel}</span>
          {order.created_at && (
            <small>Placed {formatOrderDate(order.created_at)}</small>
          )}
        </div>
      </header>

      <section
        className="order-receipt__section"
        aria-label="Ordered rental items"
      >
        <h3>
          <PackageOpen size={17} /> Rental items
        </h3>
        <div className="order-receipt__items">
          {items.map((item) => (
            <article className="order-receipt__item" key={item.id}>
              <span className="order-receipt__image-fallback">
                <PackageOpen size={20} aria-hidden="true" />
              </span>
              <div className="order-receipt__item-copy">
                <h4>{item.product_name || 'Rental listing'}</h4>
                <p>
                  {item.category_name || 'Rental'} · {item.quantity}{' '}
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
                  {formatCurrency(item.daily_rental_price)} / day · Security
                  deposit estimate {formatCurrency(item.security_deposit)} /
                  unit
                </small>
              </div>
              <strong>{formatCurrency(item.rental_subtotal)}</strong>
            </article>
          ))}
        </div>
      </section>

      <div className="order-receipt__info-grid">
        <section className="order-receipt__info" aria-label="Delivery address">
          <h3>
            <MapPin size={17} /> Delivery address
          </h3>
          <strong>{address.recipient_name || 'Customer'}</strong>
          {address.phone && <p>{address.phone}</p>}
          {addressLines.length > 0 && <p>{addressLines.join(', ')}</p>}
        </section>
        <section
          className="order-receipt__info"
          aria-label="Payment selection"
        >
          <h3>
            <CreditCard size={17} /> Payment selection
          </h3>
          <strong>{paymentLabel}</strong>
          {paymentStatusLabel && <p>Status: {paymentStatusLabel}</p>}
          <small>
            Payment selection is stored for this prototype; no live payment was
            processed.
          </small>
        </section>
      </div>

      <section
        className="order-receipt__totals"
        aria-label="Order price breakdown"
      >
        <h3>Price breakdown</h3>
        <div>
          <span>Rental charges</span>
          <strong>{formatCurrency(order.rental_subtotal)}</strong>
        </div>
        {discountAmount > 0 && (
          <div className="order-receipt__discount">
            <span>
              Promo discount
              {order.coupon_code_snapshot
                ? ` (${order.coupon_code_snapshot})`
                : ''}
            </span>
            <strong>−{formatCurrency(discountAmount)}</strong>
          </div>
        )}
        <div>
          <span>Delivery fee</span>
          <strong>
            {deliveryFee === 0 ? 'FREE' : formatCurrency(deliveryFee)}
          </strong>
        </div>
        <div className="order-receipt__deposit">
          <span>
            Security deposit estimate
            <small>
              No deposit is collected or refunded in this prototype.
            </small>
          </span>
          <strong>{formatCurrency(order.security_deposit)}</strong>
        </div>
        <div className="order-receipt__total">
          <span>Estimated total</span>
          <strong>{formatCurrency(order.estimated_total)}</strong>
        </div>
      </section>

      <p className="order-receipt__disclaimer">
        <ShieldCheck size={16} aria-hidden="true" />
        <span>
          <strong>Prototype order summary.</strong> Order details and totals
          are persisted by the backend; live payment collection, delivery
          tracking, and automated deposit refunds are not enabled in this
          prototype.
        </span>
      </p>
    </article>
  );
}

export default OrderReceipt;