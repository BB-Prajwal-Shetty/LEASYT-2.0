import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiRequest } from '../services/api';
import './CategoryGrid.css';

const categoryImages = {
  books: 'https://images.unsplash.com/photo-1495446815901-a7297e633e8d?w=400&q=80',
  costumes: 'https://images.unsplash.com/photo-1509631179647-0177331693ae?w=400&q=80',
  jewellery: 'https://images.unsplash.com/photo-1515562141207-7a88fb7ce338?w=400&q=80',
  gadgets: 'https://images.unsplash.com/photo-1468495244123-6c6c332eeece?w=400&q=80',
  accessories: 'https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=400&q=80',
};

const statusBoxStyle = {
  textAlign: 'center',
  padding: 'var(--space-lg, 1.5rem)',
  color: 'var(--color-text-light, #64748b)',
};

const retryButtonStyle = {
  marginTop: 'var(--space-md, 1rem)',
  padding: '0.5rem 1.25rem',
  borderRadius: 'var(--radius-md, 8px)',
  border: '1px solid var(--color-grey-border, #e2e8f0)',
  backgroundColor: 'var(--color-white, #ffffff)',
  color: 'var(--color-navy, #1e293b)',
  fontWeight: 'var(--font-weight-semibold, 600)',
  cursor: 'pointer',
};

function CategoryGrid() {
  const [categories, setCategories] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let isActive = true;

    async function loadCategories() {
      setIsLoading(true);
      setError(null);

      try {
        const data = await apiRequest('/categories', {
          signal: controller.signal,
        });

        if (!isActive || controller.signal.aborted) {
          return;
        }

        setCategories(Array.isArray(data) ? data : []);
      } catch (err) {
        if (
          !isActive ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        setError(
          err instanceof Error && err.message
            ? err.message
            : 'Unable to load categories right now.'
        );
      } finally {
        if (isActive && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadCategories();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [retryCount]);

  const handleRetry = () => {
    setRetryCount((count) => count + 1);
  };

  const handleImageError = (event, fallbackSrc) => {
    const img = event.currentTarget;
    if (fallbackSrc && !img.dataset.fallbackApplied && img.src !== fallbackSrc) {
      img.dataset.fallbackApplied = 'true';
      img.src = fallbackSrc;
      return;
    }
    img.style.display = 'none';
  };

  return (
    <section className="section categories">
      <div className="container">
        <h2 className="section-title">Browse by Category</h2>
        <p className="section-subtitle">
          Find the perfect item for your occasion from our curated collection
        </p>

        {isLoading && (
          <div style={statusBoxStyle} role="status" aria-live="polite">
            <p>Loading categories...</p>
          </div>
        )}

        {!isLoading && error && (
          <div style={statusBoxStyle} role="alert">
            <p>{error}</p>
            <button
              type="button"
              onClick={handleRetry}
              style={retryButtonStyle}
            >
              Retry
            </button>
          </div>
        )}

        {!isLoading && !error && categories.length === 0 && (
          <div style={statusBoxStyle} role="status">
            <p>No categories available right now.</p>
          </div>
        )}

        {!isLoading && !error && categories.length > 0 && (
          <div className="category-grid">
            {categories.map((category) => {
              const fallbackImage = categoryImages[category.slug];
              const imageSrc =
                typeof category.image_url === 'string' &&
                category.image_url.trim()
                  ? category.image_url.trim()
                  : fallbackImage;

              return (
                <Link
                  key={category.id ?? category.slug}
                  to={`/categories/${category.slug}`}
                  className="category-card"
                >
                  <div className="category-image">
                    {imageSrc && (
                      <img
                        src={imageSrc}
                        alt={category.name}
                        loading="lazy"
                        onError={(event) =>
                          handleImageError(event, fallbackImage)
                        }
                      />
                    )}
                  </div>
                  <div className="category-info">
                    <h3>{category.name}</h3>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}

export default CategoryGrid;