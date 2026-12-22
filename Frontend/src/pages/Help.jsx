import { useEffect, useMemo, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  ChevronDown,
  CreditCard,
  HelpCircle,
  Mail,
  MapPin,
  Phone,
  RotateCcw,
  Search,
  SearchX,
  ShieldCheck,
  ShoppingBag,
  Truck,
  X,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import './help.css';

const HELP_CATEGORIES = [
  {
    id: 'renting-booking',
    label: 'Renting & Booking',
    description: 'Browsing categories, rental duration, and placing a booking request.',
    icon: ShoppingBag,
  },
  {
    id: 'payments-pricing',
    label: 'Payments & Pricing',
    description: 'Sample estimates and prototype checkout options.',
    icon: CreditCard,
  },
  {
    id: 'delivery',
    label: 'Delivery',
    description: 'Demo information; live delivery is not connected.',
    icon: Truck,
  },
  {
    id: 'returns-refunds',
    label: 'Returns & Refunds',
    description: 'Demo information; returns and refunds are not connected.',
    icon: RotateCcw,
  },
  {
    id: 'account-verification',
    label: 'Account & Sign-in',
    description: 'Demo account requirements and sign-in.',
    icon: ShieldCheck,
  },
];

const FAQS = [
  {
    id: 'faq-how-it-works',
    category: 'renting-booking',
    categoryLabel: 'Renting & Booking',
    question: 'How does LEASYT work?',
    answer:
      'This frontend demo lets you browse sample products, choose rental dates, sign in with a local demo account, and review a prototype checkout. It does not check live inventory, collect identity documents or submit a booking or payment.',
  },
  {
    id: 'faq-categories',
    category: 'renting-booking',
    categoryLabel: 'Renting & Booking',
    question: 'Which rental categories are available?',
    answer:
      'The demo catalogue contains Books, Costumes, Jewellery, Gadgets, and Accessories. These sample listings do not represent live inventory or product availability.',
  },
  {
    id: 'faq-how-to-rent',
    category: 'renting-booking',
    categoryLabel: 'Renting & Booking',
    question: 'How do I rent a product?',
    answer:
      'Open a category page, choose a product and rental dates, sign in to the local demo account, and review the prototype checkout. The checkout does not submit a real booking or payment.',
  },
  {
    id: 'faq-duration',
    category: 'renting-booking',
    categoryLabel: 'Renting & Booking',
    question: 'Can I choose rental dates?',
    answer:
      'Choose rental dates on a product page to preview an estimate based on sample daily pricing. The checkout is a prototype and does not submit a booking.',
  },
  {
    id: 'faq-account-required',
    category: 'account-verification',
    categoryLabel: 'Account & Sign-in',
    question: 'Is an account required to use checkout?',
    answer:
      'Sign-in is required to view the demo cart and checkout. It uses a local demo account and does not submit a real booking.',
  },
  {
    id: 'faq-government-id',
    category: 'account-verification',
    categoryLabel: 'Account & Sign-in',
    question: 'Does this demo collect a government ID?',
    answer:
      'No. The current frontend does not request or store identity documents. Do not send sensitive documents through this demo.',
  },
  {
    id: 'faq-delivery-bengaluru',
    category: 'delivery',
    categoryLabel: 'Delivery',
    question: 'How does delivery work in Bengaluru?',
    answer:
      'The demo checkout accepts Bengaluru PIN codes, but it does not check delivery serviceability or submit an order. No real delivery availability or timing is confirmed.',
  },
  {
    id: 'faq-three-hour-delivery',
    category: 'delivery',
    categoryLabel: 'Delivery',
    question: 'Is delivery available through this demo?',
    answer:
      'No. Delivery is not connected to a live service in this frontend, so no delivery window or service area can be confirmed.',
  },
  {
    id: 'faq-security-deposit',
    category: 'payments-pricing',
    categoryLabel: 'Payments & Pricing',
    question: 'What is a security deposit?',
    answer:
      'The demo shows a sample security deposit separately from the rental estimate. No deposit is collected, and the frontend does not handle refunds.',
  },
  {
    id: 'faq-deposit-refund',
    category: 'returns-refunds',
    categoryLabel: 'Returns & Refunds',
    question: 'When is the security deposit refunded?',
    answer:
      'The current demo does not collect deposits or process returns and refunds. Any actual refund timing or eligibility must be defined before a live rental service launches.',
  },
  {
    id: 'faq-product-damaged',
    category: 'returns-refunds',
    categoryLabel: 'Returns & Refunds',
    question: 'What happens if a rented product is damaged?',
    answer:
      'The current demo does not process rentals, returns, or damage claims. A live service will need an approved returns and damage policy.',
  },
  {
    id: 'faq-payment-methods',
    category: 'payments-pricing',
    categoryLabel: 'Payments & Pricing',
    question: 'Which payment methods are supported?',
    answer:
      'Payment options in LEASYT are part of a prototype interface only. No payment is collected and no real transaction is processed.',
  },
];

function Help() {
  const location = useLocation();
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [openFaqId, setOpenFaqId] = useState(FAQS[0].id);

  useEffect(() => {
    if (!location.hash) return;
    document.querySelector(location.hash)?.scrollIntoView({ block: 'start' });
  }, [location.hash]);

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
              <div className="help-accordion">
                {filteredFaqs.map((faq) => {
                  const isOpen = openFaqId === faq.id;
                  const panelId = `${faq.id}-panel`;
                  const buttonId = `${faq.id}-button`;

                  return (
                    <article
                      key={faq.id}
                      className={`help-accordion__item ${
                        isOpen ? 'is-open' : ''
                      }`}
                    >
                      <h3 className="help-accordion__heading">
                        <button
                          id={buttonId}
                          type="button"
                          className="help-accordion__trigger"
                          aria-expanded={isOpen}
                          aria-controls={panelId}
                          onClick={() => handleToggleFaq(faq.id)}
                        >
                          <span className="help-accordion__question-wrap">
                            <span className="help-accordion__tag">
                              {faq.categoryLabel}
                            </span>
                            <span className="help-accordion__question">
                              {faq.question}
                            </span>
                          </span>
                          <ChevronDown
                            size={19}
                            className="help-accordion__chevron"
                            aria-hidden="true"
                          />
                        </button>
                      </h3>

                      <div
                        id={panelId}
                        role="region"
                        aria-labelledby={buttonId}
                        className="help-accordion__panel"
                      >
                        <div className="help-accordion__panel-inner">
                          <p className="help-accordion__answer">{faq.answer}</p>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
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
                  page.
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