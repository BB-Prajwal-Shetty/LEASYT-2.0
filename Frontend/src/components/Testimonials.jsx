import { Star } from 'lucide-react';
import './Testimonials.css';

const testimonials = [
  {
    name: 'Ananya R.',
    location: 'Koramangala',
    text: 'Rented a costume for a themed party. Delivery was quick and the quality was excellent. Returning was hassle-free.',
    rating: 5,
  },
  {
    name: 'Karthik M.',
    location: 'Indiranagar',
    text: 'Needed a camera lens for a weekend shoot. LEASYT made it simple and affordable. Will definitely use again.',
    rating: 5,
  },
  {
    name: 'Priya S.',
    location: 'HSR Layout',
    text: 'Great selection of books and accessories. The 3-hour delivery option saved me when I needed something last minute.',
    rating: 4,
  },
];

function Testimonials() {
  return (
    <section className="section testimonials">
      <div className="container">
        <h2 className="section-title">What Our Customers Say</h2>
        <p className="section-subtitle">
          Real experiences from renters across Bengaluru
        </p>

        <div className="testimonials-grid">
          {testimonials.map((t) => (
            <div key={t.name} className="testimonial-card">
              <div className="testimonial-rating">
                {Array.from({ length: t.rating }).map((_, i) => (
                  <Star key={i} size={16} fill="currentColor" />
                ))}
              </div>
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
