import { useEffect, useMemo, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  HelpCircle,
  Mail,
  MapPin,
  Phone,
  Search,
  SearchX,
  X,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import FaqAccordion from '../components/help/FaqAccordion';
import { FAQS, HELP_CATEGORIES } from '../data/helpContent';
import './help.css';

function Help() {
  const location = useLocation();
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [openFaqId, setOpenFaqId] = useState(FAQS[0].id);

  useEffect(() => {
    if (!location.hash) return;
    document.querySelector(location.hash)?.scrollIntoView({ block: 'start' });
  }, [location.hash]);

  useEffect(() => {
    const previousTitle = document.title;
    document.title = 'Help Centre | LEASYT';
    return () => {
      document.title = previousTitle;
    };
  }, []);

  const categoryCounts = useMemo(() => {
    const counts = {};
    FAQS.forEach((faq) => {
      counts[faq.category] = (counts[faq.category] || 0) + 1;
    });
    return counts;
  }, []);

  const filteredFaqs = useMemo(() => {
    const normalizedQuery = searchQuery.trim().toLowerCase();

    return FAQS.filter((faq) => {
      const matchesCategory =
        selectedCategory === 'all' || faq.category === selectedCategory;

      if (!matchesCategory) {
        return false;
      }

      if (!normalizedQuery) {
        return true;
      }

      return (
        faq.question.toLowerCase().includes(normalizedQuery) ||
        faq.answer.toLowerCase().includes(normalizedQuery) ||
        faq.categoryLabel.toLowerCase().includes(normalizedQuery)
      );
    });
  }, [searchQuery, selectedCategory]);

  const handleToggleFaq = (faqId) => {
    setOpenFaqId((prevId) => (prevId === faqId ? null : faqId));
  };

  const handleSelectCategory = (categoryId) => {
    setSelectedCategory((prev) => (prev === categoryId ? 'all' : categoryId));
    setOpenFaqId(null);
    const faqSection = document.getElementById('help-faqs');
    if (faqSection) {
      faqSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  const handleClearFilters = () => {
    setSearchQuery('');
    setSelectedCategory('all');
    setOpenFaqId(FAQS[0].id);
  };

  const activeCategoryLabel =
    selectedCategory === 'all'
      ? null
      : HELP_CATEGORIES.find((cat) => cat.id === selectedCategory)?.label;

  return (
    <div className="help-page">
      <Header />

      <main className="help-main">
        {/* Hero Section */}
        <section className="help-hero" aria-labelledby="help-hero-title">
          <div className="help-container help-hero__inner">
            <span className="help-eyebrow">
              <HelpCircle size={14} aria-hidden="true" />
              <span>Help Centre</span>
            </span>

            <h1 id="help-hero-title" className="help-hero__title">
              How can we help you?
            </h1>

            <p className="help-hero__subtitle">
              Find answers about this frontend demo, including its sample
              catalogue, rental estimates, and prototype checkout.
            </p>

            <div className="help-search" role="search">
              <Search
                size={19}
                className="help-search__icon"
                aria-hidden="true"
              />
              <input
                type="text"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                placeholder="Search questions or answers (e.g., delivery, deposit, ID)..."
                aria-label="Search frequently asked questions"
                className="help-search__input"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => setSearchQuery('')}
                  className="help-search__clear"
                  aria-label="Clear search"
                >
                  <X size={16} aria-hidden="true" />
                </button>
              )}
            </div>
          </div>
        </section>

        {/* Help Categories */}
        <section
          className="help-section help-categories"
          aria-labelledby="help-categories-title"
        >
          <div className="help-container">
            <div className="help-section__header">
              <span className="help-section__label">Browse by Topic</span>
              <h2 id="help-categories-title" className="help-section__title">
                Help categories
              </h2>
              <p className="help-section__description">
                Select a topic below to filter the frequently asked questions.
              </p>
            </div>

            <div className="help-categories__grid">
              {HELP_CATEGORIES.map((category) => {
                const CategoryIcon = category.icon;
                const isActive = selectedCategory === category.id;
                const count = categoryCounts[category.id] || 0;

                return (
                  <button
                    key={category.id}
                    type="button"
                    onClick={() => handleSelectCategory(category.id)}
                    aria-pressed={isActive}
                    className={`help-category-card ${
                      isActive ? 'is-active' : ''
                    }`}
                  >
                    <div className="help-category-card__top">
                      <span
                        className="help-category-card__icon"
                        aria-hidden="true"
                      >
                        <CategoryIcon size={20} strokeWidth={1.9} />
                      </span>
                      <span className="help-category-card__count">
                        {count} {count === 1 ? 'topic' : 'topics'}
                      </span>
                    </div>
                    <h3 className="help-category-card__title">
                      {category.label}
                    </h3>
                    <p className="help-category-card__description">
                      {category.description}
                    </p>
                  </button>
                );
              })}
            </div>
          </div>
        </section>

        {/* Frequently Asked Questions */}
        <section
          id="help-faqs"
          className="help-section help-faqs"
          aria-labelledby="help-faqs-title"
        >
          <div className="help-container help-faqs__container">
            <div className="help-section__header">
              <span className="help-section__label">Quick Answers</span>
              <h2 id="help-faqs-title" className="help-section__title">
                Frequently Asked Questions
              </h2>
              <p className="help-section__description" aria-live="polite">
                Showing {filteredFaqs.length} of {FAQS.length}{' '}
                {FAQS.length === 1 ? 'question' : 'questions'}
                {activeCategoryLabel ? ` in ${activeCategoryLabel}` : ''}
                {searchQuery.trim() ? ` matching "${searchQuery.trim()}"` : ''}.
              </p>
            </div>

            {(selectedCategory !== 'all' || searchQuery.trim() !== '') && (
              <div className="help-filter-bar">
                <div className="help-filter-bar__tags">
                  {activeCategoryLabel && (
                    <button
                      type="button"
                      className="help-filter-chip"
                      onClick={() => setSelectedCategory('all')}
                    >
                      <span>Topic: {activeCategoryLabel}</span>
                      <X size={13} aria-hidden="true" />
                    </button>
                  )}
                  {searchQuery.trim() !== '' && (
                    <button
                      type="button"
                      className="help-filter-chip"
                      onClick={() => setSearchQuery('')}
                    >
                      <span>Search: &ldquo;{searchQuery.trim()}&rdquo;</span>
                      <X size={13} aria-hidden="true" />
                    </button>
                  )}
                </div>

                <button
                  type="button"
                  className="help-filter-clear"
                  onClick={handleClearFilters}
                >
                  Show all FAQs
                </button>
              </div>
            )}

            {filteredFaqs.length > 0 ? (
              <FaqAccordion
                faqs={filteredFaqs}
                openFaqId={openFaqId}
                onToggle={handleToggleFaq}
              />
            ) : (
              <div className="help-empty" role="status" aria-live="polite">
                <div className="help-empty__icon" aria-hidden="true">
                  <SearchX size={28} strokeWidth={1.6} />
                </div>
                <h3 className="help-empty__title">No matching questions found</h3>
                <p className="help-empty__description">
                  We could not find any FAQs matching your search or selected
                  topic. Try a different keyword or reset the filters to view
                  all questions.
                </p>
                <button
                  type="button"
                  onClick={handleClearFilters}
                  className="help-btn help-btn--primary"
                >
                  Clear search &amp; filters
                </button>
              </div>
            )}
          </div>
        </section>

        {/* Contact Support Section */}
        <section
          className="help-section help-contact"
          aria-labelledby="help-contact-title"
        >
          <div className="help-container">
            <div className="help-contact__wrapper">
              <div className="help-contact__header">
                <span className="help-section__label">Contact Support</span>
                <h2 id="help-contact-title" className="help-section__title">
                  Still need help?
                </h2>
                <p className="help-section__description">
                  Contact details for the demo are below; support requests are
                  not handled through this frontend. You can also revisit our{' '}
                  <Link to="/how-it-works" className="help-inline-link">
                    How It Works
                  </Link>{' '}
                  page, browse the{' '}
                  <Link to="/faqs" className="help-inline-link">
                    complete FAQs
                  </Link>
                  , or open the{' '}
                  <Link to="/contact" className="help-inline-link">
                    demonstration contact form
                  </Link>
                  .
                </p>
              </div>

              <div className="help-contact__grid">
                <a
                  href="mailto:support@leasyt.in"
                  className="help-contact-card help-contact-card--link"
                >
                  <span className="help-contact-card__icon" aria-hidden="true">
                    <Mail size={22} strokeWidth={1.85} />
                  </span>
                  <span className="help-contact-card__label">Email us</span>
                  <span className="help-contact-card__value">
                    support@leasyt.in
                  </span>
                </a>

                <a
                  href="tel:+916363238988"
                  className="help-contact-card help-contact-card--link"
                >
                  <span className="help-contact-card__icon" aria-hidden="true">
                    <Phone size={22} strokeWidth={1.85} />
                  </span>
                  <span className="help-contact-card__label">Call us</span>
                  <span className="help-contact-card__value">
                    +91 63 6323 8988
                  </span>
                </a>

                <div className="help-contact-card">
                  <span className="help-contact-card__icon" aria-hidden="true">
                    <MapPin size={22} strokeWidth={1.85} />
                  </span>
                  <span className="help-contact-card__label">Location</span>
                  <span className="help-contact-card__value">
                    Bengaluru, India
                  </span>
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>

      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default Help;