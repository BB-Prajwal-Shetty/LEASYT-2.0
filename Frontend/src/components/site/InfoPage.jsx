import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { ChevronRight } from 'lucide-react';
import Header from '../Header';
import Footer from '../Footer';
import AIAssistantButton from '../AIAssistantButton';
import './InfoPage.css';

function InfoPage({ title, eyebrow, summary, children }) {
  useEffect(() => {
    const previousTitle = document.title;
    document.title = `${title} | LEASYT`;
    return () => {
      document.title = previousTitle;
    };
  }, [title]);

  return (
    <div className="site-info-page">
      <Header />
      <main className="site-info-main">
        <section className="site-info-hero">
          <div className="site-info-container">
            <nav className="site-info-breadcrumb" aria-label="Breadcrumb">
              <Link to="/">Home</Link>
              <ChevronRight size={14} aria-hidden="true" />
              <span aria-current="page">{title}</span>
            </nav>
            <p className="site-info-eyebrow">{eyebrow}</p>
            <h1>{title}</h1>
            <p className="site-info-summary">{summary}</p>
          </div>
        </section>
        <div className="site-info-container site-info-content">{children}</div>
      </main>
      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default InfoPage;
