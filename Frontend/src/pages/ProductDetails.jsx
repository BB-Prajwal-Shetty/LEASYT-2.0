import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  ChevronRight,
  ImageOff,
  Minus,
  Plus,
  ShieldCheck,
  ShoppingBag,
  Truck,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import {
  addRentalDays,
  calculateRentalDuration,
  MAX_RENTAL_QUANTITY,
  toDateInputValue,
} from '../utils/cart';
import './ProductDetails.css';

const MAX_RENTAL_DAYS = 30;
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

function parseAmount(value) {
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value : null;
  }
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function formatCurrency(amount) {
  if (!Number.isFinite(amount)) {
    return '₹0';
  }
  return `₹${amount.toLocaleString('en-IN')}`;
}

function getProductImages(product) {
  if (!Array.isArray(product?.images)) {
    return [];
  }

  const validImages = product.images
    .filter(
      (image) =>
        image &&
        typeof image.image_url === 'string' &&
        image.image_url.trim() !== ''
    )
    .map((image) => ({
      url: image.image_url.trim(),
      alt:
        typeof image.alt_text === 'string' && image.alt_text.trim()
          ? image.alt_text.trim()
          : product.name,
      isPrimary: Boolean(image.is_primary),
      displayOrder:
        typeof image.display_order === 'number'
          ? image.display_order
          : Number.MAX_SAFE_INTEGER,
    }));

  validImages.sort((a, b) => {
    if (a.isPrimary !== b.isPrimary) {
      return a.isPrimary ? -1 : 1;
    }
    return a.displayOrder - b.displayOrder;
  });

  const seenUrls = new Set();
  return validImages.filter((image) => {
    if (seenUrls.has(image.url)) {
      return false;
    }
    seenUrls.add(image.url);
    return true;
  });
}

function getProductSpecifications(product) {
  const specifications = product?.attributes ?? product?.specifications;
  if (Array.isArray(specifications)) {
    return specifications
      .map((entry, index) => {
        if (entry && typeof entry === 'object') {
          const label =
            entry.name ??
            entry.key ??
            entry.label ??
            entry.attribute_name ??
            `Detail ${index + 1}`;
          const value =
            entry.value ?? entry.attribute_value ?? entry.detail ?? '';
          if (value === null || value === undefined || value === '') {
            return null;
          }
          return [String(label), String(value)];
        }
        if (entry === null || entry === undefined || entry === '') {
          return null;
        }
        return [`Detail ${index + 1}`, String(entry)];
      })
      .filter(Boolean);
  }

  if (specifications && typeof specifications === 'object') {
    return Object.entries(specifications)
      .filter(
        ([, value]) => value !== null && value !== undefined && value !== ''
      )
      .map(([label, value]) => [String(label), String(value)]);
  }

  return [];
}

