import { useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Home } from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { apiRequest } from '../services/api';
import ProductCard from '../components/category/ProductCard';
import EmptyState from '../components/category/EmptyState';
import './CategoryPage.css';

const PAGE_SIZE = 12;

const stateBoxStyle = {
  padding: '40px 24px',
  textAlign: 'center',
  border: '1px solid var(--leasyt-border)',
  borderRadius: '14px',
  backgroundColor: 'var(--leasyt-surface)',
  color: 'var(--leasyt-text-muted)',
};

const retryButtonStyle = {
  marginTop: '16px',
  padding: '9px 18px',
  borderRadius: '9px',
  border: '1px solid var(--leasyt-button-primary)',
  backgroundColor: 'var(--leasyt-button-primary)',
  color: '#ffffff',
  fontFamily: 'inherit',
  fontSize: '0.88rem',
  fontWeight: 600,
  cursor: 'pointer',
};

const paginationNavStyle = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  flexWrap: 'wrap',
  gap: '12px',
  marginTop: '8px',
  padding: '12px 16px',
  border: '1px solid var(--leasyt-border)',
  borderRadius: '14px',
  backgroundColor: 'var(--leasyt-surface)',
  boxShadow: 'var(--leasyt-shadow-sm)',
};

const paginationGroupStyle = {
  display: 'flex',
  alignItems: 'center',
  flexWrap: 'wrap',
  gap: '6px',
};

function getPaginationButtonStyle(isActive, isDisabled) {
  return {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: '4px',
    minWidth: '36px',
    height: '36px',
    padding: '0 12px',
    border: '1px solid',
    borderColor: isActive
      ? 'var(--leasyt-button-primary)'
      : 'var(--leasyt-border)',
    borderRadius: '9px',
    backgroundColor: isActive
      ? 'var(--leasyt-button-primary)'
      : 'var(--leasyt-surface)',
    color: isActive
      ? '#ffffff'
      : isDisabled
        ? 'var(--leasyt-text-subtle)'
        : 'var(--leasyt-text-primary)',
    fontFamily: 'inherit',
    fontSize: '0.85rem',
    fontWeight: isActive ? 600 : 500,
    cursor: isDisabled ? 'not-allowed' : 'pointer',
    opacity: isDisabled ? 0.55 : 1,
  };
}

function getPageItems(currentPage, totalPages) {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, index) => index + 1);
  }

  const pages = [1];
  const windowStart = Math.max(2, currentPage - 1);
  const windowEnd = Math.min(totalPages - 1, currentPage + 1);

  if (windowStart > 2) {
    pages.push('ellipsis-start');
  }

  for (let page = windowStart; page <= windowEnd; page += 1) {
    pages.push(page);
  }

  if (windowEnd < totalPages - 1) {
    pages.push('ellipsis-end');
  }

  pages.push(totalPages);
  return pages;
}

function CategoryLayout({ children }) {
  return (
    <>
      <Header />
      <div className="main-content">{children}</div>
      <Footer />
      <AIAssistantButton />
    </>
  );
}

