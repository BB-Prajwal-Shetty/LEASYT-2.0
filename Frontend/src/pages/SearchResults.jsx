import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowLeft,
  ChevronRight,
  Home,
  Search,
  SearchX,
  X,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import ProductCard from '../components/category/ProductCard';
import { CATEGORY_LIST } from '../data/categoryData';
import { searchProducts } from '../utils/catalog';
import './SearchResults.css';

const SORT_OPTIONS = [
  { value: 'relevance', label: 'Relevance' },
  { value: 'price-asc', label: 'Price: Low to High' },
  { value: 'price-desc', label: 'Price: High to Low' },
  { value: 'name-asc', label: 'Name: A to Z' },
];

function SearchResults() {
  const [searchParams, setSearchParams] = useSearchParams();
  const query = searchParams.get('q') || '';
  return (
    <SearchResultsPage
      key={query}
      query={query}
      searchParams={searchParams}
      setSearchParams={setSearchParams}
    />
  );
}

function SearchResultsPage({ query, searchParams, setSearchParams }) {
  const [queryDraft, setQueryDraft] = useState(query);
  const categoryParam = searchParams.get('category') || '';
  const category = CATEGORY_LIST.find((item) => item.slug === categoryParam)
    ? categoryParam
    : '';
  const minPrice = searchParams.get('min') || '';
  const maxPrice = searchParams.get('max') || '';
  const minPriceValue = minPrice === '' ? null : Number(minPrice);
  const maxPriceValue = maxPrice === '' ? null : Number(maxPrice);
  const sortParam = searchParams.get('sort') || 'relevance';
  const sortBy = SORT_OPTIONS.some((option) => option.value === sortParam)
    ? sortParam
    : 'relevance';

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

  const updateParams = (updates, replace = true) => {
    const nextParams = new URLSearchParams(searchParams);
    Object.entries(updates).forEach(([key, value]) => {
      if (value === null || value === '') nextParams.delete(key);
      else nextParams.set(key, value);
    });
    setSearchParams(nextParams, { replace });
  };

  const handleSearchSubmit = (event) => {
    event.preventDefault();
    const nextQuery = queryDraft.trim();
    updateParams({ q: nextQuery }, false);
    setQueryDraft(nextQuery);
  };

  const matchingProducts = useMemo(
    () => searchProducts(query),
    [query]
  );

  const filteredProducts = useMemo(() => {
    if (priceError) return [];

    const results = matchingProducts.filter((product) => {
      if (category && product.category !== category) return false;
      if (minPriceValue !== null && product.pricePerDay < minPriceValue) {
        return false;
      }
      if (maxPriceValue !== null && product.pricePerDay > maxPriceValue) {
        return false;
      }
      return true;
    });

    if (sortBy === 'price-asc') {
      results.sort((a, b) => a.pricePerDay - b.pricePerDay);
    } else if (sortBy === 'price-desc') {
      results.sort((a, b) => b.pricePerDay - a.pricePerDay);
    } else if (sortBy === 'name-asc') {
      results.sort((a, b) => a.name.localeCompare(b.name));
    }

    return results;
  }, [
    matchingProducts,
    category,
    minPriceValue,
    maxPriceValue,
    priceError,
    sortBy,
  ]);

  const hasQuery = query.trim().length > 0;
  const activeFilterCount =
    Number(Boolean(category)) +
    Number(minPrice !== '') +
    Number(maxPrice !== '');

  const clearSearch = () => {
    updateParams(
      { q: null, category: null, min: null, max: null, sort: null },
      false
    );
    setQueryDraft('');
  };

  const clearFilters = () => {
    updateParams({ category: null, min: null, max: null, sort: null });
  };

  return (
    <div className="search-page">
      <Header />

      <main className="search-main">
        <div className="search-container">
          <nav className="search-breadcrumb" aria-label="Breadcrumb">
            <ol>
              <li>
                <Link to="/" className="search-breadcrumb__link">
                  <Home size={14} aria-hidden="true" />
                  <span>Home</span>
                </Link>
              </li>
              <li className="search-breadcrumb__sep" aria-hidden="true">
                <ChevronRight size={14} />
              </li>
              <li aria-current="page" className="search-breadcrumb__current">
                Search
              </li>
            </ol>
          </nav>

          <header className="search-header">
            <div className="search-header__content">
              <span className="search-eyebrow">
                <Search size={14} aria-hidden="true" />
                <span>Product Search</span>
              </span>
              <h1 className="search-header__title">
                {hasQuery
                  ? `Search results for "${query.trim()}"`
                  : 'Search LEASYT rentals'}
              </h1>
              <p className="search-header__count" aria-live="polite">
                {hasQuery
                  ? `${filteredProducts.length} demo ${
                      filteredProducts.length === 1 ? 'product' : 'products'
                    } found.`
                  : 'Search sample product names, categories, and catalog details.'}
              </p>
            </div>
            <Link to="/" className="search-btn search-btn--secondary">
              <ArrowLeft size={16} aria-hidden="true" />
              <span>Back to Home</span>
            </Link>
          </header>

          <form className="search-query-form" onSubmit={handleSearchSubmit}>
            <label htmlFor="search-results-query">Search the demo catalogue</label>
            <div className="search-query-form__controls">
              <Search size={18} aria-hidden="true" />
              <input
                id="search-results-query"
                type="search"
                value={queryDraft}
                onChange={(event) => setQueryDraft(event.target.value)}
                placeholder="Try a product or category"
                autoComplete="off"
              />
              <button type="submit" className="search-btn search-btn--primary">
                Search
              </button>
              {(query || queryDraft) && (
                <button
                  type="button"
                  className="search-clear-filters"
                  onClick={clearSearch}
                >
                  Clear search
                </button>
              )}
            </div>
          </form>

          <section className="search-controls" aria-label="Filter search results">
            <label>
              Category
              <select
                value={category}
                onChange={(event) =>
                  updateParams({ category: event.target.value })
                }
              >
                <option value="">All categories</option>
                {CATEGORY_LIST.map((item) => (
                  <option key={item.slug} value={item.slug}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Min price per day (₹)
              <input
                type="number"
                min="0"
                value={minPrice}
                onChange={(event) => updateParams({ min: event.target.value })}
              />
            </label>
            <label>
              Max price per day (₹)
              <input
                type="number"
                min="0"
                value={maxPrice}
                onChange={(event) => updateParams({ max: event.target.value })}
              />
            </label>
            <label>
              Sort by
              <select
                value={sortBy}
                onChange={(event) => updateParams({ sort: event.target.value })}
              >
                {SORT_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          </section>

          <p className="search-sort-note">
            Popularity and newest sorts need verified activity or date data,
            which this demo catalog does not provide.
          </p>

          {(activeFilterCount > 0 || sortBy !== 'relevance') && (
            <div className="search-active-filters" aria-live="polite">
              {category && (
                <span className="search-filter-chip">
                  {CATEGORY_LIST.find((item) => item.slug === category)?.name}
                  <button
                    type="button"
                    aria-label="Remove category filter"
                    onClick={() => updateParams({ category: null })}
                  >
                    <X size={14} aria-hidden="true" />
                  </button>
                </span>
              )}
              {minPrice !== '' && (
                <span className="search-filter-chip">
                  Min ₹{minPrice}
                  <button
                    type="button"
                    aria-label="Remove minimum price filter"
                    onClick={() => updateParams({ min: null })}
                  >
                    <X size={14} aria-hidden="true" />
                  </button>
                </span>
              )}
              {maxPrice !== '' && (
                <span className="search-filter-chip">
                  Max ₹{maxPrice}
                  <button
                    type="button"
                    aria-label="Remove maximum price filter"
                    onClick={() => updateParams({ max: null })}
                  >
                    <X size={14} aria-hidden="true" />
                  </button>
                </span>
              )}
              <button
                type="button"
                className="search-clear-filters"
                onClick={clearFilters}
              >
                Clear filters
              </button>
            </div>
          )}

          {priceError && (
            <p className="search-filter-error" role="alert">
              {priceError}
            </p>
          )}

          {filteredProducts.length > 0 ? (
            <section aria-label="Search results">
              <div className="search-grid">
                {filteredProducts.map((product) => (
                  <ProductCard key={product.id} product={product} />
                ))}
              </div>
            </section>
          ) : (
            <section className="search-empty" role="status" aria-live="polite">
              <div className="search-empty__icon" aria-hidden="true">
                {hasQuery ? (
                  <SearchX size={30} strokeWidth={1.6} />
                ) : (
                  <Search size={30} strokeWidth={1.6} />
                )}
              </div>
              <h2 className="search-empty__title">
                {priceError
                  ? 'Check your price range'
                  : hasQuery
                    ? `No demo products found for "${query.trim()}"`
                    : 'Start your search'}
              </h2>
              <p className="search-empty__description">
                {priceError ||
                  (hasQuery
                    ? 'Try another product name or category, or clear filters to see matching demo listings.'
                    : 'Search a product name or browse one of the sample categories below.')}
              </p>
              <div className="search-empty__categories">
                {CATEGORY_LIST.map((item) => (
                  <Link
                    key={item.slug}
                    to={`/categories/${item.slug}`}
                    className="search-category-chip"
                  >
                    {item.name}
                  </Link>
                ))}
              </div>
              {hasQuery && (
                <button
                  type="button"
                  className="search-btn search-btn--primary"
                  onClick={clearSearch}
                >
                  Clear search
                </button>
              )}
            </section>
          )}
        </div>
      </main>

      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default SearchResults;
