import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  ArrowLeft,
  CheckCircle2,
  CreditCard,
  MapPin,
  ShieldCheck,
  Truck,
  Wallet,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { useAuth } from '../context/AuthContext';
import {
  calculateCouponDiscount,
  calculateCartTotals,
  calculateItemRental,
  calculateRentalEndDate,
  formatRentalDate,
  readCart,
  writeCart,
} from '../utils/cart';
import { saveOrder } from '../utils/orders';
import './Checkout.css';

const PAYMENT_OPTIONS = [
  {
    id: 'upi',
    label: 'UPI',
    description: 'Prototype option — no payment will be collected.',
    icon: Wallet,
  },
  {
    id: 'card',
    label: 'Credit or debit card',
    description: 'Prototype option — do not enter card details.',
    icon: CreditCard,
  },
  {
    id: 'cod',
    label: 'Cash on delivery',
    description: 'Selected for this demo order only.',
    icon: Truck,
  },
];

const INITIAL_ADDRESS = {
  fullName: '',
  phone: '',
  addressLine1: '',
  addressLine2: '',
  locality: '',
  landmark: '',
  pinCode: '',
};

function formatCurrency(amount) {
  return `₹${amount.toLocaleString('en-IN')}`;
}

function validateAddress(address) {
  const errors = {};

  if (!address.fullName.trim()) {
    errors.fullName = 'Enter the recipient name.';
  }

  const normalizedPhone = address.phone.trim().replace(/[\s-]/g, '');
  if (!normalizedPhone) {
    errors.phone = 'Enter a contact number.';
  } else if (!/^(?:\+91)?[6-9]\d{9}$/.test(normalizedPhone)) {
    errors.phone = 'Enter a valid Indian mobile number.';
  }

  if (!address.addressLine1.trim()) {
    errors.addressLine1 = 'Enter your house, flat, or building address.';
  }

  if (!address.locality.trim()) {
    errors.locality = 'Enter your area or locality.';
  }

  if (!/^(560|562)\d{3}$/.test(address.pinCode.trim())) {
    errors.pinCode = 'Enter a valid Bengaluru PIN code (560xxx or 562xxx).';
  }

  return errors;
}

