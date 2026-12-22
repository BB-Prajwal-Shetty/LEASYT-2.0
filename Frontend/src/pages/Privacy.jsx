import InfoPage from '../components/site/InfoPage';

function Privacy() {
  return (
    <InfoPage
      title="Privacy Policy"
      eyebrow="Frontend demo data"
      summary="This page explains the information the LEASYT browser prototype uses and where its demo features store data."
    >
      <section className="site-info-card">
        <div className="site-info-callout">
          This frontend has no connected production backend or payment
          processing. Browser storage is local to the browser profile and
          device; it is not a secure account service or a substitute for
          production privacy controls.
        </div>
      </section>
      <section className="site-info-card">
        <h2>Information used in the demo</h2>
        <p>
          If you create or use a demo account, the interface uses the name,
          email address, and phone number you enter for the local profile and
          related account screens. Checkout can save the delivery details and
          selected prototype payment preference as part of a demo order. The
          contact form validates entered fields in the page but does not send
          or store its contents.
        </p>
      </section>
      <section className="site-info-card">
        <h2>Browser storage</h2>
        <ul>
          <li>
            The demo profile is stored under <code>leasyt_demo_session</code> in
            browser local or session storage. A normal session expires after
            12 hours; “Remember me” uses local storage for up to 30 days.
          </li>
          <li>
            Cart entries are stored in local storage under{' '}
            <code>leasyt_cart</code>.
          </li>
          <li>
            Demo orders and their checkout details are stored in local storage
            under <code>leasyt_orders</code>.
          </li>
          <li>
            Browser data can be removed through browser settings or by clearing
            site data. Doing so can remove the demo profile, cart, and saved
            orders from this browser.
          </li>
        </ul>
      </section>
      <section className="site-info-card">
        <h2>Passwords and identity documents</h2>
        <p>
          Signup and login password fields are used only within the form flow;
          passwords are not saved to the demo profile or sent to an
          authentication service. Checkout's optional government ID file
          picker validates basic file details in page state only. The file is
          not uploaded or saved with the order, and no identity verification
          occurs. Avoid selecting real identity documents in this prototype.
        </p>
      </section>
      <section className="site-info-card">
        <h2>No connected payment or production service</h2>
        <p>
          Payment choices, booking confirmation, delivery, order requests, and
          refunds are demonstration interactions. No payment processor,
          inventory service, delivery service, or customer-support backend is
          connected by this frontend. The prototype does not send demo account
          or order information to a LEASYT server.
        </p>
      </section>
      <section className="site-info-card">
        <h2>Limitations and future considerations</h2>
        <p>
          Browser storage is accessible to people and software using the same
          browser profile and should not be treated as confidential storage.
          This page describes current frontend behavior only; it does not
          claim production-grade security, encryption, or regulatory
          compliance. Before any live launch, data collection, retention,
          access, deletion, security, and service-provider practices would
          need to be designed and communicated for that service.
        </p>
      </section>
    </InfoPage>
  );
}

export default Privacy;
