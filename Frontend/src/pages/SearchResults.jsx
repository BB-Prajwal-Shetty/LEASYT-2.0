import { useMemo } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowLeft,
  ChevronRight,
  Home,
  Search,
  SearchX,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import ProductCard from '../components/category/ProductCard';
import { CATEGORY_LIST, PRODUCTS } from '../data/categoryData';
import './SearchResults.css';

function SearchResults() {
  const [searchParams] = useSearchParams();
  const rawQuery = searchParams.get('q') || '';
  const trimmedQuery = rawQuery.trim();

  const matchingProducts = useMemo(() => {
    if (!trimmedQuery) {
      return [];
    }

    const normalizedQuery = trimmedQuery.toLowerCase();

    return PRODUCTS.filter((product) => {
      const nameMatch = product.name.toLowerCase().includes(normalizedQuery);
      const categoryMatch = product.category
        .toLowerCase()
        .includes(normalizedQuery);
      const labelMatch = product.categoryLabel
        .toLowerCase()
        .includes(normalizedQuery);

      return nameMatch || categoryMatch || labelMatch;
    });
  }, [trimmedQuery]);

  const resultCount = matchingProducts.length;
  const hasQuery = trimmedQuery.length > 0;

  return (
    <div className="search-page">
      <Header />

      <main className="search-main">
        <div className="search-container">
          {/* Breadcrumb */}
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

          {/* Page Header */}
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
                {hasQuery
                  ? `${resultCount} ${
                      resultCount === 1 ? 'product' : 'products'
                    } found across all categories.`
                  : 'Enter a product name or category in the search bar to find rentals.'}
              </p>
            </div>

            <Link to="/" className="search-btn search-btn--secondary">
              <ArrowLeft size={16} aria-hidden="true" />
              <span>Back to Home</span>
            </Link>
          </header>

          {/* Results Grid or Empty State */}
          {resultCount > 0 ? (
            <section aria-label="Search results">
              <div className="search-grid">
                {matchingProducts.map((product) => (
                  <div key={product.id} className="search-result-link">
                    <ProductCard product={product} />
                  </div>
                ))}
              </div>
            </section>
          ) : (
            <section
              className="search-empty"
              role="status"
              aria-live="polite"
            >
              <div className="search-empty__icon" aria-hidden="true">
                {hasQuery ? (
                  <SearchX size={30} strokeWidth={1.6} />
                ) : (
                  <Search size={30} strokeWidth={1.6} />
                )}
              </div>

              <h2 className="search-empty__title">
                {hasQuery
                  ? `No products found for "${trimmedQuery}"`
                  : 'Start your search'}
              </h2>

              <p className="search-empty__description">
                {hasQuery
                  ? 'Try checking your spelling, using a shorter keyword, or browsing one of our five rental categories below.'
                  : 'Type a keyword such as "iPad", "Sherwani", "Atomic Habits", or "Necklace" in the search bar above, or explore a category below.'}
              </p>

              <div className="search-empty__categories">
                {CATEGORY_LIST.map((category) => (
                  <Link
                    key={category.slug}
                    to={`/categories/${category.slug}`}
                    className="search-category-chip"
                  >
                    {category.name}
                  </Link>
                ))}
              </div>

              <Link to="/" className="search-btn search-btn--primary">
                <ArrowLeft size={16} aria-hidden="true" />
                <span>Return to Homepage</span>
              </Link>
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