import { Link } from 'react-router-dom';
import { Instagram, Twitter, Facebook, Mail, Phone, MapPin } from 'lucide-react';
import './Footer.css';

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
          <div className="footer-social">
            <a href="https://www.instagram.com/prajwal_._shetty__/" target="_blank" rel="noopener noreferrer" aria-label="Instagram">
              <Instagram size={20} />
            </a>
            <a href="https://twitter.com" target="_blank" rel="noopener noreferrer" aria-label="Twitter">
              <Twitter size={20} />
            </a>
            <a href="https://facebook.com" target="_blank" rel="noopener noreferrer" aria-label="Facebook">
              <Facebook size={20} />
            </a>
          </div>
        </div>

        <div className="footer-links">
          <div className="footer-col">
            <h4>Company</h4>
            <Link to="/about">About</Link>
            <Link to="/help#help-contact-title">Contact</Link>
            <Link to="/careers">Careers</Link>
          </div>
          <div className="footer-col">
            <h4>Support</h4>
            <Link to="/help">Help Centre</Link>
            <Link to="/help#help-faqs">FAQs</Link>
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
          <p>&copy; {new Date().getFullYear()} LEASYT. All rights reserved.</p>
        </div>
      </div>
    </footer>
  );
}

export default Footer;
