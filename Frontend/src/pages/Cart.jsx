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
  RotateCcw,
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
  readCart,
  writeCart,
} from '../utils/cart';
import './Cart.css';

const INITIAL_CART_ITEMS = [
  {
    id: 'gad-sony-a7iv',
    name: 'Sony Alpha A7 IV Mirrorless Camera Kit',
    category: 'Gadgets',
    dailyPrice: 650,
    deposit: 2500,
    days: 4,
    quantity: 1,
    startDate: '2026-12-23',
    image:
      'https://images.unsplash.com/photo-1516035069371-29a1b244cc32?auto=format&fit=crop&w=800&q=80',
  },
  {
    id: 'cos-royal-sherwani',
    name: 'Ivory Embroidered Festive Sherwani Set',
    category: 'Costumes',
    dailyPrice: 420,
    deposit: 1200,
    days: 3,
    quantity: 1,
    startDate: '2026-12-24',
    image:
      'https://images.unsplash.com/photo-1594938298603-c8148c4dae35?auto=format&fit=crop&w=800&q=80',
  },
  {
    id: 'boo-design-bundle',
    name: 'Product Design & Architecture Hardcover Trio',
    category: 'Books',
    dailyPrice: 75,
    deposit: 300,
    days: 7,
    quantity: 2,
    startDate: '2026-12-22',
    image:
      'https://images.unsplash.com/photo-1512820790803-83ca734da794?auto=format&fit=crop&w=800&q=80',
  },
];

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
  const [cartItems, setCartItems] = useState(() => readCart(INITIAL_CART_ITEMS));
  const [couponInput, setCouponInput] = useState('');
  const [appliedCoupon, setAppliedCoupon] = useState(null);
  const [couponError, setCouponError] = useState('');

  useEffect(() => {
    writeCart(cartItems);
  }, [cartItems]);

  const handleQuantityChange = (id, delta) => {
    setCartItems((prev) =>
      prev.map((item) => {
        if (item.id !== id) return item;
        const nextQty = Math.min(10, Math.max(1, item.quantity + delta));
        return { ...item, quantity: nextQty };
      })
    );
  };

  const handleDurationChange = (id, delta) => {
    setCartItems((prev) =>
      prev.map((item) => {
        if (item.id !== id) return item;
        const nextDays = Math.min(30, Math.max(1, item.days + delta));
        return { ...item, days: nextDays };
      })
    );
  };

  const handleStartDateChange = (id, newDate) => {
    if (!newDate) return;
    setCartItems((prev) =>
      prev.map((item) => (item.id === id ? { ...item, startDate: newDate } : item))
    );
  };

  const handleRemoveItem = (id) => {
    setCartItems((prev) => prev.filter((item) => item.id !== id));
  };

  const handleClearCart = () => {
    setCartItems([]);
    setAppliedCoupon(null);
    setCouponInput('');
    setCouponError('');
  };

  const handleRestoreDemoCart = () => {
    setCartItems(INITIAL_CART_ITEMS);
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
                Review your rental dates, adjust durations, and check refundable deposits before booking.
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
                <span className="cart-progress-label">Delivery &amp; KYC</span>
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
                Explore curated books, festive costumes, jewellery, gadgets, and accessories available to rent across Bengaluru.
              </p>
              <div className="cart-empty-actions">
                <Link to="/" className="cart-browse-btn">
                  <span>Browse Products</span>
                  <ArrowRight size={18} aria-hidden="true" />
                </Link>
                <button
                  type="button"
                  className="cart-restore-btn"
                  onClick={handleRestoreDemoCart}
                >
                  <RotateCcw size={16} aria-hidden="true" />
                  <span>Load Sample Cart</span>
                </button>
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
                      <article key={item.id} className="cart-item-card">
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
                                  Refundable deposit: {formatCurrency(item.deposit)} / unit
                                </span>
                              </p>
                            </div>

                            <button
                              type="button"
                              className="cart-remove-btn"
                              onClick={() => handleRemoveItem(item.id)}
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
                                onChange={(e) =>
                                  handleStartDateChange(item.id, e.target.value)
                                }
                                aria-label={`Rental start date for ${item.name}`}
                              />
                            </label>
                          </div>

                          <div className="cart-item-controls-row">
                            <div className="cart-control-group">
                              <span className="cart-control-label">Duration</span>
                              <div className="cart-stepper">
                                <button
                                  type="button"
                                  className="cart-stepper-btn"
                                  onClick={() => handleDurationChange(item.id, -1)}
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
                                  onClick={() => handleDurationChange(item.id, 1)}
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
                                  onClick={() => handleQuantityChange(item.id, -1)}
                                  disabled={item.quantity <= 1}
                                  aria-label={`Decrease quantity for ${item.name}`}
                                >
                                  <Minus size={15} />
                                </button>
                                <span className="cart-stepper-value">{item.quantity}</span>
                                <button
                                  type="button"
                                  className="cart-stepper-btn"
                                  onClick={() => handleQuantityChange(item.id, 1)}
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
                                + {formatCurrency(itemDepositTotal)} refundable deposit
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
                      <h3>Bengaluru Doorstep Delivery &amp; Pickup</h3>
                    </div>
                    <p>
                      Standard doorstep delivery and return pickup across Bengaluru zones including Indiranagar, Koramangala, HSR Layout, Whitefield, and Jayanagar.
                    </p>
                    <p className="cart-info-footnote">
                      Delivery fee is {formatCurrency(DELIVERY_FEE_STANDARD)} per order, or free on rental subtotals of {formatCurrency(FREE_DELIVERY_THRESHOLD)} and above.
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
                        <span>Secure booking with verified Bengaluru handover</span>
                      </li>
                      <li>
                        <CheckCircle2 size={15} aria-hidden="true" />
                        <span>Transparent daily rental pricing with zero hidden fees</span>
                      </li>
                      <li>
                        <CheckCircle2 size={15} aria-hidden="true" />
                        <span>100% refundable security deposits after return inspection</span>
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
                      <span>Bengaluru delivery fee</span>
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
                        <span>Security deposit</span>
                        <span className="cart-refundable-pill">Refundable</span>
                      </div>
                      <span>{formatCurrency(totalSecurityDeposit)}</span>
                    </div>

                    <div className="cart-summary-divider" />

                    <div className="cart-summary-total-row">
                      <div>
                        <span className="cart-total-label">Estimated total payable</span>
                        <span className="cart-total-sublabel">
                          Includes {formatCurrency(totalSecurityDeposit)} refundable deposit
                        </span>
                      </div>
                      <strong className="cart-total-amount">
                        {formatCurrency(estimatedTotalPayable)}
                      </strong>
                    </div>
                  </div>

                  <button
                    type="button"
                    className="cart-checkout-btn"
                    onClick={handleCheckout}
                  >
                    <span>Continue to Checkout</span>
                    <ArrowRight size={18} aria-hidden="true" />
                  </button>

                  <div className="cart-deposit-policy-note">
                    <Info size={15} aria-hidden="true" />
                    <p>
                      Your security deposit of{' '}
                      <strong>{formatCurrency(totalSecurityDeposit)}</strong> is held separately from rental charges and is 100% refundable upon safe return, subject to the LEASYT rental and damage policy.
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