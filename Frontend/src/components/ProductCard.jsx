import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ImageOff } from 'lucide-react';
import './ProductCard.css';

function ProductCard({ product }) {
  const [imageFailed, setImageFailed] = useState(false);

  return (
    <Link to={`/products/${product.id}`} className="product-card">
      <div className="product-image">
        {imageFailed ? (
          <div
            className="product-image-fallback"
            role="img"
            aria-label={`Image unavailable for ${product.name}`}
          >
            <ImageOff size={28} aria-hidden="true" />
            <span>Image unavailable</span>
          </div>
        ) : (
          <img
            src={product.image}
            alt={product.name}
            loading="lazy"
            onError={() => setImageFailed(true)}
          />
        )}
      </div>
      <div className="product-info">
        <span className="product-category">{product.categoryLabel}</span>
        <h3 className="product-name">{product.name}</h3>
        <div className="product-meta">
          <span className="product-price">
            ₹{product.pricePerDay.toLocaleString('en-IN')}<span>/day</span>
          </span>
        </div>
      </div>
    </Link>
  );
}

export default ProductCard;
