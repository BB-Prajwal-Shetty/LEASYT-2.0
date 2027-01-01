import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ImageOff } from 'lucide-react';
import './ProductCard.css';

function selectProductImage(images) {
  if (!Array.isArray(images)) {
    return null;
  }

  const validImages = images.filter(
    (img) => img && typeof img.image_url === 'string' && img.image_url.trim()
  );

  if (validImages.length === 0) {
    return null;
  }

  return validImages.find((img) => img.is_primary) || validImages[0];
}

function ProductCard({ product }) {
  const [failedUrl, setFailedUrl] = useState(null);

  const productName =
    typeof product?.name === 'string' && product.name.trim()
      ? product.name.trim()
      : 'Rental item';
  const categoryName =
    typeof product?.category?.name === 'string'
      ? product.category.name.trim()
      : '';
  const productSlug =
    typeof product?.slug === 'string' && product.slug.trim()
      ? product.slug.trim()
      : product?.id ?? '';

  const primaryImage = selectProductImage(product?.images);
  const imageUrl = primaryImage ? primaryImage.image_url.trim() : '';
  const imageFailed = !imageUrl || failedUrl === imageUrl;

  const rawPrice = product?.daily_rental_price;
  const parsedPrice =
    typeof rawPrice === 'number'
      ? rawPrice
      : typeof rawPrice === 'string' && rawPrice.trim() !== ''
        ? Number(rawPrice)
        : NaN;

  return (
    <Link to={`/products/${productSlug}`} className="product-card">
      <div className="product-image">
        {imageFailed ? (
          <div
            className="product-image-fallback"
            role="img"
            aria-label={`Image unavailable for ${productName}`}
          >
            <ImageOff size={28} aria-hidden="true" />
            <span>Image unavailable</span>
          </div>
        ) : (
          <img
            src={imageUrl}
            alt={primaryImage.alt_text || productName}
            loading="lazy"
            onError={() => setFailedUrl(imageUrl)}
          />
        )}
      </div>
      <div className="product-info">
        {categoryName && (
          <span className="product-category">{categoryName}</span>
        )}
        <h3 className="product-name">{productName}</h3>
        {Number.isFinite(parsedPrice) && (
          <div className="product-meta">
            <span className="product-price">
              ₹{parsedPrice.toLocaleString('en-IN')}
              <span>/day</span>
            </span>
          </div>
        )}
      </div>
    </Link>
  );
}

export default ProductCard;