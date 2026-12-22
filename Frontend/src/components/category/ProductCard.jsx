import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BookOpen,
  Briefcase,
  Gem,
  Shirt,
  Smartphone,
} from 'lucide-react';
import './ProductCard.css';

const CATEGORY_ICONS = {
  books: BookOpen,
  costumes: Shirt,
  jewellery: Gem,
  gadgets: Smartphone,
  accessories: Briefcase,
};

function ProductCard({ product }) {
  const [imageFailed, setImageFailed] = useState(false);
  const FallbackIcon = CATEGORY_ICONS[product.category] || Briefcase;

  return (
    <Link
      to={`/products/${product.id}`}
      className="leasyt-card"
      aria-label={`View details for ${product.name}`}
    >
      <div className="leasyt-card__media">
        {imageFailed ? (
          <div className="leasyt-card__fallback" aria-label={product.name}>
            <FallbackIcon size={32} strokeWidth={1.5} aria-hidden="true" />
            <span>{product.categoryLabel}</span>
          </div>
        ) : (
          <img
            src={product.image}
            alt={product.name}
            className="leasyt-card__image"
            loading="lazy"
            onError={() => setImageFailed(true)}
          />
        )}
      </div>

      <div className="leasyt-card__body">
        <span className="leasyt-card__category">{product.categoryLabel}</span>
        <h3 className="leasyt-card__title">{product.name}</h3>

        <div className="leasyt-card__footer">
          <div className="leasyt-card__price">
            <span className="leasyt-card__amount">
              ₹{product.pricePerDay.toLocaleString('en-IN')}
            </span>
            <span className="leasyt-card__unit">/ day</span>
          </div>
          <span className="leasyt-card__availability">Demo listing</span>
        </div>
      </div>
    </Link>
  );
}

export default ProductCard;