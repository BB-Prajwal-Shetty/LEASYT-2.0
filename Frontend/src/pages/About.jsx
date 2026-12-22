import { Link } from 'react-router-dom';
import InfoPage from '../components/site/InfoPage';

function About() {
  return (
    <InfoPage
      title="About LEASYT"
      eyebrow="An Online Rental Platform"
      summary="LEASYT is a Bengaluru-first rental platform concept designed to make it easier to explore everyday and occasion-use products without making every purchase permanent."
    >
      <section className="site-info-card">
        <h2>A simpler way to think about ownership</h2>
        <p>
          Some products are useful for a short time, a particular event, or an
          occasional need. Renting offers another way to access those items:
          choose what suits the need, use it for an agreed period, and return it
          according to clear rental terms.
        </p>
        <p>
          LEASYT presents this idea through a sample online catalogue. This
          frontend is a prototype; it does not connect customers to live
          inventory, suppliers, delivery, or payment services.
        </p>
      </section>

      <div className="site-info-grid">
        <section className="site-info-card">
          <span className="site-info-kicker">Our mission</span>
          <h2>Make access feel straightforward</h2>
          <p>
            The project aims to make the rental journey easier to understand,
            from discovering an item to reviewing dates, estimated charges, and
            the next steps before a booking.
          </p>
        </section>
        <section className="site-info-card">
          <span className="site-info-kicker">Convenience</span>
          <h2>Explore in one place</h2>
          <p>
            A digital catalogue can help people compare product options and
            consider a rental period before deciding what fits their plans.
            Listings on this site are examples, not current availability.
          </p>
        </section>
        <section className="site-info-card">
          <span className="site-info-kicker">Affordability</span>
          <h2>Consider use, not only ownership</h2>
          <p>
            Renting can be an alternative to buying an item that may only be
            needed temporarily. Any prices shown in this prototype are sample
            estimates, not a quote or promise of savings.
          </p>
        </section>
        <section className="site-info-card">
          <span className="site-info-kicker">Responsible reuse</span>
          <h2>Keep useful things in use</h2>
          <p>
            A rental model can encourage products to be used by more than one
            person over time. Responsible reuse depends on practical care,
            cleaning, maintenance, and clear return processes.
          </p>
        </section>
      </div>

      <section className="site-info-card">
        <h2>Starting with a Bengaluru-first concept</h2>
        <p>
          LEASYT is framed around a Bengaluru customer experience. The
          prototype uses Bengaluru examples in parts of the interface, but it
          does not confirm service coverage, delivery, or a live operating
          location.
        </p>
        <div className="site-info-actions">
          <Link className="site-info-button" to="/how-it-works">
            See how it works
          </Link>
          <Link
            className="site-info-button site-info-button--secondary"
            to="/categories/books"
          >
            Explore sample catalogue
          </Link>
        </div>
      </section>
    </InfoPage>
  );
}

export default About;
