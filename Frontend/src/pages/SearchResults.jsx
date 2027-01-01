import { useEffect, useMemo, useState } from 'react';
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
import { apiRequest } from '../services/api';
import './SearchResults.css';

const MAX_PAGE_LIMIT = 100;

const SORT_OPTIONS = [
  { value: 'relevance', label: 'Relevance' },
  { value: 'price-asc', label: 'Price: Low to High' },
  { value: 'price-desc', label: 'Price: High to Low' },
  { value: 'name-asc', label: 'Name: A to Z' },
];

function getDailyPrice(product) {
  const rawPrice = product?.daily_rental_price;
  if (typeof rawPrice === 'number') {
    return Number.isFinite(rawPrice) ? rawPrice : null;
  }
  if (typeof rawPrice === 'string' && rawPrice.trim() !== '') {
    const parsed = Number(rawPrice);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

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
  const trimmedQuery = query.trim();
  const hasQuery = trimmedQuery.length > 0;

  const [queryDraft, setQueryDraft] = useState(query);
  const [matchingProducts, setMatchingProducts] = useState([]);
  const [isLoading, setIsLoading] = useState(hasQuery);
  const [error, setError] = useState(null);
  const [retryCount, setRetryCount] = useState(0);

  const category = searchParams.get('category') || '';
  const minPrice = searchParams.get('min') || '';
  const maxPrice = searchParams.get('max') || '';
  const minPriceValue = minPrice === '' ? null : Number(minPrice);
  const maxPriceValue = maxPrice === '' ? null : Number(maxPrice);
  const sortParam = searchParams.get('sort') || 'relevance';
  const sortBy = SORT_OPTIONS.some((option) => option.value === sortParam)
    ? sortParam
    : 'relevance';

  useEffect(() => {
    if (!hasQuery) {
      setMatchingProducts([]);
      setIsLoading(false);
      setError(null);
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function fetchMatchingProducts() {
      setIsLoading(true);
      setError(null);

      try {
        const firstParams = new URLSearchParams({
          search: trimmedQuery,
          skip: '0',
          limit: String(MAX_PAGE_LIMIT),
        });

        const firstPage = await apiRequest(
          `/products?${firstParams.toString()}`,
          { signal: controller.signal }
        );

        if (!isActive || controller.signal.aborted) {
          return;
        }

        const firstItems = Array.isArray(firstPage?.items)
          ? firstPage.items
          : [];
        const total =
          typeof firstPage?.total === 'number' &&
          Number.isFinite(firstPage.total)
            ? Math.max(0, firstPage.total)
            : firstItems.length;

        let allItems = firstItems;

        if (total > firstItems.length && firstItems.length > 0) {
          const step =
  Number.isInteger(firstPage?.limit) && firstPage.limit > 0
    ? firstPage.limit
    : MAX_PAGE_LIMIT;
          const remainingOffsets = [];
          for (let offset = step; offset < total; offset += step) {
            remainingOffsets.push(offset);
          }

          const remainingPages = await Promise.all(
            remainingOffsets.map((offset) => {
              const pageParams = new URLSearchParams({
                search: trimmedQuery,
                skip: String(offset),
                limit: String(MAX_PAGE_LIMIT),
              });
              return apiRequest(`/products?${pageParams.toString()}`, {
                signal: controller.signal,
              });
            })
          );

          if (!isActive || controller.signal.aborted) {
            return;
          }

          const combined = [...firstItems];
          remainingPages.forEach((page) => {
            if (Array.isArray(page?.items)) {
              combined.push(...page.items);
            }
          });

          const seenKeys = new Set();
          allItems = combined.filter((item) => {
            const key = item?.id ?? item?.slug;
            if (!key || seenKeys.has(key)) {
              return false;
            }
            seenKeys.add(key);
            return true;
          });
        }

        setMatchingProducts(allItems);
      } catch (err) {
        if (
          !isActive ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        setMatchingProducts([]);
        setError(
          err instanceof Error && err.message
            ? err.message
            : 'Unable to load search results right now.'
        );
      } finally {
        if (isActive && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    fetchMatchingProducts();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [trimmedQuery, hasQuery, retryCount]);

  const availableCategories = useMemo(() => {
    const categoriesBySlug = new Map();
    matchingProducts.forEach((product) => {
      const slug = product?.category?.slug;
      const name = product?.category?.name;
      if (
        typeof slug === 'string' &&
        slug.trim() &&
        typeof name === 'string' &&
        name.trim()
      ) {
        if (!categoriesBySlug.has(slug)) {
          categoriesBySlug.set(slug, { slug: slug.trim(), name: name.trim() });
        }
      }
    });

    return Array.from(categoriesBySlug.values()).sort((a, b) =>
      a.name.localeCompare(b.name)
    );
  }, [matchingProducts]);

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

  const handleRetry = () => {
    setRetryCount((count) => count + 1);
  };

  const filteredProducts = useMemo(() => {
    if (priceError) return [];

    const results = matchingProducts.filter((product) => {
      if (category && product?.category?.slug !== category) {
        return false;
      }

      const dailyPrice = getDailyPrice(product);
      if (minPriceValue !== null) {
        if (dailyPrice === null || dailyPrice < minPriceValue) {
          return false;
        }
      }
      if (maxPriceValue !== null) {
        if (dailyPrice === null || dailyPrice > maxPriceValue) {
          return false;
        }
      }
      return true;
    });

    if (sortBy === 'price-asc') {
      results.sort((a, b) => {
        const priceA = getDailyPrice(a) ?? Number.POSITIVE_INFINITY;
        const priceB = getDailyPrice(b) ?? Number.POSITIVE_INFINITY;
        return priceA - priceB;
      });
    } else if (sortBy === 'price-desc') {
      results.sort((a, b) => {
        const priceA = getDailyPrice(a) ?? Number.NEGATIVE_INFINITY;
        const priceB = getDailyPrice(b) ?? Number.NEGATIVE_INFINITY;
        return priceB - priceA;
      });
    } else if (sortBy === 'name-asc') {
      results.sort((a, b) => (a.name || '').localeCompare(b.name || ''));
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

  const activeCategoryName =
    availableCategories.find((item) => item.slug === category)?.name || category;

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

  const headerCountText = (() => {
    if (!hasQuery) {
      return 'Search product names and descriptions.';
    }
    if (isLoading) {
      return 'Searching products...';
    }
    if (error) {
      return 'Unable to load search results.';
    }
    if (
      matchingProducts.length > 0 &&
      filteredProducts.length !== matchingProducts.length
    ) {
      return `Showing ${filteredProducts.length} of ${matchingProducts.length} matching ${
        matchingProducts.length === 1 ? 'product' : 'products'
      }.`;
    }
    return `${filteredProducts.length} ${
      filteredProducts.length === 1 ? 'product' : 'products'
    } found.`;
  })();

  const hasFiltersApplied = activeFilterCount > 0 || sortBy !== 'relevance';
  const hasMatchesBeforeFilters = matchingProducts.length > 0;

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
                  ? `Search results for "${trimmedQuery}"`
                  : 'Search LEASYT rentals'}
              </h1>
              <p className="search-header__count" aria-live="polite">
                {headerCountText}
              </p>
            </div>
            <Link to="/" className="search-btn search-btn--secondary">
              <ArrowLeft size={16} aria-hidden="true" />
              <span>Back to Home</span>
            </Link>
          </header>

          <form className="search-query-form" onSubmit={handleSearchSubmit}>
            <label htmlFor="search-results-query">Search the rental catalogue</label>
            <div className="search-query-form__controls">
              <Search size={18} aria-hidden="true" />
              <input
                id="search-results-query"
                type="search"
                value={queryDraft}
                onChange={(event) => setQueryDraft(event.target.value)}
                placeholder="Try a product name or keyword"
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
                {category &&
                  !availableCategories.some(
                    (item) => item.slug === category
                  ) && <option value={category}>{category}</option>}
                {availableCategories.map((item) => (
                  <option key={item.slug} value={item.slug}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Min price per day (â‚¹)
              <input
                type="number"
                min="0"
                value={minPrice}
                onChange={(event) => updateParams({ min: event.target.value })}
              />
            </label>
            <label>
              Max price per day (â‚¹)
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
            Category, price filters, and sorting apply to the matching search
            results.
          </p>

          {hasFiltersApplied && (
            <div className="search-active-filters" aria-live="polite">
              {category && (
                <span className="search-filter-chip">
                  {activeCategoryName}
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
                  Min â‚¹{minPrice}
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
                  Max â‚¹{maxPrice}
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

          {hasQuery && isLoading ? (
            <section className="search-empty" role="status" aria-live="polite">
              <div className="search-empty__icon" aria-hidden="true">
                <Search size={30} strokeWidth={1.6} />
              </div>
              <h2 className="search-empty__title">Searching catalogue...</h2>
              <p className="search-empty__description">
                Looking for products matching &ldquo;{trimmedQuery}&rdquo;.
              </p>
            </section>
          ) : hasQuery && error ? (
            <section className="search-empty" role="alert">
              <div className="search-empty__icon" aria-hidden="true">
                <SearchX size={30} strokeWidth={1.6} />
              </div>
              <h2 className="search-empty__title">
                Unable to load search results
              </h2>
              <p className="search-empty__description">{error}</p>
              <button
                type="button"
                className="search-btn search-btn--primary"
                onClick={handleRetry}
              >
                Retry
              </button>
            </section>
          ) : filteredProducts.length > 0 ? (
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
                  : !hasQuery
                    ? 'Start your search'
                    : hasMatchesBeforeFilters
                      ? 'No products match your filters'
                      : `No products found for "${trimmedQuery}"`}
              </h2>
              <p className="search-empty__description">
                {priceError ||
                  (!hasQuery
                    ? 'Enter a product name or keyword above to search the rental catalogue.'
                    : hasMatchesBeforeFilters
                      ? 'Try adjusting your category or price filters, or clear filters to see all matching products.'
                      : 'Try another product name or keyword, or clear your search.')}
              </p>
              {availableCategories.length > 0 && (
                <div className="search-empty__categories">
                  {availableCategories.map((item) => (
                    <Link
                      key={item.slug}
                      to={`/categories/${item.slug}`}
                      className="search-category-chip"
                    >
                      {item.name}
                    </Link>
                  ))}
                </div>
              )}
              {hasQuery &&
                (hasMatchesBeforeFilters && hasFiltersApplied ? (
                  <button
                    type="button"
                    className="search-btn search-btn--primary"
                    onClick={clearFilters}
                  >
                    Clear filters
                  </button>
                ) : (
                  <button
                    type="button"
                    className="search-btn search-btn--primary"
                    onClick={clearSearch}
                  >
                    Clear search
                  </button>
                ))}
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