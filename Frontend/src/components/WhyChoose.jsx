import { ShieldCheck, Clock, IndianRupee, Headphones } from 'lucide-react';
import './WhyChoose.css';

const reasons = [
  {
    icon: ShieldCheck,
    title: 'Browse the Demo Catalogue',
    description:
      'Explore sample listings across five categories. Live inventory is not connected.',
  },
  {
    icon: Clock,
    title: 'Choose Rental Dates',
    description:
      'Select dates and see an illustrative rental estimate based on the daily price.',
  },
  {
    icon: IndianRupee,
    title: 'Review the Estimate',
    description:
      'See sample rental, deposit and delivery amounts. No payment is processed.',
  },
  {
    icon: Headphones,
    title: 'Help & Guidance',
    description:
      'Browse FAQs and contact details; support requests are not handled in this demo.',
  },
];

function WhyChoose() {
  return (
    <section className="section why-choose">
      <div className="container">
        <h2 className="section-title">Why Choose LEASYT</h2>
        <p className="section-subtitle">
          Built for convenience, trust and value
        </p>

        <div className="reasons-grid">
          {reasons.map((item) => (
            <div key={item.title} className="reason-card">
              <div className="reason-icon">
                <item.icon size={26} />
              </div>
              <h3>{item.title}</h3>
              <p>{item.description}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export default WhyChoose;
