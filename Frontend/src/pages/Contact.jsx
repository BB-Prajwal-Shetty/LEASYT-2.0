import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Mail, MapPin, Phone } from 'lucide-react';
import InfoPage from '../components/site/InfoPage';

const EMPTY_FORM = { name: '', email: '', subject: '', message: '' };

function Contact() {
  const [searchParams] = useSearchParams();
  const [formData, setFormData] = useState(() => ({
    ...EMPTY_FORM,
    subject: searchParams.get('subject') || '',
  }));
  const [errors, setErrors] = useState({});
  const [submitted, setSubmitted] = useState(false);

  const handleChange = (event) => {
    const { name, value } = event.target;
    setFormData((current) => ({ ...current, [name]: value }));
    setErrors((current) => ({ ...current, [name]: '' }));
    setSubmitted(false);
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    const nextErrors = {};
    if (formData.name.trim().length < 2) {
      nextErrors.name = 'Enter your name using at least 2 characters.';
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formData.email.trim())) {
      nextErrors.email = 'Enter a valid email address.';
    }
    if (!formData.subject.trim()) {
      nextErrors.subject = 'Enter a subject.';
    }
    if (formData.message.trim().length < 10) {
      nextErrors.message = 'Enter a message with at least 10 characters.';
    }
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    setSubmitted(true);
    setFormData(EMPTY_FORM);
  };

  return (
    <InfoPage
      title="Contact"
      eyebrow="Get in touch"
      summary="Find the contact details already listed in this project, or try the demonstration contact form."
    >
      <div className="site-info-contact-grid">
        <section
          className="site-info-card"
          aria-labelledby="contact-details-title"
        >
          <h2 id="contact-details-title">Contact details</h2>
          <p>
            These details are displayed in the existing LEASYT project. This
            page does not verify response times or support availability.
          </p>
          <ul className="site-info-contact-list">
            <li>
              <Mail size={18} aria-hidden="true" />
              <a href="mailto:support@leasyt.in">support@leasyt.in</a>
            </li>
            <li>
              <Phone size={18} aria-hidden="true" />
              <a href="tel:+916363238988">+91 63 6323 8988</a>
            </li>
            <li>
              <MapPin size={18} aria-hidden="true" />
              <span>Bengaluru, India</span>
            </li>
          </ul>
          <p className="site-info-callout">
            The form below is a frontend demonstration only. Submitting it does
            not send or save a message.
          </p>
          <p>
            Looking for a quick answer? Visit the <Link to="/faqs">FAQs</Link> or
            the <Link to="/help">Help Centre</Link>.
          </p>
        </section>

        <section
          className="site-info-card"
          aria-labelledby="contact-form-title"
        >
          <h2 id="contact-form-title">Demonstration contact form</h2>
          {submitted && (
            <p className="site-info-form-status" role="status">
              Form demonstration complete. No message was sent or stored.
            </p>
          )}
          <form className="site-info-form" onSubmit={handleSubmit} noValidate>
            <div className="site-info-field">
              <label htmlFor="contact-name">Name</label>
              <input
                autoComplete="name"
                id="contact-name"
                name="name"
                value={formData.name}
                onChange={handleChange}
                aria-invalid={Boolean(errors.name)}
                aria-describedby={errors.name ? 'contact-name-error' : undefined}
                required
              />
              {errors.name && (
                <span id="contact-name-error" role="alert">
                  {errors.name}
                </span>
              )}
            </div>
            <div className="site-info-field">
              <label htmlFor="contact-email">Email</label>
              <input
                autoComplete="email"
                id="contact-email"
                name="email"
                type="email"
                value={formData.email}
                onChange={handleChange}
                aria-invalid={Boolean(errors.email)}
                aria-describedby={errors.email ? 'contact-email-error' : undefined}
                required
              />
              {errors.email && (
                <span id="contact-email-error" role="alert">
                  {errors.email}
                </span>
              )}
            </div>
            <div className="site-info-field">
              <label htmlFor="contact-subject">Subject</label>
              <input
                id="contact-subject"
                name="subject"
                value={formData.subject}
                onChange={handleChange}
                aria-invalid={Boolean(errors.subject)}
                aria-describedby={errors.subject ? 'contact-subject-error' : undefined}
                required
              />
              {errors.subject && (
                <span id="contact-subject-error" role="alert">
                  {errors.subject}
                </span>
              )}
            </div>
            <div className="site-info-field">
              <label htmlFor="contact-message">Message</label>
              <textarea
                id="contact-message"
                name="message"
                rows="5"
                value={formData.message}
                onChange={handleChange}
                aria-invalid={Boolean(errors.message)}
                aria-describedby={errors.message ? 'contact-message-error' : undefined}
                required
              />
              {errors.message && (
                <span id="contact-message-error" role="alert">
                  {errors.message}
                </span>
              )}
            </div>
            <button type="submit" className="site-info-button">
              Preview form submission
            </button>
          </form>
        </section>
      </div>
    </InfoPage>
  );
}

export default Contact;
