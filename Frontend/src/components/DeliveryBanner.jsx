import { Zap, MapPin } from 'lucide-react';
import './DeliveryBanner.css';

function DeliveryBanner() {
  return (
    <section className="delivery-banner">
      <div className="container delivery-banner-inner">
        <div className="delivery-icon">
          <Zap size={32} />
        </div>
        <div className="delivery-content">
          <h2>3-Hour Delivery Across Bengaluru</h2>
          <p>
            Eligible orders placed within serviceable pin codes are delivered
            within three hours. Check availability at checkout.
          </p>
        </div>
        <div className="delivery-areas">
          <MapPin size={18} />
          <span>Koramangala · Indiranagar · HSR · Whitefield · Jayanagar · and more</span>
        </div>
      </div>
    </section>
  );
}

export default DeliveryBanner;
