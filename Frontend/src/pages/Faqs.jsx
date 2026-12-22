import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Search, SearchX } from 'lucide-react';
import FaqAccordion from '../components/help/FaqAccordion';
import InfoPage from '../components/site/InfoPage';
import { FAQS, HELP_CATEGORIES } from '../data/helpContent';
import './help.css';

function Faqs() {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('all');
  const [openFaqId, setOpenFaqId] = useState(null);

  const filteredFaqs = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return FAQS.filter((faq) => {
      if (category !== 'all' && faq.category !== category) return false;
      if (!normalizedQuery) return true;
      return [faq.question, faq.answer, faq.categoryLabel].some((text) =>
        text.toLowerCase().includes(normalizedQuery)
      );
    });
  }, [category, query]);

  const clearFilters = () => {
    setQuery('');
    setCategory('all');
  };

  return (
    <InfoPage
      title="Frequently Asked Questions"
      eyebrow="Quick answers"
      summary="Search answers about the sample rental journey, bookings, estimates, delivery, returns, and demo account."
    >
      <section className="site-info-card" aria-label="Search frequently asked questions">
        <div className="faqs-controls">
          <label className="faqs-search" htmlFor="faqs-search-input">
            <Search size={18} aria-hidden="true" />
            <input
              id="faqs-search-input"
              type="search"
              aria-label="Search frequently asked questions"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search questions and answers"
            />
          </label>
          <label className="faqs-category-label" htmlFor="faqs-category">
            Filter by topic
            <select
              id="faqs-category"
              value={category}
              onChange={(event) => setCategory(event.target.value)}
            >
              <option value="all">All topics</option>
              {HELP_CATEGORIES.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="faqs-result-count" aria-live="polite">
          Showing {filteredFaqs.length} of {FAQS.length} questions
        </p>
        {(query || category !== 'all') && filteredFaqs.length > 0 && (
          <button
            className="site-info-button site-info-button--secondary"
            type="button"
            onClick={clearFilters}
          >
            Clear search and filter
          </button>
        )}
        {filteredFaqs.length ? (
          <FaqAccordion
            faqs={filteredFaqs}
            openFaqId={openFaqId}
            onToggle={(id) =>
              setOpenFaqId((current) => (current === id ? null : id))
            }
          />
        ) : (
          <div className="help-empty" role="status">
            <SearchX size={28} aria-hidden="true" />
            <h2 className="help-empty__title">No matching questions</h2>
            <p className="help-empty__description">
              Try a different phrase or choose another topic.
            </p>
            <button
              className="site-info-button site-info-button--secondary"
              type="button"
              onClick={clearFilters}
            >
              Clear search and filter
            </button>
          </div>
        )}
      </section>
      <section className="site-info-card">
        <h2>Need more help?</h2>
        <p>
          Read the <Link to="/help">Help Centre</Link> or visit the{' '}
          <Link to="/contact">Contact page</Link>. Contact form submissions are
          demonstration-only and are not sent.
        </p>
      </section>
    </InfoPage>
  );
}

export default Faqs;
