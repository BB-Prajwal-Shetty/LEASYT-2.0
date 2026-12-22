import { Link } from 'react-router-dom';
import InfoPage from '../components/site/InfoPage';

function Terms() {
  return (
    <InfoPage
      title="Terms & Conditions"
      eyebrow="Prototype information"
      summary="These terms describe the current LEASYT frontend demonstration. They are not terms for a live rental or booking service."
    >
      <section className="site-info-card">
        <div className="site-info-callout">
          LEASYT on this site is a frontend prototype. It does not create a
          real rental contract, confirm inventory, arrange delivery, or process
          a payment.
        </div>
      </section>
      <section className="site-info-card">
        <h2>1. Platform and prototype scope</h2>
        <p>
          The website demonstrates a customer-facing rental journey with sample
          catalogue content and local demo account, cart, and order features.
          Product details, estimates, selected payment methods, and order
          statuses are illustrative and are not offers or confirmations of
          service.
        </p>
      </section>
      <section className="site-info-card">
        <h2>2. Customer responsibilities and acceptable use</h2>
        <p>
          Use the prototype lawfully and do not enter payment credentials or
          sensitive identity information. Demo account details should be
          fictional or otherwise information you are comfortable keeping in
          browser storage. Do not attempt to disrupt the site or access another
          person's device or browser data.
        </p>
      </section>
      <section className="site-info-card">
        <h2>3. Rental dates and booking rules</h2>
        <p>
          Date selection and inclusive rental duration are used to preview
          sample estimates. A checkout confirmation saves a local demo order
          only; it does not reserve a product, establish a rental period, or
          bind a customer or supplier to a booking.
        </p>
      </section>
      <section className="site-info-card">
        <h2>4. Prices and sample deposits</h2>
        <p>
          Displayed rental charges, delivery amounts, discounts, and refundable
          deposit estimates are sample values. They may not represent a live
          price, actual deposit requirement, or amount due. This prototype does
          not collect or hold money.
        </p>
      </section>
      <section className="site-info-card">
        <h2>5. Payments and booking limitations</h2>
        <p>
          UPI, card, cash, PhonePe, Google Pay, and Paytm selections are
          interface choices for demonstration. No payment provider is
          connected, no card details should be entered, and no transaction is
          processed.
        </p>
      </section>
      <section className="site-info-card">
        <h2>6. Delivery and availability</h2>
        <p>
          Sample product listings and Bengaluru PIN-code checks do not provide
          live inventory, serviceability, a delivery window, or confirmed
          availability. Do not rely on the prototype for a real rental or
          delivery.
        </p>
      </section>
      <section className="site-info-card">
        <h2>7. Cancellations, returns, extensions, and damage</h2>
        <p>
          Any cancellation, return, or extension control records a simulated
          request locally. It does not contact an operator or alter an actual
          booking. No live return inspection, damage assessment, or fee is
          defined by this prototype.
        </p>
      </section>
      <section className="site-info-card">
        <h2>8. Accounts and local information</h2>
        <p>
          Sign-in is a local demonstration and does not verify identity.
          Profile, cart, and demo order information may be saved in browser
          storage on the current device. See the <Link to="/privacy">Privacy
          Policy</Link> for more detail.
        </p>
      </section>
      <section className="site-info-card">
        <h2>9. Changes and contact</h2>
        <p>
          Prototype content may change as the interface is developed. A future
          live service would need its own reviewed terms and operational
          policies. For the contact details shown in this project, visit{' '}
          <Link to="/contact">Contact</Link>; its web form does not send
          messages.
        </p>
      </section>
    </InfoPage>
  );
}

export default Terms;
