import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ChevronRight,
  Home,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import {
  CATEGORIES,
  CATEGORY_LIST,
  PRODUCTS,
} from '../data/categoryData';
import ProductCard from '../components/category/ProductCard';
import FilterControls from '../components/category/FilterControls';
import EmptyState from '../components/category/EmptyState';
import './CategoryPage.css';

const SORT_OPTIONS = [
  { value: 'featured', label: 'Featured' },
  { value: 'price-asc', label: 'Price: Low to High' },
  { value: 'price-desc', label: 'Price: High to Low' },
  { value: 'rating-desc', label: 'Rating: Highest First' },
];
function CategoryLayout({ children }) {
  return (
    <>
      <Header />
      <div className="main-content">
        {children}
      </div>
      <Footer />
      <AIAssistantButton />
    </>
  );
}
function CategoryPage() {
  const { categorySlug } = useParams();
  const normalizedSlug = (categorySlug || '').toLowerCase();
  const category = CATEGORIES[normalizedSlug];

  const [minPrice, setMinPrice] = useState('');
  const [maxPrice, setMaxPrice] = useState('');
  const [minRating, setMinRating] = useState(0);
  const [sortBy, setSortBy] = useState('featured');
  const [isMobileFiltersOpen, setIsMobileFiltersOpen] = useState(false);

  // Reset filters and scroll to top whenever the user switches categories
  useEffect(() => {
    setMinPrice('');
    setMaxPrice('');
    setMinRating(0);
    setSortBy('featured');
    setIsMobileFiltersOpen(false);
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, [normalizedSlug]);

  // All products belonging to the active category
  const categoryProducts = useMemo(() => {
    if (!category) return [];
    return PRODUCTS.filter((item) => item.category === category.slug);
  }, [category]);

  // Price bounds for the slider, rounded cleanly per category
  const priceBounds = useMemo(() => {
    const step = category?.priceStep || 50;
    if (categoryProducts.length === 0) {
      return { min: 0, max: 1000, step };
    }
    const highest = Math.max(
      ...categoryProducts.map((item) => item.pricePerDay)
    );
    return {
      min: 0,
      max: Math.ceil(highest / step) * step,
      step,
    };
  }, [category, categoryProducts]);

  // Apply price filter, rating filter, and sorting
  const filteredProducts = useMemo(() => {
    const parsedMin = minPrice === '' ? null : Number(minPrice);
    const parsedMax = maxPrice === '' ? null : Number(maxPrice);

    const matching = categoryProducts.filter((product) => {
      if (parsedMin !== null && !Number.isNaN(parsedMin) && product.pricePerDay < parsedMin) {
        return false;
      }
      if (parsedMax !== null && !Number.isNaN(parsedMax) && product.pricePerDay > parsedMax) {
        return false;
      }
      if (minRating > 0 && product.rating < minRating) {
        return false;
      }
      return true;
    });

    const sorted = [...matching];
    if (sortBy === 'price-asc') {
      sorted.sort((a, b) => a.pricePerDay - b.pricePerDay);
    } else if (sortBy === 'price-desc') {
      sorted.sort((a, b) => b.pricePerDay - a.pricePerDay);
    } else if (sortBy === 'rating-desc') {
      sorted.sort((a, b) => b.rating - a.rating || a.pricePerDay - b.pricePerDay);
    }

    return sorted;
  }, [categoryProducts, minPrice, maxPrice, minRating, sortBy]);

  const activeFilterCount = useMemo(() => {
    let count = 0;
    if (minPrice !== '') count += 1;
    if (maxPrice !== '') count += 1;
    if (minRating > 0) count += 1;
    return count;
  }, [minPrice, maxPrice, minRating]);

  const handleClearFilters = () => {
    setMinPrice('');
    setMaxPrice('');
    setMinRating(0);
    setSortBy('featured');
  };

  // Fallback for unknown category URLs
  if (!category) {
    return (
    <CategoryLayout>
        <main className="leasyt-category-page">
        <div className="leasyt-container">
            <div className="leasyt-not-found">
            <span className="leasyt-eyebrow">LEASYT Rentals</span>
            <h1>Category not found</h1>
            <p>
                We couldn&apos;t find a category matching &ldquo;{categorySlug}&rdquo;.
                Explore one of our five curated rental categories below.
            </p>
            <div className="leasyt-not-found__links">
                {CATEGORY_LIST.map((item) => (
                <Link
                    key={item.slug}
                    to={`/categories/${item.slug}`}
                    className="leasyt-pill"
                >
                    {item.name}
                </Link>
                ))}
            </div>
            <Link to="/" className="leasyt-not-found__home">
                Back to Home
            </Link>
            </div>
        </div>
        </main>
    </CategoryLayout>
    );
  }

  const totalCount = categoryProducts.length;
  const shownCount = filteredProducts.length;

return (
  <CategoryLayout>
    <main className="leasyt-category-page">
      <div className="leasyt-container">
        {/* Breadcrumb Navigation */}
        <nav className="leasyt-breadcrumb" aria-label="Breadcrumb">
          <ol>
            <li>
              <Link to="/" className="leasyt-breadcrumb__link">
                <Home size={14} aria-hidden="true" />
                <span>Home</span>
              </Link>
            </li>
            <li className="leasyt-breadcrumb__sep" aria-hidden="true">
              <ChevronRight size={14} />
            </li>
            <li aria-current="page" className="leasyt-breadcrumb__current">
              {category.name}
            </li>
          </ol>
        </nav>

        {/* Category Header */}
        <header className="leasyt-hero">
        <h1 className="leasyt-hero__title">{category.name}</h1>
        </header>

        {/* Quick Category Navigation Pills */}
        <nav
          className="leasyt-category-pills"
          aria-label="Browse other categories"
        >
          {CATEGORY_LIST.map((item) => {
            const isActive = item.slug === category.slug;
            return (
              <Link
                key={item.slug}
                to={`/categories/${item.slug}`}
                className={`leasyt-pill ${isActive ? 'is-active' : ''}`}
                aria-current={isActive ? 'page' : undefined}
              >
                {item.name}
              </Link>
            );
          })}
        </nav>

        {/* Main Content: Filters + Product Grid */}
        <section className="leasyt-layout" aria-label={`${category.name} products`}>
          <FilterControls
            priceBounds={priceBounds}
            minPrice={minPrice}
            maxPrice={maxPrice}
            onMinPriceChange={setMinPrice}
            onMaxPriceChange={setMaxPrice}
            minRating={minRating}
            onMinRatingChange={setMinRating}
            onClearFilters={handleClearFilters}
            activeFilterCount={activeFilterCount}
            isOpenOnMobile={isMobileFiltersOpen}
            onCloseMobile={() => setIsMobileFiltersOpen(false)}
          />

          <div className="leasyt-content">
            {/* Toolbar */}
            <div className="leasyt-toolbar">
              <div className="leasyt-toolbar__left">
                <button
                  type="button"
                  className="leasyt-filter-toggle"
                  onClick={() => setIsMobileFiltersOpen((prev) => !prev)}
                  aria-expanded={isMobileFiltersOpen}
                  aria-controls="leasyt-filter-panel"
                >
                  <SlidersHorizontal size={15} aria-hidden="true" />
                  <span>Filters</span>
                  {activeFilterCount > 0 && (
                    <span className="leasyt-filter-toggle__badge">
                      {activeFilterCount}
                    </span>
                  )}
                </button>

                <p className="leasyt-toolbar__count" aria-live="polite">
                  Showing <strong>{shownCount}</strong> of{' '}
                  <strong>{totalCount}</strong>{' '}
                  {totalCount === 1 ? 'demo product' : 'demo products'}
                </p>
              </div>

              <div className="leasyt-sort">
                <label htmlFor="leasyt-sort-select">Sort by</label>
                <select
                  id="leasyt-sort-select"
                  value={sortBy}
                  onChange={(event) => setSortBy(event.target.value)}
                >
                  {SORT_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Active Filter Chips */}
            {activeFilterCount > 0 && (
              <div className="leasyt-active-chips" aria-label="Active filters">
                {minPrice !== '' && (
                  <button
                    type="button"
                    className="leasyt-chip"
                    onClick={() => setMinPrice('')}
                  >
                    <span>Min ₹{Number(minPrice).toLocaleString('en-IN')}</span>
                    <X size={13} aria-hidden="true" />
                  </button>
                )}

                {maxPrice !== '' && (
                  <button
                    type="button"
                    className="leasyt-chip"
                    onClick={() => setMaxPrice('')}
                  >
                    <span>Max ₹{Number(maxPrice).toLocaleString('en-IN')}</span>
                    <X size={13} aria-hidden="true" />
                  </button>
                )}

                {minRating > 0 && (
                  <button
                    type="button"
                    className="leasyt-chip"
                    onClick={() => setMinRating(0)}
                  >
                    <span>{minRating}+ rating</span>
                    <X size={13} aria-hidden="true" />
                  </button>
                )}

                <button
                  type="button"
                  className="leasyt-chip-clear"
                  onClick={handleClearFilters}
                >
                  Clear all
                </button>
              </div>
            )}

            {/* Product Grid or Empty State */}
            {shownCount > 0 ? (
              <div className="leasyt-grid">
                {filteredProducts.map((product) => (
                  <ProductCard key={product.id} product={product} />
                ))}
              </div>
            ) : (
              <EmptyState
                title="No products match your filters"
                description={`We couldn't find any ${category.name.toLowerCase()} matching the selected price or rating criteria. Try adjusting your range or clearing filters to see all ${totalCount} items.`}
                actionLabel="Clear all filters"
                onAction={handleClearFilters}
              />
            )}
          </div>
        </section>
      </div>
      </main>
  </CategoryLayout>
  );
}

export default CategoryPage;