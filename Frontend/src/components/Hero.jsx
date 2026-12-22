import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import './Hero.css';

const banners = [
  {
    id: 'summer',
    eyebrow: 'Sample promotion',
    title: 'Summer Rental Sale',
    text: 'Breezy styles and occasion looks, rented for the days you actually need them.',
    cta: 'Browse costumes',
    to: '/categories/costumes',
    image:
      'https://images.unsplash.com/photo-1473496169904-658ba7c44d8a?auto=format&fit=crop&w=1800&q=80',
    alt: 'Person in summer clothes and a sun hat near the water',
    position: 'center 30%',
  },
  {
    id: 'spin',
    eyebrow: 'Sample promotion',
    title: 'Spin & Win',
    text: 'A preview of a rewards-style banner. Prizes and odds shown here are sample content only.',
    cta: 'Browse accessories',
    to: '/categories/accessories',
    image:
      'https://images.unsplash.com/photo-1513151233558-d860c5398176?auto=format&fit=crop&w=1800&q=80',
    alt: 'Colourful confetti in the air at a celebration',
    position: 'center',
  },
  {
    id: 'savings',
    eyebrow: 'Sample offer',
    title: 'Up to 80% Off',
    text: 'Illustrative savings for this preview. Each product page shows a sample rental price.',
    cta: 'Browse books',
    to: '/categories/books',
    image:
      'https://images.unsplash.com/photo-1483985988355-763728e1935b?auto=format&fit=crop&w=1800&q=80',
    alt: 'Person carrying shopping bags on a city street',
    position: 'center',
  },
  {
    id: 'gadgets',
    eyebrow: 'Sample promotion',
    title: 'Gadgets & Electronics',
    text: 'Cameras, audio and everyday tech, ready for a weekend, a shoot or a trip.',
    cta: 'Browse gadgets',
    to: '/categories/gadgets',
    image:
      'https://images.unsplash.com/photo-1498049794561-7780e7231661?auto=format&fit=crop&w=1800&q=80',
    alt: 'Desk with a laptop, camera and other electronic devices',
    position: 'center',
  },
  {
    id: 'fashion',
    eyebrow: 'Sample promotion',
    title: 'Fashion, Jewellery & Costumes',
    text: 'Statement jewellery, occasion wear and costume pieces for a short-term rental.',
    cta: 'Browse jewellery',
    to: '/categories/jewellery',
    image:
      'https://images.unsplash.com/photo-1611591437281-460bfbe1220a?auto=format&fit=crop&w=1800&q=80',
    alt: 'Gold jewellery arranged on a soft fabric surface',
    position: 'center',
  },
  {
    id: 'sponsored',
    eyebrow: 'Sponsored · sample',
    title: 'Featured Camera Spotlight',
    text: 'A sample sponsored placement for a camera rental. This is display content, not a live ad.',
    cta: 'Browse gadgets',
    to: '/categories/gadgets',
    image:
      'https://images.unsplash.com/photo-1452780212940-6f5c0d14d848?auto=format&fit=crop&w=1800&q=80',
    alt: 'Vintage camera resting on a wooden surface',
    position: 'center',
  },
];

function Hero() {
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const [reduceMotion, setReduceMotion] = useState(false);
  const count = banners.length;

  const goTo = useCallback(
    (next) => {
      setIndex(((next % count) + count) % count);
    },
    [count],
  );

  useEffect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => setReduceMotion(media.matches);
    update();
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);

  useEffect(() => {
    if (paused || reduceMotion) return undefined;
    const timer = window.setInterval(() => {
      setIndex((current) => (current + 1) % count);
    }, 5500);
    return () => window.clearInterval(timer);
  }, [paused, reduceMotion, count, index]);

  const onPointerDown = (event) => {
    event.currentTarget.dataset.swipeX = String(event.clientX);
  };

  const onPointerUp = (event) => {
    const start = Number(event.currentTarget.dataset.swipeX);
    delete event.currentTarget.dataset.swipeX;
    if (!Number.isFinite(start)) return;
    const delta = event.clientX - start;
    if (delta > 48) goTo(index - 1);
    else if (delta < -48) goTo(index + 1);
  };

  const onKeyDown = (event) => {
    if (event.key === 'ArrowLeft') {
      event.preventDefault();
      goTo(index - 1);
    } else if (event.key === 'ArrowRight') {
      event.preventDefault();
      goTo(index + 1);
    }
  };

  return (
    <section className="promo" aria-label="Promotional banners">
      <h1 className="promo-sr-only">LEASYT</h1>
      <div className="container">
        <div
          className="promo-frame"
          role="region"
          aria-roledescription="carousel"
          aria-label="Featured promotions"
          tabIndex={0}
          onMouseEnter={() => setPaused(true)}
          onMouseLeave={() => setPaused(false)}
          onFocus={() => setPaused(true)}
          onBlur={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget)) setPaused(false);
          }}
          onPointerDown={onPointerDown}
          onPointerUp={onPointerUp}
          onKeyDown={onKeyDown}
        >
          <div
            className="promo-track"
            style={{ transform: `translateX(-${index * 100}%)` }}
          >
            {banners.map((banner, bannerIndex) => (
              <article
                key={banner.id}
                className="promo-slide"
                aria-hidden={bannerIndex !== index}
              >
                <img
                  src={banner.image}
                  alt={banner.alt}
                  style={{ objectPosition: banner.position }}
                  draggable="false"
                />
                <div className="promo-shade" />
                <div className="promo-copy">
                  <p className="promo-eyebrow">{banner.eyebrow}</p>
                  <h2 className="promo-title">{banner.title}</h2>
                  <p className="promo-text">{banner.text}</p>
                  <Link to={banner.to} className="btn promo-cta" tabIndex={bannerIndex === index ? 0 : -1}>
                    {banner.cta}
                  </Link>
                </div>
              </article>
            ))}
          </div>

          <button
            type="button"
            className="promo-arrow promo-arrow--prev"
            aria-label="Previous banner"
            onClick={() => goTo(index - 1)}
          >
            <ChevronLeft size={22} />
          </button>
          <button
            type="button"
            className="promo-arrow promo-arrow--next"
            aria-label="Next banner"
            onClick={() => goTo(index + 1)}
          >
            <ChevronRight size={22} />
          </button>

          <div className="promo-dots" role="tablist" aria-label="Choose a banner">
            {banners.map((banner, bannerIndex) => (
              <button
                key={banner.id}
                type="button"
                role="tab"
                className={`promo-dot${bannerIndex === index ? ' is-active' : ''}`}
                aria-label={`Show banner ${bannerIndex + 1}: ${banner.title}`}
                aria-selected={bannerIndex === index}
                onClick={() => goTo(bannerIndex)}
              />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

export default Hero;
