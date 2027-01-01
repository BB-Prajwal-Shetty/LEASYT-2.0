import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ImageOff } from 'lucide-react';
import { parseProductCardData } from '../assistant/assistantService.js';

function formatCurrency(value) {
  if (!Number.isFinite(value)) {
    return '₹0';
  }
  return `₹${value.toLocaleString('en-IN')}`;
}

function AssistantProductCard({ product }) {
  const [failedImageUrl, setFailedImageUrl] = useState(null);
  const card = parseProductCardData(product);

  if (!card) {
    return null;
  }

  const {
    name: productName,
    href: productHref,
    categoryLabel,
    dailyPrice,
    deposit,
    availableQuantity,
    imageUrl,
  } = card;
  const showFallback = !imageUrl || failedImageUrl === imageUrl;

  return (
    <article className="ai-product-card">
      <Link
        className="ai-product-card__image-link"
        to={productHref}
        aria-label={`View ${productName} product details`}
      >
        {showFallback ? (
          <span
            className="ai-product-card__image-fallback"
            role="img"
            aria-label={`Image unavailable for ${productName}`}
          >
            <ImageOff size={23} aria-hidden="true" />
            <span>Image unavailable</span>
          </span>
        ) : (
          <img
            className="ai-product-card__image"
            src={imageUrl}
            alt=""
            loading="lazy"
            onError={() => setFailedImageUrl(imageUrl)}
          />
        )}
      </Link>
      <div className="ai-product-card__body">
        {categoryLabel && (
          <span className="ai-product-card__category">{categoryLabel}</span>
        )}
        <Link className="ai-product-card__name" to={productHref}>
          {productName}
        </Link>
        <div className="ai-product-card__price">
          <strong>{formatCurrency(dailyPrice)}</strong>
          <span>/ day</span>
        </div>
        {(deposit !== null || availableQuantity !== null) && (
          <p className="ai-product-card__estimate">
            {deposit !== null && (
              <>
                Deposit: <strong>{formatCurrency(deposit)}</strong>
              </>
            )}
            {availableQuantity !== null && (
              <span>
                {deposit !== null ? ' · ' : ''}
                {availableQuantity > 0
                  ? `${availableQuantity} available`
                  : 'Currently out of stock'}
              </span>
            )}
          </p>
        )}
      </div>
    </article>
  );
}

export default AssistantProductCard;