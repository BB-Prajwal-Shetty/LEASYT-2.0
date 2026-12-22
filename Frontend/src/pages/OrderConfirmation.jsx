import { useMemo } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { CheckCircle2, ClipboardList, ShoppingBag } from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import OrderReceipt from '../components/orders/OrderReceipt';
import { useAuth } from '../context/AuthContext';
import { getOrderForUser } from '../utils/orders';
import './OrderJourney.css';

function OrderConfirmation() {
  const { orderId } = useParams();
  const { user } = useAuth();
  const location = useLocation();
  const order = useMemo(
    () => getOrderForUser(user.email, orderId),
    [user.email, orderId]
  );

  return (
    <div className="order-journey-page">
      <Header />
      <main className="order-journey-main">
        <div className="order-journey-container">
          {order ? (
            <>
              <header className="order-confirmation-heading" role="status">
                <span className="order-confirmation-heading__icon">
                  <CheckCircle2 size={30} aria-hidden="true" />
                </span>
                <p>Demo order recorded</p>
                <h1>Thank you, {order.address.fullName || order.address.name}.</h1>
                <span>
                  Your order reference is <strong>{order.id}</strong>. This is a
                  local frontend demo; no booking or payment was submitted.
                </span>
              </header>
              {location.state?.cartClearError && (
                <p className="order-journey-alert" role="alert">
                  {location.state.cartClearError} You can review it in your cart.
                </p>
              )}
              <OrderReceipt order={order} />
              <nav className="order-journey-actions" aria-label="Order confirmation actions">
                <Link to={`/orders/${encodeURIComponent(order.id)}`} className="order-journey-primary">
                  View order details
                </Link>
                <Link to="/my-orders" className="order-journey-secondary">
                  <ClipboardList size={17} aria-hidden="true" />
                  My Orders
                </Link>
                <Link to="/" className="order-journey-secondary">
                  <ShoppingBag size={17} aria-hidden="true" />
                  Continue shopping
                </Link>
              </nav>
            </>
          ) : (
            <section className="order-journey-not-found">
              <h1>Order confirmation unavailable</h1>
              <p>
                This demo order is not saved for the signed-in account on this
                device.
              </p>
              <Link to="/my-orders">Go to My Orders</Link>
            </section>
          )}
        </div>
      </main>
      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default OrderConfirmation;
