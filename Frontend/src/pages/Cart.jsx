import React, { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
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
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import {
  calculateRentalEndDate,
  DELIVERY_FEE_STANDARD,
  FREE_DELIVERY_THRESHOLD,
  formatRentalDate,
  MAX_RENTAL_DAYS,
  MAX_RENTAL_QUANTITY,
  toDateInputValue,
} from '../utils/cart';
import './Cart.css';

const AUTH_TOKEN_KEY = 'leasyt_access_token';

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

function isValidDateInput(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return false;
  }
  const timestamp = Date.parse(`${value}T00:00:00.000Z`);
  return (
    Number.isFinite(timestamp) &&
    new Date(timestamp).toISOString().slice(0, 10) === value
  );
}

function getStartDateValidationError(dateValue, today) {
  if (!isValidDateInput(dateValue)) {
    return 'Choose a valid rental start date.';
  }
  if (dateValue < today) {
    return 'Rental start dates cannot be in the past.';
  }
  return '';
}

function formatCouponBenefit(coupon) {
  if (!coupon) return '';
  const value = parseMoney(coupon.discount_value);
  if (coupon.discount_type === 'percentage') {
    return `${value}% off rental charges`;
  }
  return `${formatCurrency(value)} off rental charges`;
}

function Cart() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, loading: authLoading, logout } = useAuth();

  const [today] = useState(() => toDateInputValue(new Date()));
  const [cart, setCart] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [retryCount, setRetryCount] = useState(0);

  const [pendingItemIds, setPendingItemIds] = useState({});
  const [itemErrors, setItemErrors] = useState({});
  const [isClearingCart, setIsClearingCart] = useState(false);
  const [cartActionError, setCartActionError] = useState('');

  const [couponInput, setCouponInput] = useState('');
  const [appliedCoupon, setAppliedCoupon] = useState(null);
  const [couponError, setCouponError] = useState('');
  const [isValidatingCoupon, setIsValidatingCoupon] = useState(false);

  const isMountedRef = useRef(true);
  const controllersRef = useRef(new Set());
  const couponControllerRef = useRef(null);

  useEffect(() => {
    isMountedRef.current = true;
    const controllers = controllersRef.current;
    return () => {
      isMountedRef.current = false;
      controllers.forEach((controller) => controller.abort());
      controllers.clear();
    };
  }, []);

  const redirectToLogin = (sessionExpired = false) => {
    if (sessionExpired) {
      logout();
    }
    navigate('/login', {
      replace: true,
      state: {
        from: location,
        ...(sessionExpired ? { sessionExpired: true } : {}),
      },
    });
  };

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

    const controller = new AbortController();
    controllersRef.current.add(controller);
    let isActive = true;

    async function fetchCart() {
      setIsLoading(true);
      setLoadError('');

      try {
        const data = await apiRequest('/cart', {
          token,
          signal: controller.signal,
        });

        if (!isActive || !isMountedRef.current || controller.signal.aborted) {
          return;
        }

        setCart(data && typeof data === 'object' ? data : { items: [] });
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
            : 'Unable to load your rental cart right now.'
        );
      } finally {
        controllersRef.current.delete(controller);
        if (isActive && isMountedRef.current && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    fetchCart();

    return () => {
      isActive = false;
      controller.abort();
      controllersRef.current.delete(controller);
    };
  }, [authLoading, user, retryCount, logout, navigate, location]);

  const revalidateCouponCode = async (code, token) => {
    if (!code) {
      return;
    }

    couponControllerRef.current?.abort();

    setIsValidatingCoupon(false);
    const controller = new AbortController();
    couponControllerRef.current = controller;
    controllersRef.current.add(controller);

    setIsValidatingCoupon(true);
    setCouponError('');

    try {
      const response = await apiRequest('/cart/coupon/validate', {
        method: 'POST',
        token,
        signal: controller.signal,
        body: { code },
      });

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      setAppliedCoupon(response);
      setCouponError('');
    } catch (err) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        err?.name === 'AbortError'
      ) {
        return;
      }

      if (err?.status === 401 || err?.status === 403) {
        redirectToLogin(true);
        return;
      }

      setAppliedCoupon(null);
      setCouponError(
        err instanceof Error && err.message
          ? err.message
          : 'Previously applied coupon is no longer valid for this cart.'
      );
    } finally {
      controllersRef.current.delete(controller);
      if (couponControllerRef.current === controller) {
        couponControllerRef.current = null;
      }
      if (isMountedRef.current && !controller.signal.aborted) {
        setIsValidatingCoupon(false);
      }
    }
  };

  const syncCouponAfterCartMutation = async (nextCart, token) => {
    const previousCode = appliedCoupon?.code;
    couponControllerRef.current?.abort();

    setIsValidatingCoupon(false);
    setAppliedCoupon(null);

    if (!previousCode) {
      return;
    }

    if (!Array.isArray(nextCart?.items) || nextCart.items.length === 0) {
      setCouponError('');
      return;
    }

    await revalidateCouponCode(previousCode, token);
  };

  const setItemPending = (itemId, pending) => {
    setPendingItemIds((previous) => {
      if (pending) {
        return { ...previous, [itemId]: true };
      }
      const next = { ...previous };
      delete next[itemId];
      return next;
    });
  };

  const handleUpdateCartItem = async (itemId, payload) => {
    if (isClearingCart || pendingItemIds[itemId]) {
      return;
    }

    const token = readStoredToken();
    if (!token || !user) {
      redirectToLogin(false);
      return;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    setItemPending(itemId, true);
    setCartActionError('');
    setItemErrors((previous) => ({ ...previous, [itemId]: '' }));

    try {
      const updatedCart = await apiRequest(
        `/cart/items/${encodeURIComponent(itemId)}`,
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

      setCart(updatedCart);
      await syncCouponAfterCartMutation(updatedCart, token);
    } catch (err) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        err?.name === 'AbortError'
      ) {
        return;
      }

      if (err?.status === 401 || err?.status === 403) {
        redirectToLogin(true);
        return;
      }

      setItemErrors((previous) => ({
        ...previous,
        [itemId]:
          err instanceof Error && err.message
            ? err.message
            : 'Unable to update this cart item right now.',
      }));
    } finally {
      controllersRef.current.delete(controller);
      if (isMountedRef.current) {
        setItemPending(itemId, false);
      }
    }
  };

  const handleQuantityChange = (item, delta) => {
    const nextQty = Math.min(
      MAX_RENTAL_QUANTITY,
      Math.max(1, item.quantity + delta)
    );
    if (nextQty === item.quantity) {
      return;
    }
    handleUpdateCartItem(item.id, { quantity: nextQty });
  };

  const handleDurationChange = (item, delta) => {
    const nextDays = Math.min(
      MAX_RENTAL_DAYS,
      Math.max(1, item.rental_duration_days + delta)
    );
    if (nextDays === item.rental_duration_days) {
      return;
    }
    handleUpdateCartItem(item.id, { rental_duration_days: nextDays });
  };

  const handleStartDateChange = (item, newDate) => {
    const validationError = getStartDateValidationError(newDate, today);
    if (validationError) {
      setItemErrors((previous) => ({
        ...previous,
        [item.id]: validationError,
      }));
      return;
    }

    if (newDate === item.rental_start_date) {
      setItemErrors((previous) => ({ ...previous, [item.id]: '' }));
      return;
    }

    handleUpdateCartItem(item.id, { rental_start_date: newDate });
  };

  const handleRemoveItem = async (itemId) => {
    if (isClearingCart || pendingItemIds[itemId]) {
      return;
    }

    const token = readStoredToken();
    if (!token || !user) {
      redirectToLogin(false);
      return;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    setItemPending(itemId, true);
    setCartActionError('');
    setItemErrors((previous) => ({ ...previous, [itemId]: '' }));

    try {
      await apiRequest(`/cart/items/${encodeURIComponent(itemId)}`, {
        method: 'DELETE',
        token,
        signal: controller.signal,
      });

      const refreshedCart = await apiRequest('/cart', {
        token,
        signal: controller.signal,
      });

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      setCart(refreshedCart);
      setItemErrors((previous) => {
        const next = { ...previous };
        delete next[itemId];
        return next;
      });
      await syncCouponAfterCartMutation(refreshedCart, token);
    } catch (err) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        err?.name === 'AbortError'
      ) {
        return;
      }

      if (err?.status === 401 || err?.status === 403) {
        redirectToLogin(true);
        return;
      }

      setItemErrors((previous) => ({
        ...previous,
        [itemId]:
          err instanceof Error && err.message
            ? err.message
            : 'Unable to remove this item right now.',
      }));
    } finally {
      controllersRef.current.delete(controller);
      if (isMountedRef.current) {
        setItemPending(itemId, false);
      }
    }
  };

  const handleClearCart = async () => {
    const itemsToDelete = Array.isArray(cart?.items) ? cart.items : [];
    if (
      isClearingCart ||
      itemsToDelete.length === 0 ||
      Object.keys(pendingItemIds).length > 0
    ) {
      return;
    }

    const token = readStoredToken();
    if (!token || !user) {
      redirectToLogin(false);
      return;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    couponControllerRef.current?.abort();

    setIsValidatingCoupon(false);

    setIsClearingCart(true);
    setCartActionError('');
    setItemErrors({});
    setAppliedCoupon(null);
    setCouponInput('');
    setCouponError('');

    try {
      const results = await Promise.allSettled(
        itemsToDelete.map((item) =>
          apiRequest(`/cart/items/${encodeURIComponent(item.id)}`, {
            method: 'DELETE',
            token,
            signal: controller.signal,
          })
        )
      );

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      const rejected = results.filter((res) => res.status === 'rejected');
      const authFailure = rejected.find(
        (res) => res.reason?.status === 401 || res.reason?.status === 403
      );
      if (authFailure) {
        redirectToLogin(true);
        return;
      }

      try {
        const refreshedCart = await apiRequest('/cart', {
          token,
          signal: controller.signal,
        });

        if (!isMountedRef.current || controller.signal.aborted) {
          return;
        }

        setCart(refreshedCart);
      } catch (refreshErr) {
        if (
          !isMountedRef.current ||
          controller.signal.aborted ||
          refreshErr?.name === 'AbortError'
        ) {
          return;
        }

        if (refreshErr?.status === 401 || refreshErr?.status === 403) {
          redirectToLogin(true);
          return;
        }

        setLoadError(
          refreshErr instanceof Error && refreshErr.message
            ? refreshErr.message
            : 'Unable to refresh your cart.'
        );
      }

      if (rejected.length > 0) {
        const firstError = rejected[0].reason;
        setCartActionError(
          rejected.length === itemsToDelete.length
            ? firstError instanceof Error && firstError.message
              ? firstError.message
              : 'Unable to clear your cart right now.'
            : `${rejected.length} of ${itemsToDelete.length} items could not be removed. Please try again.`
        );
      }
    } finally {
      controllersRef.current.delete(controller);
      if (isMountedRef.current) {
        setIsClearingCart(false);
      }
    }
  };

  const handleApplyCoupon = async (e) => {
    e.preventDefault();
    if (isValidatingCoupon || isClearingCart) {
      return;
    }

    const normalized = couponInput.trim().toUpperCase();
    if (!normalized) {
      setCouponError('Please enter a promo code.');
      return;
    }

    const token = readStoredToken();
    if (!token || !user) {
      redirectToLogin(false);
      return;
    }

    couponControllerRef.current?.abort();

    setIsValidatingCoupon(false);
    const controller = new AbortController();
    couponControllerRef.current = controller;
    controllersRef.current.add(controller);

    setIsValidatingCoupon(true);
    setCouponError('');

    try {
      const response = await apiRequest('/cart/coupon/validate', {
        method: 'POST',
        token,
        signal: controller.signal,
        body: { code: normalized },
      });

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      setAppliedCoupon(response);
      setCouponError('');
      setCouponInput('');
    } catch (err) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        err?.name === 'AbortError'
      ) {
        return;
      }

      if (err?.status === 401 || err?.status === 403) {
        redirectToLogin(true);
        return;
      }

      setAppliedCoupon(null);
      setCouponError(
        err instanceof Error && err.message
          ? err.message
          : 'Unable to validate this promo code.'
      );
    } finally {
      controllersRef.current.delete(controller);
      if (couponControllerRef.current === controller) {
        couponControllerRef.current = null;
      }
      if (isMountedRef.current && !controller.signal.aborted) {
        setIsValidatingCoupon(false);
      }
    }
  };

  const handleRemoveCoupon = () => {
    couponControllerRef.current?.abort();

    setIsValidatingCoupon(false);
    setAppliedCoupon(null);
    setCouponError('');
  };

  const cartItems = Array.isArray(cart?.items) ? cart.items : [];
  const totalItemCount =
    typeof cart?.item_count === 'number'
      ? cart.item_count
      : cartItems.reduce((sum, item) => sum + (item.quantity || 0), 0);

  const rentalSubtotal = parseMoney(cart?.rental_subtotal);
  const totalSecurityDeposit = parseMoney(cart?.security_deposit_total);
  const discountAmount = appliedCoupon
    ? parseMoney(appliedCoupon.discount_amount)
    : 0;
  const discountedRentalSubtotal = appliedCoupon
    ? parseMoney(appliedCoupon.discounted_rental_subtotal)
    : rentalSubtotal;

  const deliveryFee =
    cartItems.length === 0
      ? 0
      : rentalSubtotal >= FREE_DELIVERY_THRESHOLD
        ? 0
        : DELIVERY_FEE_STANDARD;

  const estimatedTotalPayable =
    discountedRentalSubtotal + deliveryFee + totalSecurityDeposit;

  const invalidCartItems = cartItems.filter((item) =>
    Boolean(getStartDateValidationError(item.rental_start_date, today))
  );
  const hasPendingMutations =
    isClearingCart || Object.keys(pendingItemIds).length > 0;

  const handleCheckout = () => {
    if (invalidCartItems.length > 0 || hasPendingMutations || isValidatingCoupon) {
      return;
    }
    navigate('/checkout', { state: { appliedCoupon } });
  };

  const handleRetryLoad = () => {
    setRetryCount((count) => count + 1);
  };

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
                Review rental dates, adjust durations, and preview estimated
                costs before checkout.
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

          {authLoading || isLoading ? (
            <section
              className="cart-empty-state"
              role="status"
              aria-live="polite"
              aria-label="Loading cart"
            >
              <div className="cart-empty-icon-wrap">
                <ShoppingBag size={42} aria-hidden="true" />
              </div>
              <h2 className="cart-empty-title">Loading your rental cart...</h2>
              <p className="cart-empty-text">
                Fetching your saved rental items and totals.
              </p>
            </section>
          ) : loadError ? (
            <section
              className="cart-empty-state"
              role="alert"
              aria-label="Cart error"
            >
              <div className="cart-empty-icon-wrap">
                <AlertCircle size={42} aria-hidden="true" />
              </div>
              <h2 className="cart-empty-title">Unable to load your cart</h2>
              <p className="cart-empty-text">{loadError}</p>
              <div className="cart-empty-actions">
                <button
                  type="button"
                  className="cart-browse-btn"
                  onClick={handleRetryLoad}
                >
                  <span>Retry</span>
                </button>
              </div>
            </section>
          ) : cartItems.length === 0 ? (
            <section className="cart-empty-state" aria-label="Empty cart">
              <div className="cart-empty-icon-wrap">
                <ShoppingBag size={42} aria-hidden="true" />
              </div>
              <h2 className="cart-empty-title">Your rental cart is empty</h2>
              <p className="cart-empty-text">
                Explore books, costumes, jewellery, gadgets, and accessories to
                add items to your rental bag.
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
                      {cartItems.length}{' '}
                      {cartItems.length === 1 ? 'item' : 'items'} ({totalItemCount}{' '}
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
                    disabled={hasPendingMutations}
                  >
                    <Trash2 size={15} aria-hidden="true" />
                    <span>{isClearingCart ? 'Clearing...' : 'Clear Cart'}</span>
                  </button>
                </div>

                {cartActionError && (
                  <p className="cart-validation-error" role="alert">
                    {cartActionError}
                  </p>
                )}

                <div className="cart-items-list">
                  {cartItems.map((item) => {
                    const product = item.product || {};
                    const productName = product.name || 'Rental item';
                    const productSlug = product.slug || '';
                    const dailyPrice = parseMoney(product.daily_rental_price);
                    const unitDeposit = parseMoney(product.security_deposit);
                    const itemRentalTotal = parseMoney(item.rental_subtotal);
                    const itemDepositTotal = parseMoney(
                      item.security_deposit_total
                    );
                    const formattedStart = formatRentalDate(
                      item.rental_start_date
                    );
                    const formattedEnd = calculateRentalEndDate(
                      item.rental_start_date,
                      item.rental_duration_days
                    );
                    const dateError = getStartDateValidationError(
                      item.rental_start_date,
                      today
                    );
                    const itemError = itemErrors[item.id] || dateError;
                    const isItemBusy =
                      isClearingCart || Boolean(pendingItemIds[item.id]);

                    return (
                      <article key={item.id} className="cart-item-card">
                        <div className="cart-item-media">
                          <div
                            className="cart-item-image"
                            style={{
                              display: 'grid',
                              placeItems: 'center',
                              color: 'var(--color-text-light, #64748b)',
                            }}
                            aria-hidden="true"
                          >
                            <ShoppingBag size={28} />
                          </div>
                        </div>

                        <div className="cart-item-body">
                          <div className="cart-item-header">
                            <div>
                              <h2 className="cart-item-name">
                                {productSlug ? (
                                  <Link
                                    to={`/products/${productSlug}`}
                                    style={{
                                      color: 'inherit',
                                      textDecoration: 'none',
                                    }}
                                  >
                                    {productName}
                                  </Link>
                                ) : (
                                  productName
                                )}
                              </h2>
                              <p className="cart-item-rate">
                                <strong>{formatCurrency(dailyPrice)}</strong> / day
                                <span className="cart-rate-dot" aria-hidden="true">
                                  •
                                </span>
                                <span>
                                  Demo deposit estimate:{' '}
                                  {formatCurrency(unitDeposit)} / unit
                                </span>
                              </p>
                            </div>

                            <button
                              type="button"
                              className="cart-remove-btn"
                              onClick={() => handleRemoveItem(item.id)}
                              disabled={isItemBusy}
                              aria-label={`Remove ${productName} from cart`}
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
                                value={item.rental_start_date}
                                min={today}
                                disabled={isItemBusy}
                                onChange={(e) =>
                                  handleStartDateChange(item, e.target.value)
                                }
                                aria-label={`Rental start date for ${productName}`}
                                aria-invalid={Boolean(itemError)}
                                aria-describedby={
                                  itemError
                                    ? `cart-date-error-${item.id}`
                                    : undefined
                                }
                              />
                            </label>
                          </div>
                          {itemError && (
                            <p
                              id={`cart-date-error-${item.id}`}
                              className="cart-validation-error"
                              role="alert"
                            >
                              {itemError}
                            </p>
                          )}

                          <div className="cart-item-controls-row">
                            <div className="cart-control-group">
                              <span className="cart-control-label">Duration</span>
                              <div className="cart-stepper">
                                <button
                                  type="button"
                                  className="cart-stepper-btn"
                                  onClick={() => handleDurationChange(item, -1)}
                                  disabled={
                                    isItemBusy || item.rental_duration_days <= 1
                                  }
                                  aria-label={`Decrease rental days for ${productName}`}
                                >
                                  <Minus size={15} />
                                </button>
                                <span className="cart-stepper-value">
                                  {item.rental_duration_days}{' '}
                                  {item.rental_duration_days === 1
                                    ? 'day'
                                    : 'days'}
                                </span>
                                <button
                                  type="button"
                                  className="cart-stepper-btn"
                                  onClick={() => handleDurationChange(item, 1)}
                                  disabled={
                                    isItemBusy ||
                                    item.rental_duration_days >= MAX_RENTAL_DAYS
                                  }
                                  aria-label={`Increase rental days for ${productName}`}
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
                                  onClick={() => handleQuantityChange(item, -1)}
                                  disabled={isItemBusy || item.quantity <= 1}
                                  aria-label={`Decrease quantity for ${productName}`}
                                >
                                  <Minus size={15} />
                                </button>
                                <span className="cart-stepper-value">
                                  {item.quantity}
                                </span>
                                <button
                                  type="button"
                                  className="cart-stepper-btn"
                                  onClick={() => handleQuantityChange(item, 1)}
                                  disabled={
                                    isItemBusy ||
                                    item.quantity >= MAX_RENTAL_QUANTITY
                                  }
                                  aria-label={`Increase quantity for ${productName}`}
                                >
                                  <Plus size={15} />
                                </button>
                              </div>
                            </div>

                            <div className="cart-item-pricing">
                              <span className="cart-item-pricing-label">
                                Rental charge ({formatCurrency(dailyPrice)} ×{' '}
                                {item.rental_duration_days}d × {item.quantity})
                              </span>
                              <strong className="cart-item-total">
                                {formatCurrency(itemRentalTotal)}
                              </strong>
                              <span className="cart-item-deposit-note">
                                + {formatCurrency(itemDepositTotal)} demo
                                deposit
                              </span>
                            </div>
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>

                <div className="cart-info-grid">
                  <section
                    className="cart-info-card"
                    aria-label="Bengaluru delivery information"
                  >
                    <div className="cart-info-card-header">
                      <Truck size={20} aria-hidden="true" />
                      <h3>Delivery estimate (demo)</h3>
                    </div>
                    <p>
                      Delivery fee shown below is a demo-only UI estimate and is
                      not returned by the cart API.
                    </p>
                    <p className="cart-info-footnote">
                      Estimated standard fee:{' '}
                      {formatCurrency(DELIVERY_FEE_STANDARD)}, waived on demo
                      estimates above {formatCurrency(FREE_DELIVERY_THRESHOLD)}.
                    </p>
                  </section>

                  <section
                    className="cart-info-card"
                    aria-label="LEASYT rental trust guarantees"
                  >
                    <div className="cart-info-card-header">
                      <ShieldCheck size={20} aria-hidden="true" />
                      <h3>Why Rent with LEASYT</h3>
                    </div>
                    <ul className="cart-trust-list">
                      <li>
                        <CheckCircle2 size={15} aria-hidden="true" />
                        <span>Transparent daily rental pricing</span>
                      </li>
                      <li>
                        <CheckCircle2 size={15} aria-hidden="true" />
                        <span>Flexible 1 to 30 day rental durations</span>
                      </li>
                      <li>
                        <CheckCircle2 size={15} aria-hidden="true" />
                        <span>
                          Deposit collection and refunds are demo estimates only
                        </span>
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

                  <form
                    className="cart-coupon-form"
                    onSubmit={handleApplyCoupon}
                    noValidate
                  >
                    <label
                      htmlFor="cart-coupon-input"
                      className="cart-coupon-label"
                    >
                      Have a promo code?
                    </label>
                    <div className="cart-coupon-row">
                      <div className="cart-coupon-input-wrap">
                        <Tag size={16} aria-hidden="true" />
                        <input
                          id="cart-coupon-input"
                          type="text"
                          placeholder="Enter promo code"
                          value={couponInput}
                          disabled={isValidatingCoupon || isClearingCart}
                          onChange={(e) => {
                            setCouponInput(e.target.value);
                            if (couponError) setCouponError('');
                          }}
                        />
                      </div>
                      <button
                        type="submit"
                        className="cart-coupon-apply-btn"
                        disabled={isValidatingCoupon || isClearingCart}
                      >
                        {isValidatingCoupon ? 'Applying...' : 'Apply'}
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
                            <strong>{appliedCoupon.code}</strong> (
                            {formatCouponBenefit(appliedCoupon)}
                            {appliedCoupon.message
                              ? ` — ${appliedCoupon.message}`
                              : ''}
                            )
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

                    {discountAmount > 0 && appliedCoupon && (
                      <div className="cart-summary-row cart-summary-row--discount">
                        <span>Promo discount ({appliedCoupon.code})</span>
                        <span>−{formatCurrency(discountAmount)}</span>
                      </div>
                    )}

                    <div className="cart-summary-row">
                      <span>Delivery fee (demo estimate)</span>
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
                        <span>Security deposit estimate</span>
                        <span className="cart-refundable-pill">Demo</span>
                      </div>
                      <span>{formatCurrency(totalSecurityDeposit)}</span>
                    </div>

                    <div className="cart-summary-divider" />

                    <div className="cart-summary-total-row">
                      <div>
                        <span className="cart-total-label">
                          Estimated total payable
                        </span>
                        <span className="cart-total-sublabel">
                          Includes a demo deposit estimate of{' '}
                          {formatCurrency(totalSecurityDeposit)}
                          {deliveryFee > 0
                            ? ` and demo delivery fee of ${formatCurrency(deliveryFee)}`
                            : ''}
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
                    disabled={
                      invalidCartItems.length > 0 ||
                      hasPendingMutations ||
                      isValidatingCoupon
                    }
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