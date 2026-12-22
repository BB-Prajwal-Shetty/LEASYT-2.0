import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { useEffect, useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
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
  { value: 'catalog', label: 'Catalog order' },
  { value: 'price-asc', label: 'Price: Low to High' },
  { value: 'price-desc', label: 'Price: High to Low' },
  { value: 'name-asc', label: 'Name: A to Z' },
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
  const [searchParams, setSearchParams] = useSearchParams();
  const minPrice = searchParams.get('min') || '';
  const maxPrice = searchParams.get('max') || '';
  const sortParam = searchParams.get('sort') || 'catalog';
  const sortBy = SORT_OPTIONS.some((option) => option.value === sortParam)
    ? sortParam
    : 'catalog';
  const [mobileFilterState, setMobileFilterState] = useState(null);
  const isMobileFiltersOpen =
    mobileFilterState?.category === normalizedSlug && mobileFilterState.open;
  const setIsMobileFiltersOpen = (nextValue) => {
    const currentValue =
      mobileFilterState?.category === normalizedSlug && mobileFilterState.open;
    setMobileFilterState({
      category: normalizedSlug,
      open:
        typeof nextValue === 'function' ? nextValue(currentValue) : nextValue,
    });
  };

  // Scroll to the top whenever the user switches categories.
  useEffect(() => {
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

  const minPriceValue = minPrice === '' ? null : Number(minPrice);
  const maxPriceValue = maxPrice === '' ? null : Number(maxPrice);
  const priceError =
    (minPriceValue !== null &&
      (!Number.isFinite(minPriceValue) || minPriceValue < 0)) ||
    (maxPriceValue !== null &&
      (!Number.isFinite(maxPriceValue) || maxPriceValue < 0))
      ? 'Enter a valid non-negative price.'
      : minPriceValue !== null &&
          maxPriceValue !== null &&
          minPriceValue > maxPriceValue
        ? 'Minimum price cannot exceed maximum price.'
        : '';

  const updateFilter = (key, value) => {
    const nextParams = new URLSearchParams(searchParams);
    if (value === '' || value === 'catalog') {
      nextParams.delete(key);
    } else {
      nextParams.set(key, value);
    }
    setSearchParams(nextParams, { replace: true });
  };

  // Filter and sort only by catalog fields that are available and verifiable.
  const filteredProducts = useMemo(() => {
    if (priceError) return [];

    const matching = categoryProducts.filter((product) => {
      if (minPriceValue !== null && product.pricePerDay < minPriceValue) {
        return false;
      }
      if (maxPriceValue !== null && product.pricePerDay > maxPriceValue) {
        return false;
      }
      return true;
    });

    const sorted = [...matching];
    if (sortBy === 'price-asc') {
      sorted.sort((a, b) => a.pricePerDay - b.pricePerDay);
    } else if (sortBy === 'price-desc') {
      sorted.sort((a, b) => b.pricePerDay - a.pricePerDay);
    } else if (sortBy === 'name-asc') {
      sorted.sort((a, b) => a.name.localeCompare(b.name));
    }

    return sorted;
  }, [
    categoryProducts,
    minPriceValue,
    maxPriceValue,
    priceError,
    sortBy,
  ]);

  const activeFilterCount = useMemo(() => {
    return Number(minPrice !== '') + Number(maxPrice !== '');
  }, [minPrice, maxPrice]);

  const handleClearFilters = () => {
    const nextParams = new URLSearchParams(searchParams);
    nextParams.delete('min');
    nextParams.delete('max');
    nextParams.delete('sort');
    setSearchParams(nextParams, { replace: true });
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
                Explore one of the demo categories below.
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
          <div className="leasyt-hero__content">
            <h1 className="leasyt-hero__title">{category.name}</h1>
            <p className="leasyt-hero__description">
              {category.description}
            </p>
            <p className="leasyt-hero__note">
              Sample catalogue only; product availability is not checked.
            </p>
          </div>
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
            onMinPriceChange={(value) => updateFilter('min', value)}
            onMaxPriceChange={(value) => updateFilter('max', value)}
            priceError={priceError}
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
                  onChange={(event) => updateFilter('sort', event.target.value)}
                >
                  {SORT_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <p className="leasyt-sort-note">
              Popularity and newest sorts need verified activity or date data,
              which this demo catalog does not provide.
            </p>

            {/* Active Filter Chips */}
            {activeFilterCount > 0 && (
              <div className="leasyt-active-chips" aria-label="Active filters">
                {minPrice !== '' && (
                  <button
                    type="button"
                    className="leasyt-chip"
                    onClick={() => updateFilter('min', '')}
                  >
                    <span>Min ₹{Number(minPrice).toLocaleString('en-IN')}</span>
                    <X size={13} aria-hidden="true" />
                  </button>
                )}

                {maxPrice !== '' && (
                  <button
                    type="button"
                    className="leasyt-chip"
                    onClick={() => updateFilter('max', '')}
                  >
                    <span>Max ₹{Number(maxPrice).toLocaleString('en-IN')}</span>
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
                title={priceError ? 'Check your price range' : 'No demo products match your filters'}
                description={
                  priceError ||
                  `Try adjusting your price range or clearing filters to see all ${totalCount} demo products.`
                }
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