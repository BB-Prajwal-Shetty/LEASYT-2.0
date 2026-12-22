import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ImageOff, ShoppingBag } from 'lucide-react';
import { CATEGORIES } from '../data/categoryData.js';
import {
  addCartItem,
  calculateItemDeposit,
  calculateItemRental,
  toDateInputValue,
} from '../utils/cart.js';

function formatCurrency(value) {
  return `₹${value.toLocaleString('en-IN')}`;
}

function AssistantProductCard({
  product,
  estimateDays,
  allowAddToCart,
}) {
  const [imageFailed, setImageFailed] = useState(false);
  const [added, setAdded] = useState(false);
  const [error, setError] = useState('');
  const deposit = CATEGORIES[product.category]?.sampleDeposit || 0;
  const days = estimateDays || 1;
  const rentalTotal = calculateItemRental({
    dailyPrice: product.pricePerDay,
    days,
    quantity: 1,
  });
  const sampleDeposit = calculateItemDeposit({ deposit, quantity: 1 });

  const handleAdd = () => {
    setError('');
    try {
      addCartItem({
        id: product.id,
        name: product.name,
        category: product.categoryLabel,
        dailyPrice: product.pricePerDay,
        deposit,
        days: 1,
        quantity: 1,
        startDate: toDateInputValue(new Date()),
        image: product.image,
      });
      setAdded(true);
    } catch (addError) {
      setAdded(false);
      setError(
        addError instanceof Error
          ? addError.message
          : 'This listing could not be added to your demo cart.'
      );
    }
  };

  return (
    <article className="ai-product-card">
      <Link
        className="ai-product-card__image-link"
        to={`/products/${product.id}`}
        aria-label={`View ${product.name} product details`}
      >
        {imageFailed ? (
          <span
            className="ai-product-card__image-fallback"
            role="img"
            aria-label={`Image unavailable for ${product.name}`}
          >
            <ImageOff size={23} aria-hidden="true" />
            <span>Image unavailable</span>
          </span>
        ) : (
          <img
            className="ai-product-card__image"
            src={product.image}
            alt=""
            loading="lazy"
            onError={() => setImageFailed(true)}
          />
        )}
      </Link>
      <div className="ai-product-card__body">
        <span className="ai-product-card__category">{product.categoryLabel}</span>
        <Link className="ai-product-card__name" to={`/products/${product.id}`}>
          {product.name}
        </Link>
        <div className="ai-product-card__price">
          <strong>{formatCurrency(product.pricePerDay)}</strong>
          <span>/ day · sample rate</span>
        </div>
        {estimateDays && (
          <p className="ai-product-card__estimate">
            {days}-day rent estimate: <strong>{formatCurrency(rentalTotal)}</strong>
            <span> · deposit estimate {formatCurrency(sampleDeposit)}</span>
          </p>
        )}
        {allowAddToCart && (
          <div className="ai-product-card__action">
            {added ? (
              <>
                <p className="ai-product-card__success" role="status">
                  Added for 1 day starting today.
                </p>
                <Link to="/cart" className="ai-product-card__cart-link">
                  Review demo cart
                </Link>
              </>
            ) : (
              <button type="button" onClick={handleAdd}>
                <ShoppingBag size={15} aria-hidden="true" />
                Add 1 day · today
              </button>
            )}
            {error && (
              <p className="ai-product-card__error" role="alert">
                {error}
              </p>
            )}
            <span className="ai-product-card__action-note">
              Explicit demo action · quantity 1 · no stock check
            </span>
          </div>
        )}
      </div>
    </article>
  );
}

export default AssistantProductCard;
