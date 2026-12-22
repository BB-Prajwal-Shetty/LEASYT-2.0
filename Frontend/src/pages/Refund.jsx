import { Link } from 'react-router-dom';
import InfoPage from '../components/site/InfoPage';

function Refund() {
  return (
    <InfoPage
      title="Refund Policy"
      eyebrow="Demo-only information"
      summary="The LEASYT frontend does not take payments or deposits. This page clarifies what the prototype's estimates and request controls mean."
    >
      <section className="site-info-card">
        <div className="site-info-callout">
          No payment, refundable deposit, refund, or deposit release is
          processed by this frontend demo.
        </div>
      </section>
      <section className="site-info-card">
        <h2>Rental charges and sample deposit estimates</h2>
        <p>
          Rental charges are sample estimates based on the displayed product
          price and selected demo dates. A separately displayed refundable
          deposit is illustrative only. Neither amount is charged, held, or
          collected by the prototype.
        </p>
      </section>
      <section className="site-info-card">
        <h2>Payments and refunds</h2>
        <p>
          The payment methods shown at checkout are prototype choices. No
          payment provider is connected and no transaction takes place, so this
          frontend cannot issue an actual refund or release a deposit. No
          refund timing, eligibility, or outcome is promised here.
        </p>
      </section>
      <section className="site-info-card">
        <h2>Cancellation and extension requests</h2>
        <p>
          Eligible order pages may let you record a cancellation or extension
          request in local browser storage for demonstration. The request does
          not reach a service team and does not cancel or extend a real rental.
          It does not create a refund entitlement.
        </p>
      </section>
      <section className="site-info-card">
        <h2>Returns and damage inspection</h2>
        <p>
          A local return request is a simulated interface state; the frontend
          does not arrange pickup, inspect a returned item, determine damage,
          or assess a charge. Any live rental operation would require its own
          communicated return and inspection process.
        </p>
      </section>
      <section className="site-info-card">
        <h2>Questions</h2>
        <p>
          Review the <Link to="/terms">Terms &amp; Conditions</Link> and{' '}
          <Link to="/faqs">FAQs</Link> for other prototype limitations. The
          <Link to="/contact"> Contact page</Link> lists existing project
          contact details; its form is demonstration-only and does not send
          messages.
        </p>
      </section>
    </InfoPage>
  );
}

export default Refund;
