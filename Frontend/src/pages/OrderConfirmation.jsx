import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { CheckCircle2, ClipboardList, ShoppingBag } from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import OrderReceipt from '../components/orders/OrderReceipt';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import './OrderJourney.css';

const AUTH_TOKEN_KEY = 'leasyt_access_token';

function readStoredToken() {
  for (const storage of [localStorage, sessionStorage]) {
    try {
      const token = storage.getItem(AUTH_TOKEN_KEY);
      if (typeof token === 'string' && token.trim()) {
        return token.trim();
      }
    } catch {
      continue;
    }
  }
  return null;
}

function getMatchingStateOrder(stateOrder, orderId) {
  if (!stateOrder || typeof stateOrder !== 'object') {
    return null;
  }
  if (
    orderId &&
    stateOrder.id !== orderId &&
    stateOrder.order_reference !== orderId
  ) {
    return null;
  }
  return stateOrder;
}

function OrderConfirmation() {
  const { orderId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { user, loading: authLoading, logout } = useAuth();

  const [order, setOrder] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [notFound, setNotFound] = useState(false);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    if (authLoading) {
      return undefined;
    }

    const token = readStoredToken();
    if (!user || !token) {
      setOrder(null);
      navigate('/login', {
        replace: true,
        state: { from: location },
      });
      return undefined;
    }

    const matchedStateOrder = getMatchingStateOrder(
      location.state?.order,
      orderId
    );
    if (matchedStateOrder) {
      setOrder(matchedStateOrder);
      setIsLoading(false);
      setLoadError('');
      setNotFound(false);
      return undefined;
    }

    const trimmedOrderId = typeof orderId === 'string' ? orderId.trim() : '';
    if (!trimmedOrderId) {
      setOrder(null);
      setIsLoading(false);
      setLoadError('');
      setNotFound(true);
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function loadOrderConfirmation() {
      setIsLoading(true);
      setLoadError('');
      setNotFound(false);
      setOrder(null);

      try {
        const data = await apiRequest(
          `/orders/${encodeURIComponent(trimmedOrderId)}`,
          {
            token,
            signal: controller.signal,
          }
        );

        if (!isActive || controller.signal.aborted) {
          return;
        }

        if (data && typeof data === 'object') {
          setOrder(data);
        } else {
          setNotFound(true);
        }
      } catch (err) {
        if (
          !isActive ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        if (err?.status === 401 || err?.status === 403) {
          logout();
          navigate('/login', {
            replace: true,
            state: { from: location, sessionExpired: true },
          });
          return;
        }

        if (err?.status === 404) {
          setNotFound(true);
        } else {
          setLoadError(
            err instanceof Error && err.message
              ? err.message
              : 'Unable to load order confirmation right now.'
          );
        }
      } finally {
        if (isActive && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadOrderConfirmation();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [
    orderId,
    location,
    authLoading,
    user,
    retryCount,
    logout,
    navigate,
  ]);

  const handleRetry = () => {
    setRetryCount((count) => count + 1);
  };

  return (
    <div className="order-journey-page">
      <Header />
      <main className="order-journey-main">
        <div className="order-journey-container">
          {authLoading || isLoading ? (
            <section
              className="order-journey-not-found"
              role="status"
              aria-live="polite"
            >
              <h1>Loading order confirmation...</h1>
              <p>Fetching your order summary.</p>
            </section>
          ) : loadError ? (
            <section className="order-journey-not-found" role="alert">
              <h1>Unable to load order confirmation</h1>
              <p>{loadError}</p>
              <div className="order-journey-actions">
                <button
                  type="button"
                  className="order-journey-primary"
                  onClick={handleRetry}
                >
                  Retry
                </button>
                <Link to="/my-orders" className="order-journey-secondary">
                  Go to My Orders
                </Link>
              </div>
            </section>
          ) : notFound || !order || !user ? (
            <section className="order-journey-not-found">
              <h1>Order confirmation unavailable</h1>
              <p>
                We could not find this order for the signed-in account.
              </p>
              <Link to="/my-orders">Go to My Orders</Link>
            </section>
          ) : (
            <>
              <header className="order-confirmation-heading" role="status">
                <span className="order-confirmation-heading__icon">
                  <CheckCircle2 size={30} aria-hidden="true" />
                </span>
                <p>Order placed</p>
                <h1>
                  Thank you,{' '}
                  {order.address?.recipient_name || user.name || 'Customer'}.
                </h1>
                <span>
                  Your order reference is{' '}
                  <strong>{order.order_reference}</strong>. Your rental order
                  has been recorded (prototype mode; no live payment was
                  processed).
                </span>
              </header>

              <OrderReceipt order={order} />

              <nav
                className="order-journey-actions"
                aria-label="Order confirmation actions"
              >
                <Link
                  to={`/orders/${encodeURIComponent(order.id)}`}
                  className="order-journey-primary"
                >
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
          )}
        </div>
      </main>
      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default OrderConfirmation;