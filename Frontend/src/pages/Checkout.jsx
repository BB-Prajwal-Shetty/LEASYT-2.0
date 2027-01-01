import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  CreditCard,
  MapPin,
  Phone,
  ShieldCheck,
  ShoppingBag,
  Smartphone,
  Truck,
  Wallet,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import {
  calculateRentalEndDate,
  formatRentalDate,
  MAX_RENTAL_DAYS,
  MAX_RENTAL_QUANTITY,
  toDateInputValue,
} from '../utils/cart';
import './Checkout.css';

const AUTH_TOKEN_KEY = 'leasyt_access_token';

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
  return `₹${parseMoney(amount).toLocaleString('en-IN')}`;
}

function normalizeText(value) {
  return typeof value === 'string' ? value.trim() : '';
}

function normalizePhone(value) {
  return normalizeText(value).replace(/[\s-]/g, '');
}

function addressFromSaved(savedAddress) {
  return {
    fullName: savedAddress?.full_name || '',
    phone: savedAddress?.phone || '',
    addressLine1: savedAddress?.address_line_1 || '',
    addressLine2: savedAddress?.address_line_2 || '',
    locality: savedAddress?.locality || '',
    landmark: savedAddress?.landmark || '',
    city: savedAddress?.city || 'Bengaluru',
    state: savedAddress?.state || 'Karnataka',
    pinCode: savedAddress?.postal_code || '',
  };
}

function emptyAddress(user) {
  return {
    fullName: user?.name || '',
    phone: user?.phone || '',
    addressLine1: '',
    addressLine2: '',
    locality: '',
    landmark: '',
    city: 'Bengaluru',
    state: 'Karnataka',
    pinCode: '',
  };
}

function matchesSavedAddress(formAddress, savedAddress) {
  if (!savedAddress) return false;
  return (
    normalizeText(formAddress.fullName) === normalizeText(savedAddress.full_name) &&
    normalizePhone(formAddress.phone) === normalizePhone(savedAddress.phone) &&
    normalizeText(formAddress.addressLine1) ===
      normalizeText(savedAddress.address_line_1) &&
    normalizeText(formAddress.addressLine2) ===
      normalizeText(savedAddress.address_line_2) &&
    normalizeText(formAddress.locality) === normalizeText(savedAddress.locality) &&
    normalizeText(formAddress.landmark) === normalizeText(savedAddress.landmark) &&
    normalizeText(formAddress.city || 'Bengaluru') ===
      normalizeText(savedAddress.city) &&
    normalizeText(formAddress.state || 'Karnataka') ===
      normalizeText(savedAddress.state) &&
    normalizeText(formAddress.pinCode) === normalizeText(savedAddress.postal_code)
  );
}

function buildAddressPayload(address, isDefault) {
  return {
    full_name: address.fullName.trim(),
    phone: address.phone.trim(),
    address_line_1: address.addressLine1.trim(),
    address_line_2: address.addressLine2.trim() || null,
    locality: address.locality.trim(),
    landmark: address.landmark.trim() || null,
    city: (address.city || 'Bengaluru').trim(),
    state: (address.state || 'Karnataka').trim(),
    postal_code: address.pinCode.trim(),
    is_default: Boolean(isDefault),
  };
}

