import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  CalendarDays,
  ClipboardList,
  PackageOpen,
  ShieldCheck,
  Truck,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { useAuth } from '../context/AuthContext';
import {
  calculateItemRental,
  calculateRentalEndDate,
  formatRentalDate,
} from '../utils/cart';
import { getOrdersForUser } from '../utils/orders';
import { PAYMENT_LABELS, STATUS_LABELS } from '../utils/orderLabels';
import './MyOrders.css';

function formatCurrency(amount) {
  return `₹${amount.toLocaleString('en-IN')}`;
}

function formatOrderDate(dateString) {
  return new Date(dateString).toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

function MyOrders() {
  const { user } = useAuth();
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const orders = useMemo(() => getOrdersForUser(user.email), [user.email]);
  const visibleOrders = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return orders.filter((order) => {
      const matchesStatus =
        statusFilter === 'all' ||
        (order.status || 'demo-confirmed') === statusFilter;
      const matchesQuery =
        !normalizedQuery ||
        order.id.toLowerCase().includes(normalizedQuery) ||
        order.items.some((item) =>
          (item.name || '').toLowerCase().includes(normalizedQuery)
        );
      return matchesStatus && matchesQuery;
    });
  }, [orders, query, statusFilter]);
  const statuses = [...new Set(orders.map((order) => order.status || 'demo-confirmed'))];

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
            {orders.length > 0 && (
              <span className="orders-count">
                {orders.length} {orders.length === 1 ? 'order' : 'orders'}
              </span>
            )}
          </header>

          {orders.length === 0 ? (
            <section className="orders-empty">
              <span className="orders-empty-icon">
                <PackageOpen size={34} />
              </span>
              <span className="orders-empty-eyebrow">Nothing here yet</span>
              <h2>Your rental history starts here</h2>
              <p>
                Once you place a demo order, its items, dates, and price
                breakdown will be available on this page.
              </p>
              <Link to="/" className="orders-primary-button">
                Browse rentals
                <ArrowRight size={17} />
              </Link>
              <small>Orders are stored locally on this device for this demo.</small>
            </section>
          ) : (
            <>
              <section className="orders-filters" aria-label="Filter orders">
                <label>
                  Search by reference or product
                  <input
                    type="search"
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="e.g. LY- or Canon"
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
                        {STATUS_LABELS[status] || 'Demo order saved'}
                      </option>
                    ))}
                  </select>
                </label>
              </section>

              {visibleOrders.length > 0 ? (
            <div className="orders-list">
              {visibleOrders.map((order) => {
                const totals = order.totals;

                return (
                  <article className="order-card" key={`${order.userEmail}-${order.id}`}>
                    <header className="order-card-header">
                      <div className="order-card-id">
                        <span>Order reference</span>
                        <h2>
                          <Link to={`/orders/${encodeURIComponent(order.id)}`}>
                            {order.id}
                          </Link>
                        </h2>
                      </div>
                      <div className="order-card-meta">
                        <span className="order-status">
                          {STATUS_LABELS[order.status] || 'Demo order saved'}
                        </span>
                        <span className="order-date">
                          <CalendarDays size={15} />
                          {formatOrderDate(order.createdAt)}
                        </span>
                      </div>
                    </header>

                    <div className="order-card-body">
                      <section className="order-items" aria-label="Rental items">
                        {order.items.map((item, index) => {
                          const days = item.rentalDurationDays || item.days;
                          return (
                            <div
                              className="order-item"
                              key={`${item.id}-${index}`}
                            >
                              {item.image ? (
                                <img src={item.image} alt="" loading="lazy" />
                              ) : (
                                <span className="order-item-image-fallback">
                                  <PackageOpen size={22} />
                                </span>
                              )}
                              <div className="order-item-main">
                                <h3>{item.name || 'Rental item'}</h3>
                                <p>
                                  {item.quantity} {item.quantity === 1 ? 'unit' : 'units'}
                                  {' · '}
                                  {days} {days === 1 ? 'day' : 'days'}
                                </p>
                                <p>
                                  {formatRentalDate(item.startDate)} –{' '}
                                  {calculateRentalEndDate(item.startDate, days)}
                                </p>
                              </div>
                              <strong className="order-item-price">
                                {formatCurrency(calculateItemRental(item))}
                              </strong>
                            </div>
                          );
                        })}
                      </section>

                      <div className="order-info-grid">
                        <section className="order-info-block">
                          <h3>
                            <Truck size={16} />
                            Delivery address
                          </h3>
                          <p>
                            {order.address.fullName || order.address.name}
                            {order.address.phone && ` · ${order.address.phone}`}
                          </p>
                          <p>
                            {[
                              order.address.addressLine1,
                              order.address.addressLine2,
                              order.address.locality,
                              order.address.landmark,
                              order.address.city,
                              order.address.state,
                              order.address.pinCode,
                            ]
                              .filter(Boolean)
                              .join(', ')}
                          </p>
                        </section>

                        <section className="order-info-block">
                          <h3>
                            <ShieldCheck size={16} />
                            Payment selection
                          </h3>
                          <p>
                            {order.paymentMethod
                              ? PAYMENT_LABELS[order.paymentMethod] ||
                                order.paymentMethod
                              : 'Not specified'}
                          </p>
                          <p className="order-demo-disclaimer">
                            Prototype only — no payment was processed.
                          </p>
                        </section>
                      </div>

                      <section className="order-price-breakdown">
                        <h3>Price breakdown</h3>
                        <div>
                          <span>Rental charges</span>
                          <strong>{formatCurrency(totals.rentalSubtotal)}</strong>
                        </div>
                        {totals.discountAmount > 0 && (
                          <div className="order-discount-row">
                            <span>
                              Promo discount
                              {order.coupon?.code ? ` (${order.coupon.code})` : ''}
                            </span>
                            <strong>−{formatCurrency(totals.discountAmount)}</strong>
                          </div>
                        )}
                        <div>
                          <span>Bengaluru delivery</span>
                          <strong>
                            {totals.deliveryFee === 0
                              ? 'FREE'
                              : formatCurrency(totals.deliveryFee)}
                          </strong>
                        </div>
                        <div className="order-deposit-row">
                          <span>
                            Sample security deposit estimate
                            <small>No deposit is collected or refunded in this demo.</small>
                          </span>
                          <strong>
                            {formatCurrency(totals.totalSecurityDeposit)}
                          </strong>
                        </div>
                        <div className="order-total-row">
                          <span>Estimated total payable</span>
                          <strong>
                            {formatCurrency(totals.estimatedTotalPayable)}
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
                );
              })}
            </div>
              ) : (
                <section className="orders-filter-empty" role="status">
                  <h2>No orders match these filters</h2>
                  <p>Clear the search or status selection to view your saved demo orders.</p>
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
