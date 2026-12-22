import { useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  CreditCard,
  MapPin,
  ShieldCheck,
  Truck,
  Wallet,
  Phone,
  Smartphone,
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
  getRentalItemError,
  readCart,
  writeCart,
} from '../utils/cart';
import { createDemoOrderReference, saveOrder } from '../utils/orders';
import './Checkout.css';

const PAYMENT_OPTIONS = [
  {
    id: 'upi',
    label: 'UPI',
    description: 'Prototype selection only; no UPI request is sent.',
    icon: Wallet,
  },
  {
    id: 'card',
    label: 'Credit or debit card',
    description: 'Prototype selection only; never enter card details here.',
    icon: CreditCard,
  },
  {
    id: 'cash',
    label: 'Cash on delivery',
    description: 'Demo preference only; no delivery or cash collection is arranged.',
    icon: Truck,
  },
  {
    id: 'phonepe',
    label: 'PhonePe',
    description: 'Prototype selection only; no payment app is opened.',
    icon: Phone,
  },
  {
    id: 'google-pay',
    label: 'Google Pay',
    description: 'Prototype selection only; no payment app is opened.',
    icon: Smartphone,
  },
  {
    id: 'paytm',
    label: 'Paytm',
    description: 'Prototype selection only; no payment app is opened.',
    icon: Wallet,
  },
];

const MAX_ID_FILE_BYTES = 5 * 1024 * 1024;
const ACCEPTED_ID_EXTENSIONS = ['.pdf', '.jpg', '.jpeg', '.png'];
const ACCEPTED_ID_TYPES = ['application/pdf', 'image/jpeg', 'image/png'];

function formatCurrency(amount) {
  return `₹${amount.toLocaleString('en-IN')}`;
}

