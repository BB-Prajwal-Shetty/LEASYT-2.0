import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ShoppingBag,
  Trash2,
  Plus,
  Minus,
  Calendar,
  ShieldCheck,
  Sparkles,
  Tag,
  Truck,
  ArrowRight,
  ArrowLeft,
  CheckCircle2,
  AlertCircle,
  Info,
  MapPin,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import {
  calculateCouponDiscount,
  calculateCartTotals,
  calculateItemDeposit,
  calculateItemRental,
  calculateRentalEndDate,
  DELIVERY_FEE_STANDARD,
  FREE_DELIVERY_THRESHOLD,
  formatRentalDate,
  getRentalItemError,
  readCart,
  toDateInputValue,
  writeCart,
} from '../utils/cart';
import './Cart.css';

const SAMPLE_COUPONS = {
  LEASYT10: {
    code: 'LEASYT10',
    type: 'percent',
    value: 10,
    label: '10% off rental charges',
  },
  BLR150: {
    code: 'BLR150',
    type: 'flat',
    value: 150,
    label: '₹150 off rental charges',
  },
};

function formatCurrency(amount) {
  return `₹${amount.toLocaleString('en-IN')}`;
}

function Cart() {
  const navigate = useNavigate();
  const [today] = useState(() => toDateInputValue(new Date()));
  const [cartItems, setCartItems] = useState(() => readCart([]));
  const [dateErrors, setDateErrors] = useState({});
  const [couponInput, setCouponInput] = useState('');
  const [appliedCoupon, setAppliedCoupon] = useState(null);
  const [couponError, setCouponError] = useState('');

  useEffect(() => {
    writeCart(cartItems);
  }, [cartItems]);

  const handleQuantityChange = (cartEntryId, delta) => {
    setCartItems((prev) =>
      prev.map((item) => {
        if (item.cartEntryId !== cartEntryId) return item;
        const nextQty = Math.min(10, Math.max(1, item.quantity + delta));
        return { ...item, quantity: nextQty };
      })
    );
  };

  const handleDurationChange = (cartEntryId, delta) => {
    setCartItems((prev) =>
      prev.map((item) => {
        if (item.cartEntryId !== cartEntryId) return item;
        const nextDays = Math.min(30, Math.max(1, item.days + delta));
        return { ...item, days: nextDays };
      })
    );
  };

  const handleStartDateChange = (cartEntryId, newDate) => {
    const item = cartItems.find((cartItem) => cartItem.cartEntryId === cartEntryId);
    const error = getRentalItemError(
      item ? { ...item, startDate: newDate } : null,
      today
    );
    if (error) {
      setDateErrors((previous) => ({ ...previous, [cartEntryId]: error }));
      return;
    }

    setCartItems((prev) =>
      prev.map((item) =>
        item.cartEntryId === cartEntryId ? { ...item, startDate: newDate } : item
      )
    );
    setDateErrors((previous) => ({ ...previous, [cartEntryId]: '' }));
  };

  const handleRemoveItem = (cartEntryId) => {
    setCartItems((prev) =>
      prev.filter((item) => item.cartEntryId !== cartEntryId)
    );
    setDateErrors((previous) => {
      const next = { ...previous };
      delete next[cartEntryId];
      return next;
    });
  };

  const handleClearCart = () => {
    setCartItems([]);
    setDateErrors({});
    setAppliedCoupon(null);
    setCouponInput('');
    setCouponError('');
  };

  const handleApplyCoupon = (e) => {
    e.preventDefault();
    const normalized = couponInput.trim().toUpperCase();

    if (!normalized) {
      setCouponError('Please enter a promo code.');
      return;
    }

    const matchedCoupon = SAMPLE_COUPONS[normalized];
    if (!matchedCoupon) {
      setCouponError('Invalid code. Try LEASYT10 or BLR150.');
      return;
    }

    setAppliedCoupon(matchedCoupon);
    setCouponError('');
    setCouponInput('');
  };

  const handleRemoveCoupon = () => {
    setAppliedCoupon(null);
    setCouponError('');
  };

  const handleCheckout = () => {
    navigate('/checkout', { state: { appliedCoupon } });
  };

  const { rentalSubtotal, totalSecurityDeposit, totalItemCount } =
    calculateCartTotals(cartItems);

  const discountAmount = calculateCouponDiscount(rentalSubtotal, appliedCoupon);

  const {
    deliveryFee,
    estimatedTotalPayable,
  } = calculateCartTotals(cartItems, discountAmount);
  const invalidCartItems = cartItems.filter(
    (item) => getRentalItemError(item, today)
  );

  return (
    <div className="cart-page-shell">
      <Header />

      <main className="cart-main">
        <div className="cart-container">
          <div className="cart-top-bar">
            <div className="cart-heading-block">
              <div className="cart-eyebrow">
                <MapPin size={14} aria-hidden="true" />
                <span>Bengaluru Rental Bag</span>
              </div>
              <h1 className="cart-title">Your Rental Cart</h1>
              <p className="cart-subtitle">
                Review sample rental dates, adjust durations, and preview
                estimated costs before checkout.
              </p>
            </div>

            <nav className="cart-progress" aria-label="Checkout progress">
              <div className="cart-progress-step cart-progress-step--active">
                <span className="cart-progress-num">1</span>
                <span className="cart-progress-label">Rental Cart</span>
              </div>
              <span className="cart-progress-divider" aria-hidden="true" />
              <div className="cart-progress-step">
                <span className="cart-progress-num">2</span>
                <span className="cart-progress-label">Delivery details</span>
              </div>
              <span className="cart-progress-divider" aria-hidden="true" />
              <div className="cart-progress-step">
                <span className="cart-progress-num">3</span>
                <span className="cart-progress-label">Confirm</span>
              </div>
            </nav>
          </div>

          {cartItems.length === 0 ? (
            <section className="cart-empty-state" aria-label="Empty cart">
              <div className="cart-empty-icon-wrap">
                <ShoppingBag size={42} aria-hidden="true" />
              </div>
              <h2 className="cart-empty-title">Your rental cart is empty</h2>
              <p className="cart-empty-text">
                Explore sample books, costumes, jewellery, gadgets, and
                accessories in the demo catalogue.
              </p>
              <div className="cart-empty-actions">
                <Link to="/" className="cart-browse-btn">
                  <span>Browse Products</span>
                  <ArrowRight size={18} aria-hidden="true" />
                </Link>
              </div>
            </section>
          ) : (
            <div className="cart-layout">
              <div className="cart-items-column">
                <div className="cart-toolbar">
                  <div className="cart-toolbar-info">
                    <span className="cart-item-count-pill">
                      {cartItems.length} {cartItems.length === 1 ? 'item' : 'items'} ({totalItemCount}{' '}
                      {totalItemCount === 1 ? 'unit' : 'units'})
                    </span>
                    <Link to="/" className="cart-continue-link">
                      <ArrowLeft size={16} aria-hidden="true" />
                      <span>Continue Shopping</span>
                    </Link>
                  </div>

                  <button
                    type="button"
                    className="cart-clear-btn"
                    onClick={handleClearCart}
                  >
                    <Trash2 size={15} aria-hidden="true" />
                    <span>Clear Cart</span>
                  </button>
                </div>

                <div className="cart-items-list">
                  {cartItems.map((item) => {
                    const itemRentalTotal = calculateItemRental(item);
                    const itemDepositTotal = calculateItemDeposit(item);
                    const formattedStart = formatRentalDate(item.startDate);
                    const formattedEnd = calculateRentalEndDate(item.startDate, item.days);

                    return (
                      <article key={item.cartEntryId} className="cart-item-card">
                        <div className="cart-item-media">
                          <img
                            src={item.image}
                            alt={item.name}
                            className="cart-item-image"
                            loading="lazy"
                          />
                          <span className="cart-item-category-badge">{item.category}</span>
                        </div>

                        <div className="cart-item-body">
                          <div className="cart-item-header">
                            <div>
                              <h2 className="cart-item-name">{item.name}</h2>
                              <p className="cart-item-rate">
                                <strong>{formatCurrency(item.dailyPrice)}</strong> / day
                                <span className="cart-rate-dot" aria-hidden="true">
                                  •
                                </span>
                                <span>
                                  Sample deposit estimate: {formatCurrency(item.deposit)} / unit
                                </span>
                              </p>
                            </div>

                            <button
                              type="button"
                              className="cart-remove-btn"
                              onClick={() => handleRemoveItem(item.cartEntryId)}
                              aria-label={`Remove ${item.name} from cart`}
                            >
                              <Trash2 size={17} aria-hidden="true" />
                              <span>Remove</span>
                            </button>
                          </div>

                          <div className="cart-item-dates-bar">
                            <div className="cart-date-summary">
                              <Calendar size={16} aria-hidden="true" />
                              <span>
                                {formattedStart} — {formattedEnd}
                              </span>
                            </div>

                            <label className="cart-start-date-picker">
                              <span>Start:</span>
                              <input
                                type="date"
                                value={item.startDate}
                                min={today}
                                onChange={(e) =>
                                  handleStartDateChange(item.cartEntryId, e.target.value)
                                }
                                aria-label={`Rental start date for ${item.name}`}
                                aria-invalid={Boolean(
                                  dateErrors[item.cartEntryId] ||
                                    getRentalItemError(item, today)
                                )}
                                aria-describedby={
                                  dateErrors[item.cartEntryId] ||
                                  getRentalItemError(item, today)
                                    ? `cart-date-error-${item.cartEntryId}`
                                    : undefined
                                }
                              />
                            </label>
                          </div>
                          {(dateErrors[item.cartEntryId] ||
                            getRentalItemError(item, today)) && (
                            <p
                              id={`cart-date-error-${item.cartEntryId}`}
                              className="cart-validation-error"
                              role="alert"
                            >
                              {dateErrors[item.cartEntryId] ||
                                getRentalItemError(item, today)}
                            </p>
                          )}

                          <div className="cart-item-controls-row">
                            <div className="cart-control-group">
                              <span className="cart-control-label">Duration</span>
                              <div className="cart-stepper">
                                <button
                                  type="button"
                                  className="cart-stepper-btn"
                                  onClick={() => handleDurationChange(item.cartEntryId, -1)}
                                  disabled={item.days <= 1}
                                  aria-label={`Decrease rental days for ${item.name}`}
                                >
                                  <Minus size={15} />
                                </button>
                                <span className="cart-stepper-value">
                                  {item.days} {item.days === 1 ? 'day' : 'days'}
                                </span>
                                <button
                                  type="button"
                                  className="cart-stepper-btn"
                                  onClick={() => handleDurationChange(item.cartEntryId, 1)}
                                  disabled={item.days >= 30}
                                  aria-label={`Increase rental days for ${item.name}`}
                                >
                                  <Plus size={15} />
                                </button>
                              </div>
                            </div>

                            <div className="cart-control-group">
                              <span className="cart-control-label">Quantity</span>
                              <div className="cart-stepper">
                                <button
                                  type="button"
                                  className="cart-stepper-btn"
                                  onClick={() => handleQuantityChange(item.cartEntryId, -1)}
                                  disabled={item.quantity <= 1}
                                  aria-label={`Decrease quantity for ${item.name}`}
                                >
                                  <Minus size={15} />
                                </button>
                                <span className="cart-stepper-value">{item.quantity}</span>
                                <button
                                  type="button"
                                  className="cart-stepper-btn"
                                  onClick={() => handleQuantityChange(item.cartEntryId, 1)}
                                  disabled={item.quantity >= 10}
                                  aria-label={`Increase quantity for ${item.name}`}
                                >
                                  <Plus size={15} />
                                </button>
                              </div>
                            </div>

                            <div className="cart-item-pricing">
                              <span className="cart-item-pricing-label">
                                Rental charge ({formatCurrency(item.dailyPrice)} × {item.days}d ×{' '}
                                {item.quantity})
                              </span>
                              <strong className="cart-item-total">
                                {formatCurrency(itemRentalTotal)}
                              </strong>
                              <span className="cart-item-deposit-note">
                                + {formatCurrency(itemDepositTotal)} sample deposit
                              </span>
                            </div>
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>

                <div className="cart-info-grid">
                  <section className="cart-info-card" aria-label="Bengaluru delivery information">
                    <div className="cart-info-card-header">
                      <Truck size={20} aria-hidden="true" />
                      <h3>Delivery estimate (demo)</h3>
                    </div>
                    <p>
                      Delivery availability and return pickup are not connected
                      to a service in this demo.
                    </p>
                    <p className="cart-info-footnote">
                      A sample fee of {formatCurrency(DELIVERY_FEE_STANDARD)} is
                      shown, with a sample waiver threshold of{' '}
                      {formatCurrency(FREE_DELIVERY_THRESHOLD)}.
                    </p>
                  </section>

                  <section className="cart-info-card" aria-label="LEASYT rental trust guarantees">
                    <div className="cart-info-card-header">
                      <ShieldCheck size={20} aria-hidden="true" />
                      <h3>Why Rent with LEASYT</h3>
                    </div>
                    <ul className="cart-trust-list">
                      <li>
                        <CheckCircle2 size={15} aria-hidden="true" />
                        <span>Checkout does not submit a live booking</span>
                      </li>
                      <li>
                        <CheckCircle2 size={15} aria-hidden="true" />
                        <span>Rental charges are shown as a demo estimate</span>
                      </li>
                      <li>
                        <CheckCircle2 size={15} aria-hidden="true" />
                        <span>Deposit collection and refunds are not processed</span>
                      </li>
                    </ul>
                  </section>
                </div>
              </div>

              <aside className="cart-summary-column" aria-label="Order summary">
                <div className="cart-summary-card">
                  <div className="cart-summary-header">
                    <h2 className="cart-summary-title">Rental Summary</h2>
                    <span className="cart-summary-badge">
                      <Sparkles size={14} aria-hidden="true" />
                      <span>Pay per day</span>
                    </span>
                  </div>

                  <form className="cart-coupon-form" onSubmit={handleApplyCoupon} noValidate>
                    <label htmlFor="cart-coupon-input" className="cart-coupon-label">
                      Have a promo code?
                    </label>
                    <div className="cart-coupon-row">
                      <div className="cart-coupon-input-wrap">
                        <Tag size={16} aria-hidden="true" />
                        <input
                          id="cart-coupon-input"
                          type="text"
                          placeholder="Try LEASYT10 or BLR150"
                          value={couponInput}
                          onChange={(e) => {
                            setCouponInput(e.target.value);
                            if (couponError) setCouponError('');
                          }}
                        />
                      </div>
                      <button type="submit" className="cart-coupon-apply-btn">
                        Apply
                      </button>
                    </div>

                    {couponError && (
                      <p className="cart-coupon-error" role="alert">
                        <AlertCircle size={14} aria-hidden="true" />
                        <span>{couponError}</span>
                      </p>
                    )}

                    {appliedCoupon && (
                      <div className="cart-coupon-applied">
                        <div className="cart-coupon-applied-text">
                          <CheckCircle2 size={15} aria-hidden="true" />
                          <span>
                            <strong>{appliedCoupon.code}</strong> ({appliedCoupon.label})
                          </span>
                        </div>
                        <button
                          type="button"
                          className="cart-coupon-remove-btn"
                          onClick={handleRemoveCoupon}
                        >
                          Remove
                        </button>
                      </div>
                    )}
                  </form>

                  <div className="cart-summary-breakdown">
                    <div className="cart-summary-row">
                      <span>Rental subtotal</span>
                      <span>{formatCurrency(rentalSubtotal)}</span>
                    </div>

                    {discountAmount > 0 && (
                      <div className="cart-summary-row cart-summary-row--discount">
                        <span>Promo discount ({appliedCoupon.code})</span>
                        <span>−{formatCurrency(discountAmount)}</span>
                      </div>
                    )}

                    <div className="cart-summary-row">
                      <span>Sample delivery fee</span>
                      <span>
                        {deliveryFee === 0 ? (
                          <span className="cart-free-tag">FREE</span>
                        ) : (
                          formatCurrency(deliveryFee)
                        )}
                      </span>
                    </div>

                    <div className="cart-summary-divider" />

                    <div className="cart-summary-row cart-summary-row--deposit">
                      <div className="cart-deposit-label-group">
                        <span>Sample security deposit estimate</span>
                        <span className="cart-refundable-pill">Demo</span>
                      </div>
                      <span>{formatCurrency(totalSecurityDeposit)}</span>
                    </div>

                    <div className="cart-summary-divider" />

                    <div className="cart-summary-total-row">
                      <div>
                        <span className="cart-total-label">Estimated total payable</span>
                        <span className="cart-total-sublabel">
                          Includes a demo deposit estimate of{' '}
                          {formatCurrency(totalSecurityDeposit)}
                        </span>
                      </div>
                      <strong className="cart-total-amount">
                        {formatCurrency(estimatedTotalPayable)}
                      </strong>
                    </div>
                  </div>

                  {invalidCartItems.length > 0 && (
                    <p className="cart-validation-error" role="alert">
                      Correct the rental details marked above before checkout.
                    </p>
                  )}
                  <button
                    type="button"
                    className="cart-checkout-btn"
                    onClick={handleCheckout}
                    disabled={invalidCartItems.length > 0}
                  >
                    <span>Continue to Checkout</span>
                    <ArrowRight size={18} aria-hidden="true" />
                  </button>

                  <div className="cart-deposit-policy-note">
                    <Info size={15} aria-hidden="true" />
                    <p>
                      The displayed security deposit of{' '}
                      <strong>{formatCurrency(totalSecurityDeposit)}</strong>{' '}
                      is a demo estimate only. No deposit is collected or
                      refunded in this frontend.
                    </p>
                  </div>
                </div>
              </aside>
            </div>
          )}
        </div>
      </main>

      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default Cart;