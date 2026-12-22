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
          <h2>Bengaluru Rental Preview</h2>
          <p>
            Browse the demo catalogue. Delivery coverage and timing are not
            connected to live availability yet.
          </p>
        </div>
        <div className="delivery-areas">
          <MapPin size={18} />
          <span>Demo products · No live inventory</span>
        </div>
      </div>
    </section>
  );
}

export default DeliveryBanner;
