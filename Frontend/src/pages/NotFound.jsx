import { Link } from 'react-router-dom';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import './NotFound.css';

function NotFound() {
  return (
    <div className="not-found-page">
      <Header />
      <main className="not-found-main">
        <section className="not-found-card" aria-labelledby="not-found-title">
          <span className="not-found-code">404</span>
          <h1 id="not-found-title">We couldn&apos;t find that page</h1>
          <p>
            The page may have moved or is not available yet. Return to LEASYT
            and continue browsing the demo catalogue.
          </p>
          <Link to="/" className="not-found-home-link">
            Back to Home
          </Link>
        </section>
      </main>
      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default NotFound;
