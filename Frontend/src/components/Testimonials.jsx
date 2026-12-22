import './Testimonials.css';

const testimonials = [
  {
    name: 'Catalogue browsing',
    location: 'Demo feature',
    text: 'Browse sample product cards and explore the available catalogue categories.',
  },
  {
    name: 'Rental dates',
    location: 'Demo feature',
    text: 'Choose dates on a product page to preview an estimate based on sample daily prices.',
  },
  {
    name: 'Checkout preview',
    location: 'Demo feature',
    text: 'Review a local demo order flow; no live order or payment is submitted.',
  },
];

function Testimonials() {
  return (
    <section className="section testimonials">
      <div className="container">
        <h2 className="section-title">Customer Journey Preview</h2>
        <p className="section-subtitle">
          Frontend feature previews — not customer reviews
        </p>

        <div className="testimonials-grid">
          {testimonials.map((t) => (
            <div key={t.name} className="testimonial-card">
              <p className="testimonial-text">"{t.text}"</p>
              <div className="testimonial-author">
                <strong>{t.name}</strong>
                <span>{t.location}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export default Testimonials;
