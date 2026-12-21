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
import { addCartItem } from '../utils/cart';
import './ProductDetails.css';

function toInputDate(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function addDays(dateString, days) {
  if (!dateString) return '';
  const [year, month, day] = dateString.split('-').map(Number);
  const date = new Date(year, month - 1, day);
  date.setDate(date.getDate() + days);
  return toInputDate(date);
}

function differenceInDays(startDate, endDate) {
  if (!startDate || !endDate) return 1;
  const [sy, sm, sd] = startDate.split('-').map(Number);
  const [ey, em, ed] = endDate.split('-').map(Number);
  const start = new Date(sy, sm - 1, sd);
  const end = new Date(ey, em - 1, ed);
  const difference = Math.round((end - start) / 86400000) + 1;
  return Math.max(1, difference);
}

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

function getFeatures(product) {
  const featureByCategory = {
    books: ['Quality-checked condition', 'Clean, protected packaging', 'Flexible rental extension'],
    costumes: ['Professionally cleaned', 'Ready-to-wear condition', 'Steam-pressed before handover'],
    jewellery: ['Sanitized and quality checked', 'Secure velvet packaging', 'Bridal and occasion ready'],
    gadgets: ['Tested before handover', 'Charged and ready to use', 'Rental protection support'],
    accessories: ['Quality checked', 'Clean and ready to use', 'Flexible daily extension'],
  };
  return featureByCategory[product.category] || ['Quality checked', 'Ready for rental', 'Bengaluru delivery support'];
}

function ProductDetails() {
  const { productId } = useParams();
  const product = useMemo(
    () => PRODUCTS.find((item) => item.id === productId),
    [productId]
  );

  const [today] = useState(() => toInputDate(new Date()));
  const [startDate, setStartDate] = useState(() => toInputDate(new Date()));
  const [endDate, setEndDate] = useState(() => {
    const current = new Date();
    current.setDate(current.getDate() + 2);
    return toInputDate(current);
  });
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
  const features = getFeatures(product);
  const duration = differenceInDays(startDate, endDate);
  const rentalPrice = product.pricePerDay * duration * quantity;
  const totalDeposit = deposit * quantity;
  const galleryViews = ['center', 'left', 'right'];

  const handleStartDateChange = (value) => {
    setStartDate(value);
    setAddedNotice(false);
    if (!value) return;
    if (!endDate || endDate < value) {
      setEndDate(addDays(value, 2));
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
                  <span className="pdp-badge">{product.badge}</span>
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
                  <span>({product.reviewCount} reviews)</span>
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
                  <CheckCircle2 size={15} />
                  Available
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
                    <span>Refundable security deposit</span>
                    <small>Returned after successful inspection</small>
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
              <h2>Features</h2>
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
              <h2>Bengaluru delivery</h2>
              <div className="pdp-info-row">
                <MapPin size={18} />
                <p>Prototype availability across eligible Bengaluru locations.</p>
              </div>
              <div className="pdp-info-row">
                <Truck size={18} />
                <p>Estimated delivery window: up to approximately 3 hours for eligible orders.</p>
              </div>
              <div className="pdp-info-row">
                <ShieldCheck size={18} />
                <p>Security deposit is separate and refundable after return inspection.</p>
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
