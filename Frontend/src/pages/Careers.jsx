import { Link } from 'react-router-dom';
import InfoPage from '../components/site/InfoPage';

const ROLE_AREAS = [
  {
    title: 'Product and experience',
    description:
      'Explore ways to make product discovery, rental selection, and customer journeys clearer.',
  },
  {
    title: 'Engineering and data',
    description:
      'Consider the frontend, platform, and operational systems a rental service could need.',
  },
  {
    title: 'Catalogue and operations',
    description:
      'Think through product information, care, availability, handover, and return workflows.',
  },
  {
    title: 'Customer support',
    description:
      'Help shape useful guidance and a considerate customer experience for rental journeys.',
  },
];

function Careers() {
  return (
    <InfoPage
      title="Careers"
      eyebrow="Build the rental experience"
      summary="LEASYT is a project concept with room to explore the skills and ideas needed for a thoughtful rental platform."
    >
      <section className="site-info-card">
        <h2>Work areas to explore</h2>
        <p>
          The areas below are illustrative examples of disciplines that may be
          relevant to a rental technology platform. They are not job
          advertisements or current vacancies.
        </p>
        <div className="site-info-grid">
          {ROLE_AREAS.map((role) => (
            <article className="site-info-card" key={role.title}>
              <span className="site-info-kicker">Illustrative area</span>
              <h3>{role.title}</h3>
              <p>{role.description}</p>
            </article>
          ))}
        </div>
      </section>
      <section className="site-info-card">
        <h2>No advertised vacancies</h2>
        <p>
          There are no specific open roles listed on this page. The
          demonstration contact form does not send or store applications.
        </p>
        <div className="site-info-actions">
          <Link className="site-info-button" to="/contact?subject=Careers">
            Open demonstration contact form
          </Link>
          <Link className="site-info-button site-info-button--secondary" to="/about">
            Learn about LEASYT
          </Link>
        </div>
      </section>
    </InfoPage>
  );
}

export default Careers;
