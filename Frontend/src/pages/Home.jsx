import { useEffect, useMemo, useState } from 'react';
import Header from '../components/Header';
import Hero from '../components/Hero';
import CategoryGrid from '../components/CategoryGrid';
import ProductSection from '../components/ProductSection';
import DeliveryBanner from '../components/DeliveryBanner';
import WhyChoose from '../components/WhyChoose';
import Testimonials from '../components/Testimonials';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { apiRequest } from '../services/api';

const PRODUCT_SECTIONS = [
  {
    title: 'Rental Picks',
    subtitle: 'A selection of products from the LEASYT collection',
    start: 0,
    end: 4,
  },
  {
    title: 'Explore More',
    subtitle: 'Discover more items available to rent',
    start: 4,
    end: 8,
    muted: true,
  },
  {
    title: 'More Rentals',
    subtitle: 'Browse additional products across categories',
    start: 8,
    end: 12,
  },
];

const retryContainerStyle = {
  display: 'flex',
  justifyContent: 'center',
  marginTop: '16px',
};

const retryButtonStyle = {
  padding: '0.6rem 1.5rem',
  borderRadius: 'var(--radius-md, 8px)',
  border: '1px solid var(--color-grey-border, #e2e8f0)',
  backgroundColor: 'var(--color-white, #ffffff)',
  color: 'var(--color-navy, #1e293b)',
  fontWeight: 'var(--font-weight-semibold, 600)',
  cursor: 'pointer',
};

function Home() {
  const [products, setProducts] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let isActive = true;

    async function loadProducts() {
      setIsLoading(true);
      setError(null);

      try {
        const data = await apiRequest('/products?skip=0&limit=12', {
          signal: controller.signal,
        });

        if (!isActive || controller.signal.aborted) {
          return;
        }

        setProducts(Array.isArray(data?.items) ? data.items : []);
      } catch (err) {
        if (
          !isActive ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        setProducts([]);
        setError(
          err instanceof Error && err.message
            ? err.message
            : 'Unable to load rental products right now.'
        );
      } finally {
        if (isActive && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadProducts();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [retryCount]);

  const populatedSections = useMemo(
    () =>
      PRODUCT_SECTIONS.map((section) => ({
        ...section,
        items: products.slice(section.start, section.end),
      })).filter((section) => section.items.length > 0),
    [products]
  );

  const handleRetry = () => {
    setRetryCount((count) => count + 1);
  };

  return (
    <>
      <Header />
      <main className="main-content">
        <Hero />
        <CategoryGrid />

        {isLoading && (
          <section
            className="section product-section"
            role="status"
            aria-live="polite"
          >
            <div className="container">
              <h2 className="section-title">Rental Picks</h2>
              <p className="section-subtitle">Loading rental products...</p>
            </div>
          </section>
        )}

        {!isLoading && error && (
          <section className="section product-section" role="alert">
            <div className="container">
              <h2 className="section-title">Rental Picks</h2>
              <p className="section-subtitle">{error}</p>
              <div style={retryContainerStyle}>
                <button
                  type="button"
                  onClick={handleRetry}
                  style={retryButtonStyle}
                >
                  Retry
                </button>
              </div>
            </div>
          </section>
        )}

        {!isLoading && !error && populatedSections.length === 0 && (
          <section className="section product-section" role="status">
            <div className="container">
              <h2 className="section-title">Rental Picks</h2>
              <p className="section-subtitle">
                No rental products are available right now.
              </p>
            </div>
          </section>
        )}

        {!isLoading &&
          !error &&
          populatedSections.map((section) => (
            <ProductSection
              key={section.title}
              title={section.title}
              subtitle={section.subtitle}
              products={section.items}
              muted={section.muted}
            />
          ))}

        <DeliveryBanner />
        <WhyChoose />
        <Testimonials />
      </main>
      <Footer />
      <AIAssistantButton />
    </>
  );
}

export default Home;