function Checkout() {
  const location = useLocation();
  const { user } = useAuth();
  const [cartItems, setCartItems] = useState(() => readCart([]));
  const [address, setAddress] = useState(INITIAL_ADDRESS);
  const [paymentMethod, setPaymentMethod] = useState('upi');
  const [errors, setErrors] = useState({});
  const [checkoutError, setCheckoutError] = useState('');
  const [confirmation, setConfirmation] = useState(null);

  const appliedCoupon = location.state?.appliedCoupon || null;
  const baseTotals = calculateCartTotals(cartItems);
  const discountAmount = calculateCouponDiscount(
    baseTotals.rentalSubtotal,
    appliedCoupon
  );
  const totals = calculateCartTotals(cartItems, discountAmount);

  const handleAddressChange = (event) => {
    const { name, value } = event.target;
    setAddress((current) => ({ ...current, [name]: value }));
    setErrors((current) => ({ ...current, [name]: '' }));
    setCheckoutError('');
  };

  const handlePlaceOrder = (event) => {
    event.preventDefault();
    const validationErrors = validateAddress(address);
    setErrors(validationErrors);
    setCheckoutError('');

    if (Object.keys(validationErrors).length > 0) return;
    if (cartItems.length === 0) return;

    const order = {
      id: `LEASYT-${Date.now()}`,
      createdAt: new Date().toISOString(),
      status: 'demo-confirmed',
      address: { ...address, city: 'Bengaluru', state: 'Karnataka' },
      paymentMethod,
      items: cartItems.map((item) => ({
        ...item,
        rentalDurationDays: item.days,
      })),
      totals: { ...totals, discountAmount },
      coupon: appliedCoupon,
    };

    let savedOrder;
    try {
      savedOrder = saveOrder(order, user?.email);
    } catch {
      setCheckoutError(
        'We could not save the demo order on this device. Your cart has not been cleared; please try again.'
      );
      return;
    }

    setConfirmation(savedOrder);
    try {
      writeCart([]);
      setCartItems([]);
    } catch {
      setCheckoutError(
        'Your demo order was saved, but we could not clear the cart on this device.'
      );
    }
  };

  const selectedPaymentLabel =
    PAYMENT_OPTIONS.find((option) => option.id === confirmation?.paymentMethod)
      ?.label || '';

  return (
    <div className="checkout-page">
      <Header />
      <main className="checkout-main">
        <div className="checkout-container">
          {confirmation ? (
            <section className="checkout-confirmation" role="status">
              <span className="checkout-confirmation-icon">
                <CheckCircle2 size={32} />
              </span>
              <p className="checkout-eyebrow">Demo order confirmed</p>
              <h1>Thanks, {confirmation.address.fullName}!</h1>
              <p className="checkout-confirmation-copy">
                Your LEASYT prototype order has been placed. No payment was
                processed.
              </p>
              <div className="checkout-confirmation-details">
                <div>
                  <span>Order reference</span>
                  <strong>{confirmation.id}</strong>
                </div>
                <div>
                  <span>Payment selection</span>
                  <strong>{selectedPaymentLabel}</strong>
                </div>
                <div>
                  <span>Delivery address</span>
                  <strong>
                    {confirmation.address.addressLine1},{' '}
                    {confirmation.address.locality}, Bengaluru{' '}
                    {confirmation.address.pinCode}
                  </strong>
                </div>
                <div>
                  <span>Estimated total</span>
                  <strong>
                    {formatCurrency(confirmation.totals.estimatedTotalPayable)}
                  </strong>
                </div>
              </div>
              <p className="checkout-demo-note">
                This confirmation is for frontend demonstration only. Booking,
                delivery, and payment are not submitted to a service.
              </p>
              {checkoutError && (
                <p className="checkout-error-banner" role="alert">
                  {checkoutError}
                </p>
              )}
              <Link to="/" className="checkout-primary-button">
                Continue Shopping
              </Link>
            </section>
          ) : cartItems.length === 0 ? (
            <section className="checkout-empty">
              <span className="checkout-empty-icon">
                <MapPin size={28} />
              </span>
              <h1>Your cart is empty</h1>
              <p>Add a rental to your cart before continuing to checkout.</p>
              <Link to="/" className="checkout-primary-button">
                Continue Shopping
              </Link>
            </section>
          ) : (
            <>
              <header className="checkout-header">
                <div>
                  <p className="checkout-eyebrow">
                    <MapPin size={14} />
                    Bengaluru delivery
                  </p>
                  <h1>Checkout</h1>
                  <p>Confirm your delivery details and review your rental.</p>
                </div>
                <Link to="/cart" className="checkout-back-link">
                  <ArrowLeft size={16} />
                  Back to cart
                </Link>
              </header>

              <form className="checkout-layout" onSubmit={handlePlaceOrder} noValidate>
                <div className="checkout-form-column">
                  <section className="checkout-card">
                    <div className="checkout-section-heading">
                      <span className="checkout-section-icon">
                        <MapPin size={18} />
                      </span>
                      <div>
                        <h2>Delivery address</h2>
                        <p>
                          This demo validates Bengaluru PIN codes but does not
                          check live delivery availability.
                        </p>
                      </div>
                    </div>

                    <div className="checkout-fields">
                      <label className="checkout-field" htmlFor="checkout-full-name">
                        <span>Full name <b>*</b></span>
                        <input
                          id="checkout-full-name"
                          name="fullName"
                          autoComplete="name"
                          value={address.fullName}
                          onChange={handleAddressChange}
                          aria-invalid={Boolean(errors.fullName)}
                          aria-describedby={errors.fullName ? 'checkout-full-name-error' : undefined}
                        />
                        {errors.fullName && (
                          <small id="checkout-full-name-error" role="alert">{errors.fullName}</small>
                        )}
                      </label>

                      <label className="checkout-field" htmlFor="checkout-phone">
                        <span>Mobile number <b>*</b></span>
                        <input
                          id="checkout-phone"
                          name="phone"
                          type="tel"
                          autoComplete="tel"
                          placeholder="+91 98765 43210"
                          value={address.phone}
                          onChange={handleAddressChange}
                          aria-invalid={Boolean(errors.phone)}
                          aria-describedby={errors.phone ? 'checkout-phone-error' : undefined}
                        />
                        {errors.phone && (
                          <small id="checkout-phone-error" role="alert">{errors.phone}</small>
                        )}
                      </label>

                      <label className="checkout-field checkout-field--full" htmlFor="checkout-address-line-1">
                        <span>House, flat, building <b>*</b></span>
                        <input
                          id="checkout-address-line-1"
                          name="addressLine1"
                          autoComplete="address-line1"
                          value={address.addressLine1}
                          onChange={handleAddressChange}
                          aria-invalid={Boolean(errors.addressLine1)}
                          aria-describedby={errors.addressLine1 ? 'checkout-address-line-1-error' : undefined}
                        />
                        {errors.addressLine1 && (
                          <small id="checkout-address-line-1-error" role="alert">{errors.addressLine1}</small>
                        )}
                      </label>

                      <label className="checkout-field checkout-field--full" htmlFor="checkout-address-line-2">
                        <span>Street (optional)</span>
                        <input
                          id="checkout-address-line-2"
                          name="addressLine2"
                          autoComplete="address-line2"
                          value={address.addressLine2}
                          onChange={handleAddressChange}
                        />
                      </label>

                      <label className="checkout-field" htmlFor="checkout-locality">
                        <span>Area / locality <b>*</b></span>
                        <input
                          id="checkout-locality"
                          name="locality"
                          autoComplete="address-level3"
                          value={address.locality}
                          onChange={handleAddressChange}
                          aria-invalid={Boolean(errors.locality)}
                          aria-describedby={errors.locality ? 'checkout-locality-error' : undefined}
                        />
                        {errors.locality && (
                          <small id="checkout-locality-error" role="alert">{errors.locality}</small>
                        )}
                      </label>

                      <label className="checkout-field" htmlFor="checkout-landmark">
                        <span>Landmark (optional)</span>
                        <input
                          id="checkout-landmark"
                          name="landmark"
                          value={address.landmark}
                          onChange={handleAddressChange}
                        />
                      </label>

                      <label className="checkout-field" htmlFor="checkout-city">
                        <span>City</span>
                        <input id="checkout-city" value="Bengaluru" readOnly />
                      </label>

                      <label className="checkout-field" htmlFor="checkout-state">
                        <span>State</span>
                        <input id="checkout-state" value="Karnataka" readOnly />
                      </label>

                      <label className="checkout-field" htmlFor="checkout-pin-code">
                        <span>PIN code <b>*</b></span>
                        <input
                          id="checkout-pin-code"
                          name="pinCode"
                          inputMode="numeric"
                          autoComplete="postal-code"
                          maxLength={6}
                          value={address.pinCode}
                          onChange={handleAddressChange}
                          aria-invalid={Boolean(errors.pinCode)}
                          aria-describedby={errors.pinCode ? 'checkout-pin-code-error' : undefined}
                        />
                        {errors.pinCode && (
                          <small id="checkout-pin-code-error" role="alert">{errors.pinCode}</small>
                        )}
                      </label>
                    </div>
                  </section>

                  <section className="checkout-card">
                    <div className="checkout-section-heading">
                      <span className="checkout-section-icon">
                        <CreditCard size={18} />
                      </span>
                      <div>
                        <h2>Payment method</h2>
                        <p>Choose an option for this demo order. No payment will be taken.</p>
                      </div>
                    </div>

                    <div className="checkout-payment-options">
                      {PAYMENT_OPTIONS.map((option) => {
                        const PaymentIcon = option.icon;
                        return (
                          <label
                            key={option.id}
                            className={`checkout-payment-option ${paymentMethod === option.id ? 'is-selected' : ''}`}
                          >
                            <input
                              type="radio"
                              name="paymentMethod"
                              value={option.id}
                              checked={paymentMethod === option.id}
                              onChange={() => setPaymentMethod(option.id)}
                            />
                            <span className="checkout-payment-icon">
                              <PaymentIcon size={20} />
                            </span>
                            <span className="checkout-payment-copy">
                              <strong>{option.label}</strong>
                              <small>{option.description}</small>
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  </section>
                </div>

                <aside className="checkout-summary-column" aria-label="Order summary">
                  <section className="checkout-card checkout-summary-card">
                    <div className="checkout-summary-heading">
                      <h2>Order summary</h2>
                      <span>{totals.totalItemCount} {totals.totalItemCount === 1 ? 'unit' : 'units'}</span>
                    </div>

                    <div className="checkout-items">
                      {cartItems.map((item, index) => (
                        <article className="checkout-item" key={`${item.id}-${index}`}>
                          <img src={item.image} alt="" />
                          <div className="checkout-item-details">
                            <h3>{item.name}</h3>
                            <p>
                              {item.quantity} {item.quantity === 1 ? 'unit' : 'units'} ·{' '}
                              {item.days} {item.days === 1 ? 'day' : 'days'}
                            </p>
                            <p>
                              {formatRentalDate(item.startDate)} –{' '}
                              {calculateRentalEndDate(item.startDate, item.days)}
                            </p>
                            <strong>
                              {formatCurrency(calculateItemRental(item))}
                            </strong>
                          </div>
                        </article>
                      ))}
                    </div>

                    <div className="checkout-totals">
                      <div>
                        <span>Rental charges</span>
                        <strong>{formatCurrency(totals.rentalSubtotal)}</strong>
                      </div>
                      {discountAmount > 0 && (
                        <div className="checkout-discount-row">
                          <span>Promo discount ({appliedCoupon.code})</span>
                          <strong>−{formatCurrency(discountAmount)}</strong>
                        </div>
                      )}
                      <div>
                        <span>Bengaluru delivery</span>
                        <strong>
                          {totals.deliveryFee === 0 ? 'FREE' : formatCurrency(totals.deliveryFee)}
                        </strong>
                      </div>
                      <div className="checkout-deposit-row">
                        <span>
                          Refundable security deposit
                          <small>Refunded after return inspection</small>
                        </span>
                        <strong>{formatCurrency(totals.totalSecurityDeposit)}</strong>
                      </div>
                      <div className="checkout-total">
                        <span>Estimated total payable</span>
                        <strong>{formatCurrency(totals.estimatedTotalPayable)}</strong>
                      </div>
                    </div>

                    <p className="checkout-prototype-note">
                      <ShieldCheck size={16} />
                      Prototype checkout only. No payment is processed.
                    </p>

                    {checkoutError && (
                      <p className="checkout-error-banner" role="alert">{checkoutError}</p>
                    )}

                    <button type="submit" className="checkout-primary-button">
                      Place demo order
                    </button>
                    <p className="checkout-terms-note">
                      By placing this demo order, you acknowledge that no booking
                      or payment request is sent.
                    </p>
                  </section>
                  <Link to="/cart" className="checkout-return-link">
                    <ArrowLeft size={15} />
                    Return to cart
                  </Link>
                </aside>
              </form>
            </>
          )}
        </div>
      </main>
      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default Checkout;