function CategoryPage() {
  const { categorySlug } = useParams();
  const normalizedSlug = (categorySlug || '').trim().toLowerCase();
  const [searchParams, setSearchParams] = useSearchParams();

  const rawPage = searchParams.get('page');
  const parsedPage = rawPage ? Number.parseInt(rawPage, 10) : 1;
  const currentPage =
    Number.isFinite(parsedPage) && parsedPage >= 1 ? parsedPage : 1;

  const [category, setCategory] = useState(null);
  const [categoryList, setCategoryList] = useState([]);
  const [categoryLoading, setCategoryLoading] = useState(true);
  const [categoryError, setCategoryError] = useState(null);
  const [notFound, setNotFound] = useState(false);

  const [products, setProducts] = useState([]);
  const [totalProducts, setTotalProducts] = useState(0);
  const [productsLoading, setProductsLoading] = useState(true);
  const [productsError, setProductsError] = useState(null);

  const [retryCount, setRetryCount] = useState(0);

  // Scroll to the top whenever the user switches categories or pages.
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, [normalizedSlug, currentPage]);

  // Fetch active category details and navigation pills.
  useEffect(() => {
    if (!normalizedSlug) {
      setCategory(null);
      setCategoryLoading(false);
      setCategoryError(null);
      setNotFound(true);
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function loadCategory() {
      setCategoryLoading(true);
      setCategoryError(null);
      setNotFound(false);
      setCategory(null);

      const [categoryResult, listResult] = await Promise.allSettled([
        apiRequest(`/categories/${encodeURIComponent(normalizedSlug)}`, {
          signal: controller.signal,
        }),
        apiRequest('/categories', {
          signal: controller.signal,
        }),
      ]);

      if (!isActive || controller.signal.aborted) {
        return;
      }

      if (
        listResult.status === 'fulfilled' &&
        Array.isArray(listResult.value)
      ) {
        setCategoryList(listResult.value);
      }

      if (categoryResult.status === 'fulfilled') {
        if (categoryResult.value && typeof categoryResult.value === 'object') {
          setCategory(categoryResult.value);
        } else {
          setNotFound(true);
        }
      } else {
        const err = categoryResult.reason;
        if (err?.name === 'AbortError') {
          return;
        }
        if (err?.status === 404) {
          setNotFound(true);
        } else {
          setCategoryError(
            err instanceof Error && err.message
              ? err.message
              : 'Unable to load category details right now.'
          );
        }
      }

      setCategoryLoading(false);
    }

    loadCategory();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [normalizedSlug, retryCount]);

  // Fetch paginated products for the current category.
  useEffect(() => {
    if (!normalizedSlug || notFound || categoryError) {
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function loadProducts() {
      setProductsLoading(true);
      setProductsError(null);
      setProducts([]);

      const skip = (currentPage - 1) * PAGE_SIZE;
      const query = new URLSearchParams({
        category_slug: normalizedSlug,
        skip: String(skip),
        limit: String(PAGE_SIZE),
      });

      try {
        const data = await apiRequest(`/products?${query.toString()}`, {
          signal: controller.signal,
        });

        if (!isActive || controller.signal.aborted) {
          return;
        }

        const items = Array.isArray(data?.items) ? data.items : [];
        const total =
          typeof data?.total === 'number' && Number.isFinite(data.total)
            ? Math.max(0, data.total)
            : items.length;

        setProducts(items);
        setTotalProducts(total);
      } catch (err) {
        if (
          !isActive ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        setProducts([]);
        setTotalProducts(0);
        setProductsError(
          err instanceof Error && err.message
            ? err.message
            : 'Unable to load products right now.'
        );
      } finally {
        if (isActive && !controller.signal.aborted) {
          setProductsLoading(false);
        }
      }
    }

    loadProducts();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [normalizedSlug, currentPage, retryCount, notFound, categoryError]);

  const totalPages = Math.max(1, Math.ceil(totalProducts / PAGE_SIZE));

  // Clamp out-of-range page numbers while preserving unrelated query params.
  useEffect(() => {
    if (
      !productsLoading &&
      !productsError &&
      totalProducts > 0 &&
      currentPage > totalPages
    ) {
      const nextParams = new URLSearchParams(searchParams);
      if (totalPages === 1) {
        nextParams.delete('page');
      } else {
        nextParams.set('page', String(totalPages));
      }
      setSearchParams(nextParams, { replace: true });
    }
  }, [
    productsLoading,
    productsError,
    totalProducts,
    currentPage,
    totalPages,
    searchParams,
    setSearchParams,
  ]);

  const handleRetry = () => {
    setRetryCount((count) => count + 1);
  };

  const handlePageChange = (nextPage) => {
    if (
      nextPage < 1 ||
      nextPage > totalPages ||
      nextPage === currentPage ||
      productsLoading
    ) {
      return;
    }

    const nextParams = new URLSearchParams(searchParams);
    if (nextPage === 1) {
      nextParams.delete('page');
    } else {
      nextParams.set('page', String(nextPage));
    }
    setSearchParams(nextParams);
  };

  if (categoryLoading) {
    return (
      <CategoryLayout>
        <main className="leasyt-category-page">
          <div className="leasyt-container">
            <div style={stateBoxStyle} role="status" aria-live="polite">
              <p>Loading category...</p>
            </div>
          </div>
        </main>
      </CategoryLayout>
    );
  }

  if (categoryError) {
    return (
      <CategoryLayout>
        <main className="leasyt-category-page">
          <div className="leasyt-container">
            <div style={stateBoxStyle} role="alert">
              <p>{categoryError}</p>
              <button
                type="button"
                onClick={handleRetry}
                style={retryButtonStyle}
              >
                Retry
              </button>
            </div>
          </div>
        </main>
      </CategoryLayout>
    );
  }

  if (notFound || !category) {
    return (
      <CategoryLayout>
        <main className="leasyt-category-page">
          <div className="leasyt-container">
            <div className="leasyt-not-found">
              <span className="leasyt-eyebrow">LEASYT Rentals</span>
              <h1>Category not found</h1>
              <p>
                We couldn&apos;t find a category matching &ldquo;{categorySlug}&rdquo;.
                {categoryList.length > 0
                  ? ' Explore one of the available categories below.'
                  : ''}
              </p>
              {categoryList.length > 0 && (
                <div className="leasyt-not-found__links">
                  {categoryList.map((item) => (
                    <Link
                      key={item.id ?? item.slug}
                      to={`/categories/${item.slug}`}
                      className="leasyt-pill"
                    >
                      {item.name}
                    </Link>
                  ))}
                </div>
              )}
              <Link to="/" className="leasyt-not-found__home">
                Back to Home
              </Link>
            </div>
          </div>
        </main>
      </CategoryLayout>
    );
  }

  const skip = (currentPage - 1) * PAGE_SIZE;
  const rangeStart = totalProducts === 0 ? 0 : skip + 1;
  const rangeEnd = totalProducts === 0 ? 0 : Math.min(skip + products.length, totalProducts);
  const pageItems = getPageItems(currentPage, totalPages);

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
              {category.description && (
                <p className="leasyt-hero__description">
                  {category.description}
                </p>
              )}
            </div>
          </header>

          {/* Quick Category Navigation Pills */}
          {categoryList.length > 0 && (
            <nav
              className="leasyt-category-pills"
              aria-label="Browse other categories"
            >
              {categoryList.map((item) => {
                const isActive = item.slug === category.slug;
                return (
                  <Link
                    key={item.id ?? item.slug}
                    to={`/categories/${item.slug}`}
                    className={`leasyt-pill ${isActive ? 'is-active' : ''}`}
                    aria-current={isActive ? 'page' : undefined}
                  >
                    {item.name}
                  </Link>
                );
              })}
            </nav>
          )}

          {/* Main Content: Toolbar + Product Grid */}
          <section
            className="leasyt-layout"
            aria-label={`${category.name} products`}
            style={{ gridTemplateColumns: 'minmax(0, 1fr)' }}
          >
            <div className="leasyt-content">
              {/* Toolbar */}
              <div className="leasyt-toolbar">
                <div className="leasyt-toolbar__left">
                  <p className="leasyt-toolbar__count" aria-live="polite">
                    {productsLoading ? (
                      'Loading products...'
                    ) : productsError ? (
                      'Unable to load products'
                    ) : totalProducts === 0 ? (
                      <>
                        Showing <strong>0</strong> products
                      </>
                    ) : (
                      <>
                        Showing{' '}
                        <strong>
                          {rangeStart}&ndash;{rangeEnd}
                        </strong>{' '}
                        of <strong>{totalProducts}</strong>{' '}
                        {totalProducts === 1 ? 'product' : 'products'}
                      </>
                    )}
                  </p>
                </div>

                {!productsLoading && !productsError && totalProducts > 0 && (
                  <p className="leasyt-toolbar__count">
                    Page <strong>{currentPage}</strong> of{' '}
                    <strong>{totalPages}</strong>
                  </p>
                )}
              </div>

              {/* Product Grid, Loading, Error, or Empty State */}
              {productsLoading ? (
                <div style={stateBoxStyle} role="status" aria-live="polite">
                  <p>Loading products...</p>
                </div>
              ) : productsError ? (
                <div style={stateBoxStyle} role="alert">
                  <p>{productsError}</p>
                  <button
                    type="button"
                    onClick={handleRetry}
                    style={retryButtonStyle}
                  >
                    Retry
                  </button>
                </div>
              ) : products.length > 0 ? (
                <>
                  <div className="leasyt-grid">
                    {products.map((product) => (
                      <ProductCard key={product.id} product={product} />
                    ))}
                  </div>

                  {totalPages > 1 && (
                    <nav aria-label="Pagination" style={paginationNavStyle}>
                      <span className="leasyt-toolbar__count">
                        Page <strong>{currentPage}</strong> of{' '}
                        <strong>{totalPages}</strong>
                      </span>

                      <div style={paginationGroupStyle}>
                        <button
                          type="button"
                          onClick={() => handlePageChange(currentPage - 1)}
                          disabled={currentPage <= 1 || productsLoading}
                          style={getPaginationButtonStyle(
                            false,
                            currentPage <= 1 || productsLoading
                          )}
                        >
                          <ChevronLeft size={15} aria-hidden="true" />
                          <span>Previous</span>
                        </button>

                        {pageItems.map((item) =>
                          typeof item === 'number' ? (
                            <button
                              key={item}
                              type="button"
                              onClick={() => handlePageChange(item)}
                              aria-current={
                                item === currentPage ? 'page' : undefined
                              }
                              style={getPaginationButtonStyle(
                                item === currentPage,
                                false
                              )}
                            >
                              {item}
                            </button>
                          ) : (
                            <span
                              key={item}
                              aria-hidden="true"
                              style={{
                                padding: '0 4px',
                                color: 'var(--leasyt-text-subtle)',
                              }}
                            >
                              &hellip;
                            </span>
                          )
                        )}

                        <button
                          type="button"
                          onClick={() => handlePageChange(currentPage + 1)}
                          disabled={currentPage >= totalPages || productsLoading}
                          style={getPaginationButtonStyle(
                            false,
                            currentPage >= totalPages || productsLoading
                          )}
                        >
                          <span>Next</span>
                          <ChevronRight size={15} aria-hidden="true" />
                        </button>
                      </div>
                    </nav>
                  )}
                </>
              ) : (
                <EmptyState
                  title="No products in this category"
                  description={`There are currently no rental listings in ${category.name}.`}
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