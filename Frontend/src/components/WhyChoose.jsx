import { ShieldCheck, Clock, IndianRupee, Headphones } from 'lucide-react';
import './WhyChoose.css';

const reasons = [
  {
    icon: ShieldCheck,
    title: 'Verified Quality',
    description: 'Every product is inspected and verified before it reaches you.',
  },
  {
    icon: Clock,
    title: 'Flexible Durations',
    description: 'Rent for a day, a week or longer — pricing adjusts to your needs.',
  },
  {
    icon: IndianRupee,
    title: 'Transparent Pricing',
    description: 'Clear daily rates and refundable deposits. No hidden charges.',
  },
  {
    icon: Headphones,
    title: 'Dedicated Support',
    description: 'Our team is available to help with orders, returns and queries.',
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