function validateAddress(address) {
  const errors = {};

  if (address.fullName.trim().length < 2) {
    errors.fullName = 'Enter a recipient name with at least 2 characters.';
  }

  const normalizedPhone = normalizePhone(address.phone);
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

function isCartItemInvalid(item, today) {
  if (!item || !item.product?.id) return true;
  if (!item.rental_start_date || item.rental_start_date < today) return true;
  if (
    !Number.isInteger(item.rental_duration_days) ||
    item.rental_duration_days < 1 ||
    item.rental_duration_days > MAX_RENTAL_DAYS
  ) {
    return true;
  }
  if (
    !Number.isInteger(item.quantity) ||
    item.quantity < 1 ||
    item.quantity > MAX_RENTAL_QUANTITY
  ) {
    return true;
  }
  return false;
}

function Checkout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, loading: authLoading, logout } = useAuth();

  const [today] = useState(() => toDateInputValue(new Date()));
  const [cart, setCart] = useState(null);
  const [savedAddresses, setSavedAddresses] = useState([]);
  const [selectedAddressId, setSelectedAddressId] = useState('new');
  const [address, setAddress] = useState(() => emptyAddress(user));

  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [retryCount, setRetryCount] = useState(0);

  const [appliedCoupon, setAppliedCoupon] = useState(
    () => location.state?.appliedCoupon || null
  );
  const [couponNotice, setCouponNotice] = useState('');

  const [paymentMethod, setPaymentMethod] = useState('upi');
  const [errors, setErrors] = useState({});
  const [checkoutError, setCheckoutError] = useState('');
  const [idFileName, setIdFileName] = useState('');
  const [idFileError, setIdFileError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [placedOrder, setPlacedOrder] = useState(null);

  const submissionLock = useRef(false);
  const idFileInputRef = useRef(null);
  const isMountedRef = useRef(true);
  const controllersRef = useRef(new Set());
  const initialCouponCodeRef = useRef(location.state?.appliedCoupon?.code || null);

  useEffect(() => {
    isMountedRef.current = true;
    const controllers = controllersRef.current;
    return () => {
      isMountedRef.current = false;
      controllers.forEach((controller) => controller.abort());
      controllers.clear();
    };
  }, []);

  useEffect(() => {
    if (authLoading) {
      return undefined;
    }

    const token = readStoredToken();
    if (!user || !token) {
      navigate('/login', {
        replace: true,
        state: { from: location },
      });
      return undefined;
    }

    if (placedOrder) {
      setIsLoading(false);
      return undefined;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    let isActive = true;

    async function loadCheckoutData() {
      setIsLoading(true);
      setLoadError('');
      setCouponNotice('');

      try {
        const [cartData, addressData] = await Promise.all([
          apiRequest('/cart', { token, signal: controller.signal }),
          apiRequest('/addresses', { token, signal: controller.signal }),
        ]);

        if (!isActive || !isMountedRef.current || controller.signal.aborted) {
          return;
        }

        const resolvedCart =
          cartData && typeof cartData === 'object' ? cartData : { items: [] };
        const resolvedAddresses = Array.isArray(addressData)
          ? addressData
          : Array.isArray(addressData?.items)
            ? addressData.items
            : [];

        setCart(resolvedCart);
        setSavedAddresses(resolvedAddresses);

        if (resolvedAddresses.length > 0) {
          const defaultAddr =
            resolvedAddresses.find((item) => item.is_default) ||
            resolvedAddresses[0];
          setSelectedAddressId(defaultAddr.id);
          setAddress(addressFromSaved(defaultAddr));
        } else {
          setSelectedAddressId('new');
          setAddress(emptyAddress(user));
        }

        const couponCodeToValidate = initialCouponCodeRef.current;
        if (
          couponCodeToValidate &&
          Array.isArray(resolvedCart.items) &&
          resolvedCart.items.length > 0
        ) {
          try {
            const validatedCoupon = await apiRequest('/cart/coupon/validate', {
              method: 'POST',
              token,
              signal: controller.signal,
              body: { code: couponCodeToValidate },
            });

            if (
              !isActive ||
              !isMountedRef.current ||
              controller.signal.aborted
            ) {
              return;
            }

            setAppliedCoupon(validatedCoupon);
          } catch (couponErr) {
            if (
              !isActive ||
              !isMountedRef.current ||
              controller.signal.aborted ||
              couponErr?.name === 'AbortError'
            ) {
              return;
            }

            if (couponErr?.status === 401 || couponErr?.status === 403) {
              logout();
              navigate('/login', {
                replace: true,
                state: { from: location, sessionExpired: true },
              });
              return;
            }

            setAppliedCoupon(null);
            setCouponNotice(
              couponErr instanceof Error && couponErr.message
                ? `Promo code removed: ${couponErr.message}`
                : 'Previously applied promo code is no longer valid for this cart.'
            );
          }
        }
      } catch (err) {
        if (
          !isActive ||
          !isMountedRef.current ||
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

        setLoadError(
          err instanceof Error && err.message
            ? err.message
            : 'Unable to load checkout details right now.'
        );
      } finally {
        controllersRef.current.delete(controller);
        if (isActive && isMountedRef.current && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadCheckoutData();

    return () => {
      isActive = false;
      controller.abort();
      controllersRef.current.delete(controller);
    };
  }, [authLoading, user, retryCount, placedOrder, logout, navigate, location]);

  const handleSelectAddress = (nextId) => {
    setErrors({});
    setCheckoutError('');
    setSelectedAddressId(nextId);

    if (nextId === 'new') {
      setAddress(emptyAddress(user));
      return;
    }

    const matched = savedAddresses.find((item) => item.id === nextId);
    if (matched) {
      setAddress(addressFromSaved(matched));
    }
  };

  const handleAddressChange = (event) => {
    const { name, value } = event.target;
    setAddress((current) => {
      const updated = { ...current, [name]: value };
      if (selectedAddressId !== 'new') {
        const selectedSaved = savedAddresses.find(
          (item) => item.id === selectedAddressId
        );
        if (selectedSaved && !matchesSavedAddress(updated, selectedSaved)) {
          setSelectedAddressId('new');
        }
      }
      return updated;
    });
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

  const cartItems = Array.isArray(cart?.items) ? cart.items : [];
  const invalidCart = cartItems.some((item) => isCartItemInvalid(item, today));

  const handlePlaceOrder = async (event) => {
    event.preventDefault();
    if (submissionLock.current || isSubmitting) return;

    const validationErrors = validateAddress(address);
    setErrors(validationErrors);
    setCheckoutError('');

    if (Object.keys(validationErrors).length > 0) return;
    if (idFileError) {
      setCheckoutError(
        'Remove the invalid ID file or choose an accepted file type.'
      );
      return;
    }
    if (cartItems.length === 0) {
      setCheckoutError(
        'Your cart is empty. Add a listing before placing an order.'
      );
      return;
    }
    if (invalidCart) {
      setCheckoutError(
        'Return to your cart and correct the rental details before checkout.'
      );
      return;
    }

    const token = readStoredToken();
    if (!token || !user) {
      logout();
      navigate('/login', {
        replace: true,
        state: { from: location },
      });
      return;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    submissionLock.current = true;
    setIsSubmitting(true);

    try {
      let resolvedAddressId = null;

      if (selectedAddressId !== 'new') {
        const selectedSaved = savedAddresses.find(
          (item) => item.id === selectedAddressId
        );
        if (selectedSaved && matchesSavedAddress(address, selectedSaved)) {
          resolvedAddressId = selectedSaved.id;
        }
      }

      if (!resolvedAddressId) {
        const existingMatch = savedAddresses.find((item) =>
          matchesSavedAddress(address, item)
        );
        if (existingMatch) {
          resolvedAddressId = existingMatch.id;
          setSelectedAddressId(existingMatch.id);
        }
      }

      if (!resolvedAddressId) {
        const createdAddress = await apiRequest('/addresses', {
          method: 'POST',
          token,
          signal: controller.signal,
          body: buildAddressPayload(address, savedAddresses.length === 0),
        });

        if (!isMountedRef.current || controller.signal.aborted) {
          return;
        }

        resolvedAddressId = createdAddress.id;
        setSavedAddresses((prev) => [...prev, createdAddress]);
        setSelectedAddressId(createdAddress.id);
      }

      const orderPayload = {
        address_id: resolvedAddressId,
        payment_method: paymentMethod,
      };
      if (appliedCoupon?.code) {
        orderPayload.coupon_code = appliedCoupon.code;
      }

      const createdOrder = await apiRequest('/orders', {
        method: 'POST',
        token,
        signal: controller.signal,
        body: orderPayload,
      });

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      navigate(`/order-confirmation/${encodeURIComponent(createdOrder.id)}`, {
        replace: true,
        state: { order: createdOrder },
      });
    } catch (err) {
      if (
        !isMountedRef.current ||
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

      setCheckoutError(
        err instanceof Error && err.message
          ? err.message
          : 'Unable to place your order right now. Please try again.'
      );
    } finally {
      controllersRef.current.delete(controller);
      submissionLock.current = false;
      if (isMountedRef.current && !controller.signal.aborted) {
        setIsSubmitting(false);
      }
    }
  };

  const handleRetryLoad = () => {
    setRetryCount((count) => count + 1);
  };

  const totalItemCount =
    typeof cart?.item_count === 'number'
      ? cart.item_count
      : cartItems.reduce((sum, item) => sum + (item.quantity || 0), 0);
  const rentalSubtotal = parseMoney(cart?.rental_subtotal);
  const securityDepositTotal = parseMoney(cart?.security_deposit_total);
  const discountAmount = appliedCoupon
    ? parseMoney(appliedCoupon.discount_amount)
    : 0;
  const subtotalBeforeDelivery = appliedCoupon
    ? parseMoney(appliedCoupon.estimated_total)
    : parseMoney(cart?.estimated_total);

  return (
    <div className="checkout-page">
      <Header />
      <main className="checkout-main">
        <div className="checkout-container">
          {authLoading || isLoading ? (
            <section
              className="checkout-empty"
              role="status"
              aria-live="polite"
            >
              <span className="checkout-empty-icon">
                <ShoppingBag size={28} />
              </span>
              <h1>Loading checkout...</h1>
              <p>Fetching your rental cart and saved addresses.</p>
            </section>
          ) : loadError ? (
            <section className="checkout-empty" role="alert">
              <span className="checkout-empty-icon">
                <AlertCircle size={28} />
              </span>
              <h1>Unable to load checkout</h1>
              <p>{loadError}</p>
              <button
                type="button"
                className="checkout-primary-button"
                onClick={handleRetryLoad}
              >
                Retry
              </button>
            </section>
          ) : placedOrder ? (
            <section className="checkout-card" aria-live="polite">
              <div className="checkout-section-heading">
                <span className="checkout-section-icon">
                  <CheckCircle2 size={20} />
                </span>
                <div>
                  <p className="checkout-eyebrow">
                    Order reference: {placedOrder.order_reference}
                  </p>
                  <h1>Order placed</h1>
                  <p>
                    Status: <strong>{placedOrder.status}</strong> · Selected
                    payment method: <strong>{placedOrder.payment_method}</strong>{' '}
                    (prototype selection stored; no payment was processed).
                  </p>
                </div>
              </div>

              {placedOrder.address && (
                <div style={{ marginBottom: '20px' }}>
                  <h2>Delivery address</h2>
                  <p>
                    {placedOrder.address.recipient_name} ·{' '}
                    {placedOrder.address.phone}
                  </p>
                  <p>
                    {placedOrder.address.address_line_1}
                    {placedOrder.address.address_line_2
                      ? `, ${placedOrder.address.address_line_2}`
                      : ''}
                    , {placedOrder.address.locality}
                    {placedOrder.address.landmark
                      ? ` (${placedOrder.address.landmark})`
                      : ''}
                    , {placedOrder.address.city}, {placedOrder.address.state}{' '}
                    {placedOrder.address.postal_code}
                  </p>
                </div>
              )}

              <div className="checkout-items">
                {(placedOrder.items || []).map((item) => (
                  <article className="checkout-item" key={item.id}>
                    <div
                      style={{
                        width: 56,
                        height: 56,
                        borderRadius: 10,
                        display: 'grid',
                        placeItems: 'center',
                        backgroundColor: 'var(--color-grey-light, #f1f5f9)',
                        color: 'var(--color-text-light, #64748b)',
                        flexShrink: 0,
                      }}
                      aria-hidden="true"
                    >
                      <ShoppingBag size={22} />
                    </div>
                    <div className="checkout-item-details">
                      <h3>{item.product_name}</h3>
                      <p>
                        {item.quantity} {item.quantity === 1 ? 'unit' : 'units'} ·{' '}
                        {item.rental_duration_days}{' '}
                        {item.rental_duration_days === 1 ? 'day' : 'days'}
                      </p>
                      <p>
                        {formatCurrency(item.daily_rental_price)} / day · Demo
                        deposit {formatCurrency(item.security_deposit)} / unit
                      </p>
                      <p>
                        {formatRentalDate(item.rental_start_date)} –{' '}
                        {formatRentalDate(item.rental_end_date)}
                      </p>
                      <strong>{formatCurrency(item.rental_subtotal)}</strong>
                    </div>
                  </article>
                ))}
              </div>

              <div className="checkout-totals">
                <div>
                  <span>Rental charges</span>
                  <strong>{formatCurrency(placedOrder.rental_subtotal)}</strong>
                </div>
                {parseMoney(placedOrder.discount_amount) > 0 && (
                  <div className="checkout-discount-row">
                    <span>
                      Promo discount
                      {placedOrder.coupon_code_snapshot
                        ? ` (${placedOrder.coupon_code_snapshot})`
                        : ''}
                    </span>
                    <strong>
                      −{formatCurrency(placedOrder.discount_amount)}
                    </strong>
                  </div>
                )}
                <div>
                  <span>Bengaluru delivery</span>
                  <strong>
                    {parseMoney(placedOrder.delivery_fee) === 0
                      ? 'FREE'
                      : formatCurrency(placedOrder.delivery_fee)}
                  </strong>
                </div>
                <div className="checkout-deposit-row">
                  <span>
                    Security deposit (prototype estimate)
                    <small>No deposit was collected in this prototype.</small>
                  </span>
                  <strong>{formatCurrency(placedOrder.security_deposit)}</strong>
                </div>
                <div className="checkout-total">
                  <span>Backend order total</span>
                  <strong>{formatCurrency(placedOrder.estimated_total)}</strong>
                </div>
              </div>

              <div
                style={{
                  display: 'flex',
                  flexWrap: 'wrap',
                  gap: '12px',
                  marginTop: '20px',
                }}
              >
                <Link to="/my-orders" className="checkout-primary-button">
                  View My Orders
                </Link>
                <Link to="/" className="checkout-back-link">
                  Continue Shopping
                </Link>
              </div>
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

              <form
                className="checkout-layout"
                onSubmit={handlePlaceOrder}
                noValidate
              >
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

                    {savedAddresses.length > 0 && (
                      <div
                        className="checkout-fields"
                        style={{ marginBottom: '16px' }}
                      >
                        <label
                          className="checkout-field checkout-field--full"
                          htmlFor="checkout-saved-address"
                        >
                          <span>Saved delivery addresses</span>
                          <select
                            id="checkout-saved-address"
                            value={selectedAddressId}
                            onChange={(e) =>
                              handleSelectAddress(e.target.value)
                            }
                          >
                            {savedAddresses.map((saved) => (
                              <option key={saved.id} value={saved.id}>
                                {saved.full_name} — {saved.address_line_1},{' '}
                                {saved.locality} ({saved.postal_code})
                                {saved.is_default ? ' [Default]' : ''}
                              </option>
                            ))}
                            <option value="new">
                              + Enter a new delivery address
                            </option>
                          </select>
                        </label>
                      </div>
                    )}

                    <div className="checkout-fields">
                      <label
                        className="checkout-field"
                        htmlFor="checkout-full-name"
                      >
                        <span>
                          Full name <b>*</b>
                        </span>
                        <input
                          id="checkout-full-name"
                          name="fullName"
                          autoComplete="name"
                          value={address.fullName}
                          onChange={handleAddressChange}
                          aria-invalid={Boolean(errors.fullName)}
                          aria-describedby={
                            errors.fullName
                              ? 'checkout-full-name-error'
                              : undefined
                          }
                        />
                        {errors.fullName && (
                          <small id="checkout-full-name-error" role="alert">
                            {errors.fullName}
                          </small>
                        )}
                      </label>

                      <label
                        className="checkout-field"
                        htmlFor="checkout-email"
                      >
                        <span>Account email</span>
                        <input
                          id="checkout-email"
                          type="email"
                          value={user?.email || ''}
                          readOnly
                          aria-readonly="true"
                        />
                      </label>

                      <label
                        className="checkout-field"
                        htmlFor="checkout-phone"
                      >
                        <span>
                          Mobile number <b>*</b>
                        </span>
                        <input
                          id="checkout-phone"
                          name="phone"
                          type="tel"
                          autoComplete="tel"
                          placeholder="+91 98765 43210"
                          value={address.phone}
                          onChange={handleAddressChange}
                          aria-invalid={Boolean(errors.phone)}
                          aria-describedby={
                            errors.phone ? 'checkout-phone-error' : undefined
                          }
                        />
                        {errors.phone && (
                          <small id="checkout-phone-error" role="alert">
                            {errors.phone}
                          </small>
                        )}
                      </label>

                      <label
                        className="checkout-field checkout-field--full"
                        htmlFor="checkout-address-line-1"
                      >
                        <span>
                          House, flat, building <b>*</b>
                        </span>
                        <input
                          id="checkout-address-line-1"
                          name="addressLine1"
                          autoComplete="address-line1"
                          value={address.addressLine1}
                          onChange={handleAddressChange}
                          aria-invalid={Boolean(errors.addressLine1)}
                          aria-describedby={
                            errors.addressLine1
                              ? 'checkout-address-line-1-error'
                              : undefined
                          }
                        />
                        {errors.addressLine1 && (
                          <small
                            id="checkout-address-line-1-error"
                            role="alert"
                          >
                            {errors.addressLine1}
                          </small>
                        )}
                      </label>

                      <label
                        className="checkout-field checkout-field--full"
                        htmlFor="checkout-address-line-2"
                      >
                        <span>Street (optional)</span>
                        <input
                          id="checkout-address-line-2"
                          name="addressLine2"
                          autoComplete="address-line2"
                          value={address.addressLine2}
                          onChange={handleAddressChange}
                        />
                      </label>

                      <label
                        className="checkout-field"
                        htmlFor="checkout-locality"
                      >
                        <span>
                          Area / locality <b>*</b>
                        </span>
                        <input
                          id="checkout-locality"
                          name="locality"
                          autoComplete="address-level3"
                          value={address.locality}
                          onChange={handleAddressChange}
                          aria-invalid={Boolean(errors.locality)}
                          aria-describedby={
                            errors.locality
                              ? 'checkout-locality-error'
                              : undefined
                          }
                        />
                        {errors.locality && (
                          <small id="checkout-locality-error" role="alert">
                            {errors.locality}
                          </small>
                        )}
                      </label>

                      <label
                        className="checkout-field"
                        htmlFor="checkout-landmark"
                      >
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
                        <input
                          id="checkout-city"
                          value={address.city || 'Bengaluru'}
                          readOnly
                        />
                      </label>

                      <label
                        className="checkout-field"
                        htmlFor="checkout-state"
                      >
                        <span>State</span>
                        <input
                          id="checkout-state"
                          value={address.state || 'Karnataka'}
                          readOnly
                        />
                      </label>

                      <label
                        className="checkout-field"
                        htmlFor="checkout-pin-code"
                      >
                        <span>
                          PIN code <b>*</b>
                        </span>
                        <input
                          id="checkout-pin-code"
                          name="pinCode"
                          inputMode="numeric"
                          autoComplete="postal-code"
                          maxLength={6}
                          value={address.pinCode}
                          onChange={handleAddressChange}
                          aria-invalid={Boolean(errors.pinCode)}
                          aria-describedby={
                            errors.pinCode
                              ? 'checkout-pin-code-error'
                              : undefined
                          }
                        />
                        {errors.pinCode && (
                          <small id="checkout-pin-code-error" role="alert">
                            {errors.pinCode}
                          </small>
                        )}
                        <small className="checkout-field-hint">
                          Demo validation accepts Bengaluru-area PIN prefixes
                          560 and 562; delivery availability is not checked.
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
                          No identity document is required for this prototype
                          checkout.
                        </p>
                      </div>
                    </div>
                    <label
                      className="checkout-field checkout-id-upload"
                      htmlFor="checkout-id-file"
                    >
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
                      Privacy: this file is never uploaded, saved with your
                      order, or stored in browser storage. It is cleared when
                      you leave checkout. Avoid selecting real identity
                      documents in this demo.
                    </p>
                  </section>

                  <section className="checkout-card">
                    <div className="checkout-section-heading">
                      <span className="checkout-section-icon">
                        <CreditCard size={18} />
                      </span>
                      <div>
                        <h2>Payment method</h2>
                        <p>
                          Choose an option for this prototype order. No payment
                          will be taken.
                        </p>
                      </div>
                    </div>

                    <div className="checkout-payment-options">
                      {PAYMENT_OPTIONS.map((option) => {
                        const PaymentIcon = option.icon;
                        return (
                          <label
                            key={option.id}
                            className={`checkout-payment-option ${
                              paymentMethod === option.id ? 'is-selected' : ''
                            }`}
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

                <aside
                  className="checkout-summary-column"
                  aria-label="Order summary"
                >
                  <section className="checkout-card checkout-summary-card">
                    <div className="checkout-summary-heading">
                      <h2>Order summary</h2>
                      <span>
                        {totalItemCount}{' '}
                        {totalItemCount === 1 ? 'unit' : 'units'}
                      </span>
                    </div>

                    {couponNotice && (
                      <p className="checkout-error-banner" role="status">
                        {couponNotice}
                      </p>
                    )}

                    <div className="checkout-items">
                      {cartItems.map((item) => {
                        const product = item.product || {};
                        return (
                          <article className="checkout-item" key={item.id}>
                            <div
                              style={{
                                width: 56,
                                height: 56,
                                borderRadius: 10,
                                display: 'grid',
                                placeItems: 'center',
                                backgroundColor:
                                  'var(--color-grey-light, #f1f5f9)',
                                color: 'var(--color-text-light, #64748b)',
                                flexShrink: 0,
                              }}
                              aria-hidden="true"
                            >
                              <ShoppingBag size={22} />
                            </div>
                            <div className="checkout-item-details">
                              <h3>{product.name || 'Rental item'}</h3>
                              <p>
                                {item.quantity}{' '}
                                {item.quantity === 1 ? 'unit' : 'units'} ·{' '}
                                {item.rental_duration_days}{' '}
                                {item.rental_duration_days === 1
                                  ? 'day'
                                  : 'days'}
                              </p>
                              <p>
                                {formatCurrency(product.daily_rental_price)} /
                                day · Demo deposit{' '}
                                {formatCurrency(product.security_deposit)} /
                                unit
                              </p>
                              <p>
                                {formatRentalDate(item.rental_start_date)} –{' '}
                                {calculateRentalEndDate(
                                  item.rental_start_date,
                                  item.rental_duration_days
                                )}
                              </p>
                              <strong>
                                {formatCurrency(item.rental_subtotal)}
                              </strong>
                            </div>
                          </article>
                        );
                      })}
                    </div>

                    <div className="checkout-totals">
                      <div>
                        <span>Rental charges</span>
                        <strong>{formatCurrency(rentalSubtotal)}</strong>
                      </div>
                      {discountAmount > 0 && appliedCoupon && (
                        <div className="checkout-discount-row">
                          <span>Promo discount ({appliedCoupon.code})</span>
                          <strong>−{formatCurrency(discountAmount)}</strong>
                        </div>
                      )}
                      <div>
                        <span>Bengaluru delivery</span>
                        <strong>Calculated at order placement</strong>
                      </div>
                      <div className="checkout-deposit-row">
                        <span>
                          Security deposit estimate
                          <small>
                            No deposit is collected or refunded in this
                            prototype.
                          </small>
                        </span>
                        <strong>{formatCurrency(securityDepositTotal)}</strong>
                      </div>
                      <div className="checkout-total">
                        <span>Subtotal before delivery</span>
                        <strong>
                          {formatCurrency(subtotalBeforeDelivery)}
                        </strong>
                      </div>
                    </div>

                    <p className="checkout-prototype-note">
                      <ShieldCheck size={16} />
                      Prototype checkout only. No payment is processed.
                    </p>

                    {checkoutError && (
                      <p className="checkout-error-banner" role="alert">
                        {checkoutError}
                      </p>
                    )}
                    {invalidCart && (
                      <p className="checkout-error-banner" role="alert">
                        Rental details are invalid. Return to your cart to
                        correct them.
                      </p>
                    )}

                    <button
                      type="submit"
                      className="checkout-primary-button"
                      disabled={
                        isSubmitting || invalidCart || Boolean(idFileError)
                      }
                    >
                      {isSubmitting ? 'Placing order…' : 'Place order'}
                    </button>
                    <p className="checkout-terms-note">
                      Final delivery fee and order totals are confirmed by the
                      server upon order placement. No live payment is processed.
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