function ProductDetails() {
  const { productId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const { user, loading: authLoading, logout } = useAuth();

  const [product, setProduct] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [notFound, setNotFound] = useState(false);
  const [retryCount, setRetryCount] = useState(0);

  const [today] = useState(() => toDateInputValue(new Date()));
  const [rentalSelection, setRentalSelection] = useState(null);
  const startDate =
    rentalSelection?.productId === productId ? rentalSelection.startDate : today;
  const endDate =
    rentalSelection?.productId === productId
      ? rentalSelection.endDate
      : addRentalDays(today, 3);
  const [dateErrors, setDateErrors] = useState({});
  const dateError = dateErrors[productId] || '';
  const [productQuantities, setProductQuantities] = useState({});
  const quantity = productQuantities[productId] || 1;
  const [gallerySelection, setGallerySelection] = useState(null);
  const [failedImages, setFailedImages] = useState({});
  const [addingForProduct, setAddingForProduct] = useState(null);
  const [addedForProduct, setAddedForProduct] = useState(null);
  const [cartAddErrors, setCartAddErrors] = useState({});
  const cartAddError = cartAddErrors[productId] || '';

  const addCartAbortRef = useRef(null);
  const activeProductIdRef = useRef(productId);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, [productId]);

  useEffect(() => {
    activeProductIdRef.current = productId;
    setAddingForProduct(null);
    return () => {
      addCartAbortRef.current?.abort();
      addCartAbortRef.current = null;
    };
  }, [productId]);

  useEffect(() => {
    const trimmedSlug = typeof productId === 'string' ? productId.trim() : '';
    if (!trimmedSlug) {
      setProduct(null);
      setIsLoading(false);
      setError(null);
      setNotFound(true);
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function loadProduct() {
      setIsLoading(true);
      setError(null);
      setNotFound(false);
      setProduct(null);

      try {
        const data = await apiRequest(
          `/products/${encodeURIComponent(trimmedSlug)}`,
          { signal: controller.signal }
        );

        if (!isActive || controller.signal.aborted) {
          return;
        }

        if (data && typeof data === 'object') {
          setProduct(data);
        } else {
          setNotFound(true);
        }
      } catch (err) {
        if (
          !isActive ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        if (err?.status === 404) {
          setNotFound(true);
        } else {
          setError(
            err instanceof Error && err.message
              ? err.message
              : 'Unable to load product details right now.'
          );
        }
      } finally {
        if (isActive && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadProduct();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [productId, retryCount]);

  const galleryImages = useMemo(
    () => (product ? getProductImages(product) : []),
    [product]
  );

  const hasManualGallerySelection =
    gallerySelection?.productId === productId &&
    gallerySelection.index >= 0 &&
    gallerySelection.index < galleryImages.length &&
    !failedImages[galleryImages[gallerySelection.index]?.url];

  const firstWorkingImageIndex = galleryImages.findIndex(
    (image) => !failedImages[image.url]
  );

  const galleryIndex = hasManualGallerySelection
    ? gallerySelection.index
    : firstWorkingImageIndex >= 0
      ? firstWorkingImageIndex
      : 0;

  const currentImage = galleryImages[galleryIndex] || galleryImages[0] || null;

  const specifications = useMemo(
    () => (product ? getProductSpecifications(product) : []),
    [product]
  );

  const handleRetry = () => {
    setRetryCount((count) => count + 1);
  };

  if (isLoading) {
    return (
      <div className="pdp-page">
        <Header />
        <main className="pdp-main pdp-main--empty">
          <div className="pdp-container" role="status" aria-live="polite">
            <h1>Loading product...</h1>
            <p>Fetching product details.</p>
          </div>
        </main>
        <Footer />
        <AIAssistantButton />
      </div>
    );
  }

  if (error) {
    return (
      <div className="pdp-page">
        <Header />
        <main className="pdp-main pdp-main--empty">
          <div className="pdp-container" role="alert">
            <h1>Unable to load product</h1>
            <p>{error}</p>
            <button
              type="button"
              className="pdp-button pdp-button--primary"
              onClick={handleRetry}
            >
              Retry
            </button>
            <Link to="/" className="pdp-continue">
              <ArrowLeft size={16} />
              Back to Home
            </Link>
          </div>
        </main>
        <Footer />
        <AIAssistantButton />
      </div>
    );
  }

  if (notFound || !product) {
    return (
      <div className="pdp-page">
        <Header />
        <main className="pdp-main pdp-main--empty">
          <div className="pdp-container">
            <h1>Product not found</h1>
            <p>We could not find a listing matching this product link.</p>
            <Link to="/" className="pdp-button pdp-button--primary">
              <ArrowLeft size={18} />
              Continue Shopping
            </Link>
          </div>
        </main>
        <Footer />
        <AIAssistantButton />
      </div>
    );
  }

  const categoryName =
    typeof product.category?.name === 'string'
      ? product.category.name.trim()
      : '';
  const categorySlug =
    typeof product.category?.slug === 'string'
      ? product.category.slug.trim()
      : '';

  const dailyPrice = parseAmount(product.daily_rental_price);
  const deposit = parseAmount(product.security_deposit) ?? 0;

  const duration = calculateRentalDuration(startDate, endDate);
  const maxEndDate = addRentalDays(startDate, MAX_RENTAL_DAYS);
  const rentalPrice = dailyPrice !== null ? dailyPrice * duration * quantity : 0;
  const totalDeposit = deposit * quantity;

  const productDescription =
    typeof product.description === 'string' && product.description.trim()
      ? product.description.trim()
      : '';

  const rentalIsValid =
    dailyPrice !== null &&
    startDate >= today &&
    endDate >= startDate &&
    duration >= 1 &&
    duration <= MAX_RENTAL_DAYS;
  const isAddingToCart = addingForProduct === productId;
  const addedNotice = addedForProduct === productId;

  const setDateError = (message) => {
    setDateErrors((previous) => ({ ...previous, [productId]: message }));
  };

  const setCartAddError = (message) => {
    setCartAddErrors((previous) => ({ ...previous, [productId]: message }));
  };

  const setQuantity = (updater) => {
    setCartAddError('');
    setAddedForProduct(null);
    setProductQuantities((previous) => {
      const currentQuantity = previous[productId] || 1;
      return {
        ...previous,
        [productId]:
          typeof updater === 'function' ? updater(currentQuantity) : updater,
      };
    });
  };

  const handleStartDateChange = (value) => {
    setCartAddError('');
    if (!value || value < today) {
      setDateError('Choose a start date today or later.');
      return;
    }

    const selectedDuration = Math.min(duration, MAX_RENTAL_DAYS);
    setRentalSelection({
      productId,
      startDate: value,
      endDate: addRentalDays(value, selectedDuration),
    });
    setDateError('');
    setAddedForProduct(null);
  };

  const handleEndDateChange = (value) => {
    setCartAddError('');
    if (!value || value < startDate) {
      setDateError('End date must be on or after the rental start date.');
      return;
    }
    if (value > maxEndDate) {
      setDateError(`Choose a rental period of ${MAX_RENTAL_DAYS} days or less.`);
      return;
    }

    setRentalSelection({ productId, startDate, endDate: value });
    setDateError('');
    setAddedForProduct(null);
  };

  const handleAddToCart = async () => {
    if (isAddingToCart) {
      return;
    }

    if (!rentalIsValid) {
      setDateError('Choose valid rental dates before adding this listing.');
      return;
    }

    setDateError('');

    const token = readStoredToken();
    if (!token || (!authLoading && !user)) {
      setAddedForProduct(null);
      setCartAddError('');
      navigate('/login', { state: { from: location } });
      return;
    }

    if (!product.id) {
      setAddedForProduct(null);
      setCartAddError('Unable to add this product because its ID is missing.');
      return;
    }

    const targetSlug = productId;
    addCartAbortRef.current?.abort();
    const controller = new AbortController();
    addCartAbortRef.current = controller;

    setAddingForProduct(targetSlug);
    setAddedForProduct(null);
    setCartAddError('');

    try {
      await apiRequest('/cart/items', {
        method: 'POST',
        token,
        signal: controller.signal,
        body: {
          product_id: product.id,
          rental_start_date: startDate,
          rental_duration_days: duration,
          quantity,
        },
      });

      if (
        controller.signal.aborted ||
        activeProductIdRef.current !== targetSlug
      ) {
        return;
      }

      setAddedForProduct(targetSlug);
    } catch (err) {
      if (
        controller.signal.aborted ||
        err?.name === 'AbortError' ||
        activeProductIdRef.current !== targetSlug
      ) {
        return;
      }

      if (err?.status === 401 || err?.status === 403) {
        logout();
        navigate('/login', {
          state: { from: location, sessionExpired: true },
        });
        return;
      }

      setAddedForProduct(null);
      setCartAddError(
        err instanceof Error && err.message
          ? err.message
          : 'Unable to add this item to your cart right now.'
      );
    } finally {
      if (addCartAbortRef.current === controller) {
        addCartAbortRef.current = null;
      }
      if (
        !controller.signal.aborted &&
        activeProductIdRef.current === targetSlug
      ) {
        setAddingForProduct((current) =>
          current === targetSlug ? null : current
        );
      }
    }
  };

  return (
    <div className="pdp-page">
      <Header />
      <main className="pdp-main">
        <div className="pdp-container">
          <nav className="pdp-breadcrumb" aria-label="Breadcrumb">
            <Link to="/">Home</Link>
            {categorySlug && categoryName && (
              <>
                <ChevronRight size={14} />
                <Link to={`/categories/${categorySlug}`}>{categoryName}</Link>
              </>
            )}
            <ChevronRight size={14} />
            <span>{product.name}</span>
          </nav>

          <div className="pdp-layout">
            <section className="pdp-gallery" aria-label="Product image gallery">
              <div className="pdp-gallery-main">
                {currentImage && !failedImages[currentImage.url] ? (
                  <img
                    src={currentImage.url}
                    alt={currentImage.alt}
                    className="pdp-gallery-image"
                    onError={() =>
                      setFailedImages((previous) => ({
                        ...previous,
                        [currentImage.url]: true,
                      }))
                    }
                  />
                ) : (
                  <div
                    className="pdp-image-fallback"
                    role="img"
                    aria-label={`Image unavailable for ${product.name}`}
                  >
                    <ImageOff size={36} aria-hidden="true" />
                    <span>Product image unavailable</span>
                  </div>
                )}
              </div>
              {galleryImages.length > 1 && (
                <div className="pdp-thumbnails" aria-label="Product images">
                  {galleryImages.map((image, index) => (
                    <button
                      key={image.url}
                      type="button"
                      className={`pdp-thumbnail ${galleryIndex === index ? 'is-active' : ''}`}
                      onClick={() =>
                        setGallerySelection({ productId, index })
                      }
                      aria-label={`View product image ${index + 1}`}
                      aria-pressed={galleryIndex === index}
                    >
                      {failedImages[image.url] ? (
                        <ImageOff size={20} aria-hidden="true" />
                      ) : (
                        <img
                          src={image.url}
                          alt=""
                          className="pdp-thumbnail-image"
                          onError={() =>
                            setFailedImages((previous) => ({
                              ...previous,
                              [image.url]: true,
                            }))
                          }
                        />
                      )}
                    </button>
                  ))}
                </div>
              )}
            </section>

            <section className="pdp-details" aria-labelledby="pdp-title">
              <div className="pdp-heading">
                {categoryName && (
                  <span className="pdp-category">{categoryName}</span>
                )}
                <h1 id="pdp-title">{product.name}</h1>
              </div>

              {productDescription && (
                <p className="pdp-description">{productDescription}</p>
              )}

              <div className="pdp-price-row">
                <div>
                  <span className="pdp-price-context">Rental rate</span>
                  {dailyPrice !== null ? (
                    <>
                      <span className="pdp-price">
                        {formatCurrency(dailyPrice)}
                      </span>
                      <span className="pdp-price-unit"> / day</span>
                    </>
                  ) : (
                    <span className="pdp-price">Price unavailable</span>
                  )}
                </div>
              </div>

              <div className="pdp-booking-card">
                <h2>Plan your rental</h2>
                <div className="pdp-date-grid">
                  <label>
                    <span>Start date</span>
                    <div className="pdp-date-input">
                      <CalendarDays size={17} />
                      <input
                        type="date"
                        value={startDate}
                        min={today}
                        aria-describedby={dateError ? 'pdp-date-error' : undefined}
                        onChange={(event) => handleStartDateChange(event.target.value)}
                      />
                    </div>
                  </label>
                  <label>
                    <span>End date</span>
                    <div className="pdp-date-input">
                      <CalendarDays size={17} />
                      <input
                        type="date"
                        value={endDate}
                        min={startDate || today}
                        max={maxEndDate}
                        aria-describedby={dateError ? 'pdp-date-error' : undefined}
                        onChange={(event) => handleEndDateChange(event.target.value)}
                      />
                    </div>
                  </label>
                </div>
                <p className="pdp-date-hint">
                  Rental dates are inclusive. Maximum period: {MAX_RENTAL_DAYS}{' '}
                  days.
                </p>
                {dateError && (
                  <p id="pdp-date-error" className="pdp-date-error" role="alert">
                    {dateError}
                  </p>
                )}

                <div className="pdp-booking-controls">
                  <div className="pdp-duration">
                    <span>Rental duration</span>
                    <strong>{duration} {duration === 1 ? 'day' : 'days'}</strong>
                  </div>
                  <div className="pdp-quantity">
                    <span>Quantity</span>
                    <div className="pdp-stepper">
                      <button
                        type="button"
                        onClick={() => setQuantity((value) => Math.max(1, value - 1))}
                        disabled={quantity <= 1}
                        aria-label="Decrease quantity"
                      >
                        <Minus size={16} />
                      </button>
                      <strong>{quantity}</strong>
                      <button
                        type="button"
                        onClick={() =>
                          setQuantity((value) =>
                            Math.min(MAX_RENTAL_QUANTITY, value + 1)
                          )
                        }
                        disabled={quantity >= MAX_RENTAL_QUANTITY}
                        aria-label="Increase quantity"
                      >
                        <Plus size={16} />
                      </button>
                    </div>
                  </div>
                </div>

                {dailyPrice !== null && (
                  <div className="pdp-estimate">
                    <div>
                      <span>Estimated rental price</span>
                      <small>
                        {formatCurrency(dailyPrice)} x {duration}{' '}
                        {duration === 1 ? 'day' : 'days'} x {quantity}
                      </small>
                    </div>
                    <strong>{formatCurrency(rentalPrice)}</strong>
                  </div>
                )}

                <div className="pdp-deposit">
                  <div>
                    <span>Security deposit</span>
                    <small>Refundable deposit per rental unit</small>
                  </div>
                  <strong>{formatCurrency(totalDeposit)}</strong>
                </div>

                <button
                  type="button"
                  className="pdp-button pdp-button--primary"
                  onClick={handleAddToCart}
                  disabled={!rentalIsValid || isAddingToCart}
                >
                  <ShoppingBag size={18} />
                  {isAddingToCart ? 'Adding to Cart...' : 'Add to Cart'}
                </button>
                {cartAddError && (
                  <p className="pdp-date-error" role="alert">
                    {cartAddError}
                  </p>
                )}
                {addedNotice && (
                  <p className="pdp-added-notice" role="status">
                    <CheckCircle2 size={16} />
                    Added to your rental cart
                  </p>
                )}
                <Link
                  to={categorySlug ? `/categories/${categorySlug}` : '/'}
                  className="pdp-continue"
                >
                  <ArrowLeft size={16} />
                  Continue Shopping
                </Link>
              </div>
            </section>
          </div>

          <div className="pdp-info-grid">
            <section className="pdp-info-card">
              <h2>Specifications</h2>
              {specifications.length > 0 ? (
                <dl className="pdp-specifications">
                  {specifications.map(([label, value]) => (
                    <div key={label}>
                      <dt>{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <p className="pdp-info-empty">
                  No additional specifications listed for this product.
                </p>
              )}
            </section>
            <section className="pdp-info-card">
              <h2>Rental terms</h2>
              <div className="pdp-info-row">
                <CalendarDays size={18} />
                <p>
                  Rental duration is inclusive of both selected dates (up to{' '}
                  {MAX_RENTAL_DAYS} days).
                </p>
              </div>
              <div className="pdp-info-row">
                <ShieldCheck size={18} />
                <p>
                  Security deposit for this selection:{' '}
                  {formatCurrency(totalDeposit)} ({formatCurrency(deposit)} per
                  unit).
                </p>
              </div>
              <div className="pdp-info-row">
                <Truck size={18} />
                <p>
                  Stock availability and delivery eligibility are confirmed
                  during checkout.
                </p>
              </div>
            </section>
          </div>
        </div>
      </main>
      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default ProductDetails;