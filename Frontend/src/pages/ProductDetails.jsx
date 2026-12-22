import { useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  ChevronRight,
  Minus,
  Plus,
  MapPin,
  ShieldCheck,
  ShoppingBag,
  Star,
  Truck,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { CATEGORIES, PRODUCTS } from '../data/categoryData';
import {
  addCartItem,
  addRentalDays,
  calculateRentalDuration,
  toDateInputValue,
} from '../utils/cart';
import './ProductDetails.css';

function formatCurrency(amount) {
  return `₹${amount.toLocaleString('en-IN')}`;
}

function getDeposit(product) {
  const depositByCategory = {
    books: 300,
    costumes: 1200,
    jewellery: 1800,
    gadgets: 2500,
    accessories: 700,
  };
  return depositByCategory[product.category] || 500;
}

function getFeatures() {
  return [
    'Sample catalogue listing',
    'Product details and pricing are illustrative',
    'Live inventory and condition are not checked',
  ];
}

function ProductDetails() {
  const { productId } = useParams();
  const product = useMemo(
    () => PRODUCTS.find((item) => item.id === productId),
    [productId]
  );

  const [today] = useState(() => toDateInputValue(new Date()));
  const [startDate, setStartDate] = useState(today);
  const [endDate, setEndDate] = useState(() => addRentalDays(today, 3));
  const [quantity, setQuantity] = useState(1);
  const [galleryIndex, setGalleryIndex] = useState(0);
  const [addedNotice, setAddedNotice] = useState(false);

  if (!product) {
    return (
      <div className="pdp-page">
        <Header />
        <main className="pdp-main pdp-main--empty">
          <div className="pdp-container">
            <h1>Product not found</h1>
            <p>We could not find a rental matching this product link.</p>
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

  const category = CATEGORIES[product.category];
  const deposit = getDeposit(product);
  const features = getFeatures();
  const duration = calculateRentalDuration(startDate, endDate);
  const rentalPrice = product.pricePerDay * duration * quantity;
  const totalDeposit = deposit * quantity;
  const galleryViews = ['center', 'left', 'right'];

  const handleStartDateChange = (value) => {
    if (!value || value < today) return;
    setStartDate(value);
    setAddedNotice(false);
    if (!endDate || endDate < value) {
      setEndDate(addRentalDays(value, 3));
    }
  };

  const handleEndDateChange = (value) => {
    setAddedNotice(false);
    if (!value) return;
    if (startDate && value < startDate) {
      setEndDate(startDate);
      return;
    }
    setEndDate(value);
  };

  const handleAddToCart = () => {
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

    addCartItem(cartItem);
    setAddedNotice(true);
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
                {product.badge && (
                  <span className="pdp-badge">Demo pick</span>
                )}
                <img
                  src={product.image}
                  alt={product.name}
                  className={`pdp-gallery-image pdp-gallery-image--${galleryViews[galleryIndex]}`}
                />
              </div>
              <div className="pdp-thumbnails" aria-label="Choose product view">
                {galleryViews.map((view, index) => (
                  <button
                    key={view}
                    type="button"
                    className={`pdp-thumbnail ${galleryIndex === index ? 'is-active' : ''}`}
                    onClick={() => setGalleryIndex(index)}
                    aria-label={`View ${view}`}
                    aria-pressed={galleryIndex === index}
                  >
                    <img
                      src={product.image}
                      alt=""
                      className={`pdp-thumbnail-image pdp-thumbnail-image--${view}`}
                    />
                  </button>
                ))}
              </div>
            </section>

            <section className="pdp-details" aria-labelledby="pdp-title">
              <div className="pdp-heading">
                <span className="pdp-category">{product.categoryLabel}</span>
                <h1 id="pdp-title">{product.name}</h1>
                <div className="pdp-rating">
                  <Star size={16} fill="currentColor" />
                  <strong>{product.rating.toFixed(1)}</strong>
                  <span>Sample rating</span>
                </div>
              </div>

              <p className="pdp-description">
                {category.description}
              </p>

              <div className="pdp-price-row">
                <div>
                  <span className="pdp-price">{formatCurrency(product.pricePerDay)}</span>
                  <span className="pdp-price-unit"> / day</span>
                </div>
                <span className="pdp-availability">
                  Availability not checked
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
                        onChange={(event) => handleEndDateChange(event.target.value)}
                      />
                    </div>
                  </label>
                </div>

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
                        onClick={() => setQuantity((value) => Math.min(10, value + 1))}
                        disabled={quantity >= 10}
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
                    <small>Displayed for the demo only; not collected</small>
                  </div>
                  <strong>{formatCurrency(totalDeposit)}</strong>
                </div>

                <button type="button" className="pdp-button pdp-button--primary" onClick={handleAddToCart}>
                  <ShoppingBag size={18} />
                  Add to Cart
                </button>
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
              <h2>Demo listing information</h2>
              <ul>
                {features.map((feature) => (
                  <li key={feature}>
                    <CheckCircle2 size={16} />
                    <span>{feature}</span>
                  </li>
                ))}
              </ul>
            </section>
            <section className="pdp-info-card">
              <h2>Delivery information (demo)</h2>
              <div className="pdp-info-row">
                <MapPin size={18} />
                <p>
                  The prototype accepts Bengaluru PIN codes but does not
                  check serviceability.
                </p>
              </div>
              <div className="pdp-info-row">
                <Truck size={18} />
                <p>Delivery availability and timing are not checked in this demo.</p>
              </div>
              <div className="pdp-info-row">
                <ShieldCheck size={18} />
                <p>Deposit collection and refunds are not processed in this frontend.</p>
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
