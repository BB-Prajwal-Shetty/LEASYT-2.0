import { Link } from 'react-router-dom';
import {
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  Clock,
  Compass,
  Layers,
  Leaf,
  PackageCheck,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Truck,
  Wallet,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import './HowItWorks.css';

const RENTAL_STEPS = [
  {
    number: '01',
    title: 'Browse & Discover',
    description:
      'Explore Books, Costumes, Jewellery, Gadgets and Accessories in one organised catalogue tailored for everyday needs and special occasions in Bengaluru.',
    highlights: [
      'Filter by price per day and rating',
      'Sort items easily to compare options',
    ],
    icon: Compass,
    showCategoryLinks: true,
  },
  {
    number: '02',
    title: 'Choose Rental Duration',
    description:
      'Select the product you need and pick a rental period that fits your schedule. Each listing clearly displays daily rental pricing so you know what to expect upfront.',
    highlights: [
      'Clear per-day rental rates in INR',
      'Flexible duration based on your plans',
    ],
    icon: CalendarDays,
    showCategoryLinks: false,
  },
  {
    number: '03',
    title: 'Book Securely',
    description:
      'Sign in, provide your booking details, upload a valid government ID for verification, and proceed through our prototype checkout flow to complete your booking request.',
    highlights: [
      'Account sign-in and booking details form',
      'Government ID upload with prototype checkout',
    ],
    icon: ShieldCheck,
    showCategoryLinks: false,
  },
  {
    number: '04',
    title: 'Get It Delivered',
    description:
      'Once confirmed, your order is prepared for delivery across eligible Bengaluru locations, with an estimated delivery window of up to approximately 3 hours where eligible.',
    highlights: [
      'Available across eligible Bengaluru pincodes',
      'Estimated ~3-hour window on eligible orders',
    ],
    icon: Truck,
    showCategoryLinks: false,
  },
  {
    number: '05',
    title: 'Return & Refund',
    description:
      'Enjoy your rented item and return it once your rental period ends. Your security deposit refund is processed subject to our standard return and damage policies.',
    highlights: [
      'Simple return once your rental ends',
      'Deposit refund subject to return & damage checks',
    ],
    icon: RotateCcw,
    showCategoryLinks: false,
  },
];

const CATEGORY_LINKS = [
  { label: 'Books', path: '/categories/books' },
  { label: 'Costumes', path: '/categories/costumes' },
  { label: 'Jewellery', path: '/categories/jewellery' },
  { label: 'Gadgets', path: '/categories/gadgets' },
  { label: 'Accessories', path: '/categories/accessories' },
];

const BENEFITS = [
  {
    title: 'Convenience',
    description:
      'Skip store visits and ownership upkeep. Browse from home, book in minutes, and receive eligible items across Bengaluru without the hassle.',
    icon: Clock,
  },
  {
    title: 'Affordable rentals',
    description:
      'Pay a clear daily rate instead of the full retail price—ideal for short-term reads, weekend gadgets, weddings, and one-off events.',
    icon: Wallet,
  },
  {
    title: 'Wide product variety',
    description:
      'Access five curated categories—Books, Costumes, Jewellery, Gadgets and Accessories—designed to cover both workdays and celebrations.',
    icon: Layers,
  },
  {
    title: 'Less clutter and more reuse',
    description:
      'Rent what you need only while you need it, keeping storage light at home while encouraging smarter shared reuse across the city.',
    icon: Leaf,
  },
];

function HowItWorks() {
  return (
    <div className="hiw-page">
      <Header />

      <main className="hiw-main">
        {/* Hero Section */}
        <section className="hiw-hero" aria-labelledby="hiw-hero-heading">
          <div className="hiw-container hiw-hero__grid">
            <div className="hiw-hero__content">
              <span className="hiw-eyebrow">
                <Sparkles size={14} aria-hidden="true" />
                <span>How LEASYT Works</span>
              </span>

              <h1 id="hiw-hero-heading" className="hiw-hero__title">
                Rent smarter. Live better.
              </h1>

              <p className="hiw-hero__subtitle">
                LEASYT makes renting everyday essentials and occasion-ready
                products simple across Bengaluru. Browse five curated
                categories, pick your rental duration, book through our
                prototype checkout, and return items when you are done—no
                long-term ownership clutter required.
              </p>

              <div className="hiw-hero__actions">
                <Link to="/categories/books" className="hiw-btn hiw-btn--primary">
                  <span>Explore Products</span>
                  <ArrowRight size={17} aria-hidden="true" />
                </Link>
                <a href="#rental-process" className="hiw-btn hiw-btn--secondary">
                  <span>See the 5 steps</span>
                  <ChevronDown size={17} aria-hidden="true" />
                </a>
              </div>
            </div>

            <div className="hiw-hero__panel" aria-label="Quick overview">
              <div className="hiw-hero__panel-header">
                <PackageCheck size={20} aria-hidden="true" />
                <span>At a glance</span>
              </div>
              <ul className="hiw-hero__summary-list">
                <li>
                  <span className="hiw-summary-index">01</span>
                  <span>5 curated rental categories</span>
                </li>
                <li>
                  <span className="hiw-summary-index">02</span>
                  <span>Clear daily pricing in INR</span>
                </li>
                <li>
                  <span className="hiw-summary-index">03</span>
                  <span>ID-verified prototype booking flow</span>
                </li>
                <li>
                  <span className="hiw-summary-index">04</span>
                  <span>Eligible Bengaluru delivery (~3 hrs est.)</span>
                </li>
                <li>
                  <span className="hiw-summary-index">05</span>
                  <span>Policy-backed deposit refund on return</span>
                </li>
              </ul>
            </div>
          </div>
        </section>

        {/* Five-Step Rental Process */}
        <section
          id="rental-process"
          className="hiw-section hiw-process"
          aria-labelledby="hiw-process-heading"
        >
          <div className="hiw-container">
            <div className="hiw-section__header">
              <span className="hiw-section__label">Step-by-Step Guide</span>
              <h2 id="hiw-process-heading" className="hiw-section__title">
                Five simple steps from browse to return
              </h2>
              <p className="hiw-section__description">
                Every stage is designed to be straightforward and transparent,
                from discovering the right item to returning it after use.
              </p>
            </div>

            <ol className="hiw-timeline">
              {RENTAL_STEPS.map((step) => {
                const StepIcon = step.icon;
                return (
                  <li key={step.number} className="hiw-step">
                    <div className="hiw-step__marker" aria-hidden="true">
                      <span className="hiw-step__icon-wrap">
                        <StepIcon size={22} strokeWidth={1.9} />
                      </span>
                    </div>

                    <article className="hiw-step__card">
                      <div className="hiw-step__top">
                        <span className="hiw-step__badge">
                          Step {step.number}
                        </span>
                        <h3 className="hiw-step__title">{step.title}</h3>
                      </div>

                      <p className="hiw-step__description">
                        {step.description}
                      </p>

                      <ul className="hiw-step__highlights">
                        {step.highlights.map((item) => (
                          <li key={item}>
                            <CheckCircle2 size={15} aria-hidden="true" />
                            <span>{item}</span>
                          </li>
                        ))}
                      </ul>

                      {step.showCategoryLinks && (
                        <div
                          className="hiw-step__categories"
                          aria-label="Rental categories"
                        >
                          {CATEGORY_LINKS.map((category) => (
                            <Link
                              key={category.path}
                              to={category.path}
                              className="hiw-cat-chip"
                            >
                              {category.label}
                            </Link>
                          ))}
                        </div>
                      )}
                    </article>
                  </li>
                );
              })}
            </ol>

            <p className="hiw-disclaimer">
              Note: Checkout on this version of LEASYT operates as a prototype
              flow. Delivery eligibility and the estimated delivery window of up
              to approximately 3 hours apply only to select Bengaluru locations
              and are not guaranteed. Security deposit refunds are subject to
              return inspection and damage policies.
            </p>
          </div>
        </section>

        {/* Why Choose LEASYT */}
        <section
          className="hiw-section hiw-benefits"
          aria-labelledby="hiw-benefits-heading"
        >
          <div className="hiw-container">
            <div className="hiw-section__header">
              <span className="hiw-section__label">Why Choose LEASYT</span>
              <h2 id="hiw-benefits-heading" className="hiw-section__title">
                A smarter way to access what you need
              </h2>
              <p className="hiw-section__description">
                Built for flexibility, practicality, and mindful reuse across
                everyday life in Bengaluru.
              </p>
            </div>

            <div className="hiw-benefits__grid">
              {BENEFITS.map((benefit) => {
                const BenefitIcon = benefit.icon;
                return (
                  <article key={benefit.title} className="hiw-benefit-card">
                    <div className="hiw-benefit-card__icon" aria-hidden="true">
                      <BenefitIcon size={22} strokeWidth={1.9} />
                    </div>
                    <h3 className="hiw-benefit-card__title">{benefit.title}</h3>
                    <p className="hiw-benefit-card__description">
                      {benefit.description}
                    </p>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        {/* Final Call to Action */}
        <section className="hiw-section hiw-cta" aria-labelledby="hiw-cta-heading">
          <div className="hiw-container">
            <div className="hiw-cta__card">
              <div className="hiw-cta__content">
                <h2 id="hiw-cta-heading" className="hiw-cta__title">
                  Ready to explore what you can rent?
                </h2>
                <p className="hiw-cta__description">
                  Start browsing Books, Costumes, Jewellery, Gadgets and
                  Accessories to find the right item for your next read, trip,
                  or occasion.
                </p>
              </div>
              <div className="hiw-cta__action">
                <Link to="/categories/books" className="hiw-btn hiw-btn--light">
                  <span>Browse Rentals</span>
                  <ArrowRight size={17} aria-hidden="true" />
                </Link>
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

export default HowItWorks;