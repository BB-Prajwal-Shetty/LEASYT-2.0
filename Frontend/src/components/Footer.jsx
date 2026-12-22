import { Link } from 'react-router-dom';
import { Mail, Phone, MapPin } from 'lucide-react';
import './Footer.css';

const currentYear = new Date().getFullYear();

function Footer() {
  return (
    <footer className="footer">
      <div className="container footer-inner">
        <div className="footer-brand">
          <Link to="/" className="footer-logo">
            LEASYT
          </Link>
          <p>
            A Bengaluru-focused demo catalogue for books, costumes, jewellery,
            gadgets and accessories.
          </p>
        </div>

        <div className="footer-links">
          <div className="footer-col">
            <h4>Company</h4>
            <Link to="/about">About</Link>
            <Link to="/contact">Contact</Link>
            <Link to="/careers">Careers</Link>
          </div>
          <div className="footer-col">
            <h4>Support</h4>
            <Link to="/help">Help Centre</Link>
            <Link to="/faqs">FAQs</Link>
            <Link to="/how-it-works">How It Works</Link>
          </div>
          <div className="footer-col">
            <h4>Policies</h4>
            <Link to="/terms">Terms of Service</Link>
            <Link to="/privacy">Privacy Policy</Link>
            <Link to="/refund">Refund Policy</Link>
          </div>
          <div className="footer-col">
            <h4>Contact</h4>
            <a href="mailto:support@leasyt.in" className="footer-contact">
              <Mail size={16} />
              support@leasyt.in
            </a>
            <a href="tel:+916363238988" className="footer-contact">
              <Phone size={16} />
              +91 63 6323 8988
            </a>
            <span className="footer-contact">
              <MapPin size={16} />
              Bengaluru, India
            </span>
          </div>
        </div>
      </div>

      <div className="footer-bottom">
        <div className="container">
          <p>&copy; {currentYear} LEASYT. All rights reserved.</p>
        </div>
      </div>
    </footer>
  );
}

export default Footer;
