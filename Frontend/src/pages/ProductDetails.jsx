import { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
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
import { CATEGORIES, CATEGORY_LIST, PRODUCTS } from '../data/categoryData';
import ProductCard from '../components/ProductCard';
import {
  addCartItem,
  addRentalDays,
  calculateRentalDuration,
  MAX_RENTAL_QUANTITY,
  toDateInputValue,
} from '../utils/cart';
import './ProductDetails.css';

const MAX_RENTAL_DAYS = 30;

function formatCurrency(amount) {
  return `₹${amount.toLocaleString('en-IN')}`;
}

function getDeposit(product) {
  return CATEGORIES[product.category]?.sampleDeposit || 0;
}

function getProductImages(product) {
  const additionalImages = Array.isArray(product.images) ? product.images : [];
  return [...new Set([product.image, ...additionalImages].filter(Boolean))];
}

function getProductSpecifications(product) {
  const specifications = product.specifications || product.attributes;
  if (Array.isArray(specifications)) {
    return specifications.map((value, index) => [`Detail ${index + 1}`, value]);
  }
  if (specifications && typeof specifications === 'object') {
    return Object.entries(specifications);
  }
  return [];
}

function ProductDetails() {
  const { productId } = useParams();
  const product = useMemo(
    () => PRODUCTS.find((item) => item.id === productId),
    [productId]
  );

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
  const [addedForProduct, setAddedForProduct] = useState(null);
  const [cartAddError, setCartAddError] = useState('');
  const galleryImages = useMemo(
    () => (product ? getProductImages(product) : []),
    [product]
  );
  const galleryIndex =
    gallerySelection?.productId === productId ? gallerySelection.index : 0;
  const currentImage = galleryImages[galleryIndex] || galleryImages[0];
  const specifications = product ? getProductSpecifications(product) : [];
  const relatedProducts = useMemo(
    () =>
      product
        ? PRODUCTS.filter(
            (item) =>
              item.category === product.category && item.id !== product.id
          ).slice(0, 4)
        : [],
    [product]
  );

  if (!product) {
    return (
      <div className="pdp-page">
        <Header />
        <main className="pdp-main pdp-main--empty">
          <div className="pdp-container">
            <h1>Product not found</h1>
            <p>We could not find a listing matching this product link.</p>
            <nav className="pdp-unavailable-categories" aria-label="Browse categories">
              {CATEGORY_LIST.map((item) => (
                <Link key={item.slug} to={`/categories/${item.slug}`}>
                  {item.name}
                </Link>
              ))}
            </nav>
            <Link to="/" className="pdp-button pdp-button--primary">
              <ArrowLeft size={18} />
              Continue Shopping
            </Link>
          </div>
        </main>
        <Footer />
      </div>
    );
  }

  const deposit = getDeposit(product);
  const duration = calculateRentalDuration(startDate, endDate);
  const maxEndDate = addRentalDays(startDate, MAX_RENTAL_DAYS);
  const rentalPrice = product.pricePerDay * duration * quantity;
  const totalDeposit = deposit * quantity;
  const productDescription =
    product.description ||
    `${product.name} is a sample ${product.categoryLabel.toLowerCase()} listing. Verified condition and specifications are not available in this demo.`;
  const rentalIsValid =
    startDate >= today &&
    endDate >= startDate &&
    duration >= 1 &&
    duration <= MAX_RENTAL_DAYS;
  const addedNotice = addedForProduct === productId;

  const setDateError = (message) => {
    setDateErrors((previous) => ({ ...previous, [productId]: message }));
  };

  const setQuantity = (updater) => {
    setCartAddError('');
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

  const handleAddToCart = () => {
    if (!rentalIsValid) {
      setDateError('Choose valid rental dates before adding this listing.');
      return;
    }

    setDateError('');

    const cartItem = {
      id: product.id,
      name: product.name,
      category: product.categoryLabel,
      dailyPrice: product.pricePerDay,
      deposit,
      days: duration,
      quantity,
      startDate,
      image: product.image,
    };

    try {
      addCartItem(cartItem);
      setAddedForProduct(productId);
      setCartAddError('');
    } catch (error) {
      setAddedForProduct(null);
      setCartAddError(
        error instanceof Error
          ? error.message
          : 'Unable to add this listing to your cart on this device.'
      );
    }
  };

  return (
    <div className="pdp-page">
      <Header />
      <main className="pdp-main">
        <div className="pdp-container">
          <nav className="pdp-breadcrumb" aria-label="Breadcrumb">
            <Link to="/">Home</Link>
            <ChevronRight size={14} />
            <Link to={`/categories/${product.category}`}>
              {product.categoryLabel}
            </Link>
            <ChevronRight size={14} />
            <span>{product.name}</span>
          </nav>

          <div className="pdp-layout">
            <section className="pdp-gallery" aria-label="Product image gallery">
              <div className="pdp-gallery-main">
                {currentImage && !failedImages[currentImage] ? (
                  <img
                    src={currentImage}
                    alt={product.name}
                    className="pdp-gallery-image"
                    onError={() =>
                      setFailedImages((previous) => ({
                        ...previous,
                        [currentImage]: true,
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
                      key={image}
                      type="button"
                      className={`pdp-thumbnail ${galleryIndex === index ? 'is-active' : ''}`}
                      onClick={() =>
                        setGallerySelection({ productId, index })
                      }
                      aria-label={`View product image ${index + 1}`}
                      aria-pressed={galleryIndex === index}
                    >
                      {failedImages[image] ? (
                        <ImageOff size={20} aria-hidden="true" />
                      ) : (
                        <img
                          src={image}
                          alt=""
                          className="pdp-thumbnail-image"
                          onError={() =>
                            setFailedImages((previous) => ({
                              ...previous,
                              [image]: true,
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
                <span className="pdp-category">{product.categoryLabel}</span>
                <h1 id="pdp-title">{product.name}</h1>
              </div>

              <p className="pdp-description">{productDescription}</p>

              <div className="pdp-price-row">
                <div>
                  <span className="pdp-price-context">Sample rental rate</span>
                  <span className="pdp-price">{formatCurrency(product.pricePerDay)}</span>
                  <span className="pdp-price-unit"> / day</span>
                </div>
                <span className="pdp-availability">
                  Demo · availability not checked
                </span>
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

                <div className="pdp-estimate">
                  <div>
                    <span>Estimated rental price</span>
                    <small>{formatCurrency(product.pricePerDay)} x {duration} days x {quantity}</small>
                  </div>
                  <strong>{formatCurrency(rentalPrice)}</strong>
                </div>
                <div className="pdp-deposit">
                  <div>
                    <span>Sample security deposit</span>
                    <small>
                      Sample estimate only; not collected or refundable through
                      this demo
                    </small>
                  </div>
                  <strong>{formatCurrency(totalDeposit)}</strong>
                </div>

                <button
                  type="button"
                  className="pdp-button pdp-button--primary"
                  onClick={handleAddToCart}
                  disabled={!rentalIsValid}
                >
                  <ShoppingBag size={18} />
                  Add to Cart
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
                <Link to={`/categories/${product.category}`} className="pdp-continue">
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
                      <dd>{String(value)}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <p className="pdp-info-empty">
                  Verified specifications are not provided for this demo
                  listing.
                </p>
              )}
            </section>
            <section className="pdp-info-card">
              <h2>Rental terms (demo)</h2>
              <div className="pdp-info-row">
                <CalendarDays size={18} />
                <p>Rental duration is inclusive of both selected dates.</p>
              </div>
              <div className="pdp-info-row">
                <ShieldCheck size={18} />
                <p>
                  Deposit shown: {formatCurrency(totalDeposit)} sample estimate.
                  No deposit is collected; actual refund terms are not set.
                </p>
              </div>
              <div className="pdp-info-row">
                <Truck size={18} />
                <p>
                  Availability, delivery, returns, and payment are not connected
                  to live services.
                </p>
              </div>
            </section>
          </div>

          {relatedProducts.length > 0 && (
            <section className="pdp-related" aria-labelledby="pdp-related-title">
              <div className="pdp-related-heading">
                <div>
                  <span className="pdp-category">More to explore</span>
                  <h2 id="pdp-related-title">
                    More from {product.categoryLabel}
                  </h2>
                </div>
                <Link to={`/categories/${product.category}`}>
                  Browse category
                </Link>
              </div>
              <div className="pdp-related-grid">
                {relatedProducts.map((relatedProduct) => (
                  <ProductCard
                    key={relatedProduct.id}
                    product={relatedProduct}
                  />
                ))}
              </div>
            </section>
          )}
        </div>
      </main>
      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default ProductDetails;