function validateAddress(address) {
  const errors = {};

  if (address.fullName.trim().length < 2) {
    errors.fullName = 'Enter a recipient name with at least 2 characters.';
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
  const navigate = useNavigate();
  const { user } = useAuth();
  const [cartItems] = useState(() => readCart([]));
  const [address, setAddress] = useState(() => ({
    fullName: user.name || '',
    phone: user.phone || '',
    addressLine1: '',
    addressLine2: '',
    locality: '',
    landmark: '',
    pinCode: '',
  }));
  const [paymentMethod, setPaymentMethod] = useState('upi');
  const [errors, setErrors] = useState({});
  const [checkoutError, setCheckoutError] = useState('');
  const [idFileName, setIdFileName] = useState('');
  const [idFileError, setIdFileError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const submissionLock = useRef(false);
  const idFileInputRef = useRef(null);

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

  const handleIdFileChange = (event) => {
    const file = event.target.files?.[0];
    setIdFileError('');
    setIdFileName('');
    if (!file) return;

    const extension = `.${file.name.split('.').pop()?.toLowerCase()}`;
    if (file.size > MAX_ID_FILE_BYTES) {
      setIdFileError('Choose an ID file smaller than 5 MB.');
      event.target.value = '';
      return;
    }
    if (
      !ACCEPTED_ID_EXTENSIONS.includes(extension) ||
      (file.type && !ACCEPTED_ID_TYPES.includes(file.type))
    ) {
      setIdFileError('Choose a PDF, JPG, or PNG file.');
      event.target.value = '';
      return;
    }

    setIdFileName(file.name);
  };

  const handleRemoveIdFile = () => {
    setIdFileError('');
    setIdFileName('');
    if (idFileInputRef.current) idFileInputRef.current.value = '';
  };

  const handlePlaceOrder = (event) => {
    event.preventDefault();
    if (submissionLock.current) return;

    const validationErrors = validateAddress(address);
    setErrors(validationErrors);
    setCheckoutError('');

    if (Object.keys(validationErrors).length > 0) return;
    if (idFileError) {
      setCheckoutError('Remove the invalid ID file or choose an accepted file type.');
      return;
    }
    if (cartItems.length === 0) {
      setCheckoutError('Your cart is empty. Add a listing before placing a demo order.');
      return;
    }
    if (cartItems.some((item) => getRentalItemError(item))) {
      setCheckoutError('Return to your cart and correct the rental details before checkout.');
      return;
    }

    const order = {
      id: createDemoOrderReference(),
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

    submissionLock.current = true;
    setIsSubmitting(true);
    let savedOrder;
    try {
      savedOrder = saveOrder(order, user?.email);
    } catch {
      submissionLock.current = false;
      setIsSubmitting(false);
      setCheckoutError(
        'We could not save the demo order on this device. Your cart has not been cleared; please try again.'
      );
      return;
    }

    let cartClearError = '';
    try {
      writeCart([]);
    } catch {
      cartClearError =
        'Your demo order was saved, but the cart could not be cleared on this device.';
    }
    navigate(`/order-confirmation/${savedOrder.id}`, {
      replace: true,
      state: cartClearError ? { cartClearError } : undefined,
    });
  };

  const invalidCart = cartItems.some((item) => getRentalItemError(item));

  return (
    <div className="checkout-page">
      <Header />
      <main className="checkout-main">
        <div className="checkout-container">
          {cartItems.length === 0 ? (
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

                      <label className="checkout-field" htmlFor="checkout-email">
                        <span>Account email</span>
                        <input
                          id="checkout-email"
                          type="email"
                          value={user.email}
                          readOnly
                          aria-readonly="true"
                        />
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
                        <small className="checkout-field-hint">
                          Demo validation accepts Bengaluru-area PIN prefixes 560 and 562;
                          delivery availability is not checked.
                        </small>
                      </label>
                    </div>
                  </section>

                  <section className="checkout-card">
                    <div className="checkout-section-heading">
                      <span className="checkout-section-icon">
                        <ShieldCheck size={18} />
                      </span>
                      <div>
                        <h2>Government ID (optional demo UI)</h2>
                        <p>
                          No identity document is required for this prototype checkout.
                        </p>
                      </div>
                    </div>
                    <label className="checkout-field checkout-id-upload" htmlFor="checkout-id-file">
                      <span>Choose a PDF, JPG, or PNG (maximum 5 MB)</span>
                      <input
                        ref={idFileInputRef}
                        id="checkout-id-file"
                        type="file"
                        accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                        onChange={handleIdFileChange}
                        aria-invalid={Boolean(idFileError)}
                        aria-describedby={
                          idFileError
                            ? 'checkout-id-error checkout-id-privacy'
                            : 'checkout-id-privacy'
                        }
                      />
                      {idFileName && (
                        <small className="checkout-file-name" role="status">
                          Selected for this page only: {idFileName}
                        </small>
                      )}
                      {idFileError && (
                        <small
                          id="checkout-id-error"
                          className="checkout-field-error"
                          role="alert"
                        >
                          {idFileError}
                        </small>
                      )}
                    </label>
                    {(idFileError || idFileName) && (
                      <button
                        type="button"
                        className="checkout-file-remove"
                        onClick={handleRemoveIdFile}
                      >
                        Remove selected file
                      </button>
                    )}
                    <p id="checkout-id-privacy" className="checkout-id-privacy">
                      Privacy: this file is never uploaded, saved with your order,
                      or stored in browser storage. It is cleared when you leave
                      checkout. Avoid selecting real identity documents in this demo.
                    </p>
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
                              {formatCurrency(item.dailyPrice)} / day · Sample
                              deposit {formatCurrency(item.deposit)} / unit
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
                          Sample security deposit estimate
                          <small>No deposit is collected or refunded in this demo.</small>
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
                    {invalidCart && (
                      <p className="checkout-error-banner" role="alert">
                        Rental details are invalid. Return to your cart to correct them.
                      </p>
                    )}

                    <button
                      type="submit"
                      className="checkout-primary-button"
                      disabled={isSubmitting || invalidCart || Boolean(idFileError)}
                    >
                      {isSubmitting ? 'Saving demo order…' : 'Place demo order'}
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
