import {
  CreditCard,
  MapPin,
  PackageOpen,
  ShieldCheck,
} from 'lucide-react';
import {
  calculateItemRental,
  calculateRentalEndDate,
  formatRentalDate,
} from '../../utils/cart';
import { PAYMENT_LABELS, STATUS_LABELS } from '../../utils/orderLabels';
import './OrderReceipt.css';

function formatCurrency(amount) {
  return `₹${Number(amount || 0).toLocaleString('en-IN')}`;
}

function formatOrderDate(dateString) {
  return new Date(dateString).toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

function OrderReceipt({ order }) {
  const paymentLabel =
    PAYMENT_LABELS[order.paymentMethod] || order.paymentMethod || 'Not specified';
  const statusLabel = STATUS_LABELS[order.status] || 'Demo order saved';
  const addressLines = [
    order.address.addressLine1,
    order.address.addressLine2,
    order.address.locality,
    order.address.landmark,
    order.address.city,
    order.address.state,
    order.address.pinCode,
  ].filter(Boolean);

  return (
    <article className="order-receipt">
      <header className="order-receipt__header">
        <div>
          <span className="order-receipt__eyebrow">Demo order reference</span>
          <h2>{order.id}</h2>
        </div>
        <div className="order-receipt__status">
          <span>{statusLabel}</span>
          <small>Saved {formatOrderDate(order.createdAt)}</small>
        </div>
      </header>

      <section className="order-receipt__section" aria-label="Ordered rental items">
        <h3><PackageOpen size={17} /> Rental items</h3>
        <div className="order-receipt__items">
          {order.items.map((item, index) => {
            const duration = item.rentalDurationDays || item.days;
            return (
              <article className="order-receipt__item" key={`${item.id}-${index}`}>
                {item.image ? (
                  <img src={item.image} alt="" loading="lazy" />
                ) : (
                  <span className="order-receipt__image-fallback">
                    <PackageOpen size={20} aria-hidden="true" />
                  </span>
                )}
                <div className="order-receipt__item-copy">
                  <h4>{item.name || 'Rental listing'}</h4>
                  <p>{item.category || 'Demo catalogue'} · {item.quantity} {item.quantity === 1 ? 'unit' : 'units'}</p>
                  <p>{formatRentalDate(item.startDate)} – {calculateRentalEndDate(item.startDate, duration)} · {duration} {duration === 1 ? 'day' : 'days'}</p>
                  <small>{formatCurrency(item.dailyPrice)} / day · Sample deposit {formatCurrency(item.deposit)} / unit</small>
                </div>
                <strong>{formatCurrency(calculateItemRental({ ...item, days: duration }))}</strong>
              </article>
            );
          })}
        </div>
      </section>

      <div className="order-receipt__info-grid">
        <section className="order-receipt__info" aria-label="Delivery address">
          <h3><MapPin size={17} /> Delivery address</h3>
          <strong>{order.address.fullName || order.address.name}</strong>
          {order.address.phone && <p>{order.address.phone}</p>}
          <p>{addressLines.join(', ')}</p>
          <small>Address saved for this demo only. Delivery is not scheduled.</small>
        </section>
        <section className="order-receipt__info" aria-label="Payment selection">
          <h3><CreditCard size={17} /> Payment selection</h3>
          <strong>{paymentLabel}</strong>
          <p>No payment was processed or requested.</p>
        </section>
      </div>

      <section className="order-receipt__totals" aria-label="Order price breakdown">
        <h3>Price breakdown</h3>
        <div><span>Rental charges</span><strong>{formatCurrency(order.totals.rentalSubtotal)}</strong></div>
        {order.totals.discountAmount > 0 && (
          <div className="order-receipt__discount">
            <span>Demo discount{order.coupon?.code ? ` (${order.coupon.code})` : ''}</span>
            <strong>−{formatCurrency(order.totals.discountAmount)}</strong>
          </div>
        )}
        <div><span>Sample delivery fee</span><strong>{order.totals.deliveryFee === 0 ? 'FREE · demo' : formatCurrency(order.totals.deliveryFee)}</strong></div>
        <div className="order-receipt__deposit">
          <span>Sample security deposit estimate<small>No deposit is collected or refunded in this demo.</small></span>
          <strong>{formatCurrency(order.totals.totalSecurityDeposit)}</strong>
        </div>
        <div className="order-receipt__total">
          <span>Estimated total payable</span>
          <strong>{formatCurrency(order.totals.estimatedTotalPayable)}</strong>
        </div>
      </section>

      <p className="order-receipt__disclaimer">
        <ShieldCheck size={16} aria-hidden="true" />
        <span>
          <strong>Frontend demo only.</strong> Booking confirmation, payment, delivery,
          return pickup, live tracking, and refunds are not connected to services.
        </span>
      </p>
    </article>
  );
}

export default OrderReceipt;
