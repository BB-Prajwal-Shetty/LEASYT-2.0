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

  const categorySlug = product.category?.slug || '';
  const categoryName = product.category?.name || '';
  const FallbackIcon = CATEGORY_ICONS[categorySlug] || Briefcase;

  const primaryImage = selectProductImage(product.images);
  const imageUrl = primaryImage ? primaryImage.image_url.trim() : '';
  const imageFailed = !imageUrl || failedUrl === imageUrl;

  const rawPrice = product.daily_rental_price;
  const parsedPrice =
    typeof rawPrice === 'number'
      ? rawPrice
      : typeof rawPrice === 'string' && rawPrice.trim() !== ''
        ? Number(rawPrice)
        : NaN;

  return (
    <Link
      to={`/products/${product.slug}`}
      className="leasyt-card"
      aria-label={`View details for ${product.name}`}
    >
      <div className="leasyt-card__media">
        {imageFailed ? (
          <div className="leasyt-card__fallback" aria-label={product.name}>
            <FallbackIcon size={32} strokeWidth={1.5} aria-hidden="true" />
            {categoryName && <span>{categoryName}</span>}
          </div>
        ) : (
          <img
            src={imageUrl}
            alt={primaryImage.alt_text || product.name}
            className="leasyt-card__image"
            loading="lazy"
            onError={() => setFailedUrl(imageUrl)}
          />
        )}
      </div>

      <div className="leasyt-card__body">
        {categoryName && (
          <span className="leasyt-card__category">{categoryName}</span>
        )}
        <h3 className="leasyt-card__title">{product.name}</h3>

        {Number.isFinite(parsedPrice) && (
          <div className="leasyt-card__footer">
            <div className="leasyt-card__price">
              <span className="leasyt-card__amount">
                ₹{parsedPrice.toLocaleString('en-IN')}
              </span>
              <span className="leasyt-card__unit">/ day</span>
            </div>
          </div>
        )}
      </div>
    </Link>
  );
}

export default ProductCard;