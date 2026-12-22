import { Link } from 'react-router-dom';
import { Star } from 'lucide-react';
import './ProductCard.css';

function ProductCard({ product }) {
  return (
    <Link to={`/products/${product.id}`} className="product-card">
      <div className="product-image">
        <img src={product.image} alt={product.name} loading="lazy" />
        {product.badge && <span className="product-badge">Demo pick</span>}
      </div>
      <div className="product-info">
        <span className="product-category">{product.categoryLabel}</span>
        <h3 className="product-name">{product.name}</h3>
        <div className="product-meta">
          <div className="product-rating">
            <Star size={14} fill="currentColor" />
            <span>Sample {product.rating}</span>
          </div>
          <span className="product-price">
            ₹{product.pricePerDay.toLocaleString('en-IN')}<span>/day</span>
          </span>
        </div>
      </div>
    </Link>
  );
}

export default ProductCard;
