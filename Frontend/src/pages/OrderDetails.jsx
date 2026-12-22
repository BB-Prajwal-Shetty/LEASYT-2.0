import { useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Ban, CalendarPlus, ClipboardList, RotateCcw } from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import OrderReceipt from '../components/orders/OrderReceipt';
import { useAuth } from '../context/AuthContext';
import { addRentalDays, toDateInputValue } from '../utils/cart';
import { getOrderForUser, recordOrderRequest } from '../utils/orders';
import './OrderJourney.css';

const REQUEST_ACTIONS = [
  {
    type: 'cancellation',
    label: 'Record demo cancellation request',
    icon: Ban,
  },
  {
    type: 'extension',
    label: 'Record demo extension request',
    icon: CalendarPlus,
  },
  {
    type: 'return',
    label: 'Record demo return request',
    icon: RotateCcw,
  },
];

function OrderDetails() {
  const { orderId } = useParams();
  const { user } = useAuth();
  const [order, setOrder] = useState(() =>
    getOrderForUser(user.email, orderId)
  );
  const [pendingAction, setPendingAction] = useState(null);
  const [actionError, setActionError] = useState('');
  const [actionMessage, setActionMessage] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const requestLock = useRef(false);
  const [today] = useState(() => toDateInputValue(new Date()));
  const rentalHasStarted =
    Boolean(today) &&
    (order?.items.some((item) => item.startDate <= today) || false);
  const rentalIsOpen =
    Boolean(today) &&
    (order?.items.some(
      (item) => addRentalDays(item.startDate, item.days) >= today
    ) ||
      false);

  const handleRequest = () => {
    if (!pendingAction || requestLock.current) return;
    requestLock.current = true;
    setIsSaving(true);
    setActionError('');
    try {
      const updatedOrder = recordOrderRequest(
        orderId,
        user.email,
        pendingAction
      );
      setOrder(updatedOrder);
      setActionMessage(
        `Your ${pendingAction} request is recorded in this local demo only.`
      );
      setPendingAction(null);
    } catch (error) {
      setActionError(
        error instanceof Error
          ? error.message
          : 'Unable to save this demo request on this device.'
      );
    } finally {
      requestLock.current = false;
      setIsSaving(false);
    }
  };

  return (
    <div className="order-journey-page">
      <Header />
      <main className="order-journey-main">
        <div className="order-journey-container">
          {order ? (
            <>
              <header className="order-detail-heading">
                <Link to="/my-orders" className="order-detail-back">
                  <ArrowLeft size={16} aria-hidden="true" />
                  Back to My Orders
                </Link>
                <p>Rental booking details · demo</p>
                <h1>Order details</h1>
              </header>
              <OrderReceipt order={order} />

              <section className="order-lifecycle-card" aria-labelledby="order-lifecycle-title">
                <div>
                  <p className="order-lifecycle-eyebrow">Booking lifecycle preview</p>
                  <h2 id="order-lifecycle-title">Manage this demo order</h2>
                  <p>
                    Requests below are saved locally for demonstration. They do
                    not cancel a real booking, change rental dates or prices,
                    arrange a return, process a refund, or contact support.
                  </p>
                </div>

                {order.customerRequest ? (
                  <div className="order-request-status" role="status">
                    <strong>
                      {order.customerRequest.type.charAt(0).toUpperCase() +
                        order.customerRequest.type.slice(1)}{' '}
                      request recorded · demo
                    </strong>
                    <span>
                      Only one lifecycle request can be recorded per demo order;
                      no further action is available.
                    </span>
                  </div>
                ) : (
                  <div className="order-lifecycle-actions">
                    {REQUEST_ACTIONS.map((action) => {
                      const ActionIcon = action.icon;
                      const disabled =
                        (action.type === 'cancellation' && rentalHasStarted) ||
                        (action.type === 'extension' && !rentalIsOpen) ||
                        (action.type === 'return' && !rentalHasStarted);
                      return (
                        <button
                          key={action.type}
                          type="button"
                          className="order-lifecycle-button"
                          disabled={disabled}
                          title={
                            action.type === 'cancellation' && rentalHasStarted
                              ? 'Cancellation requests are available before the rental starts.'
                              : action.type === 'extension' && !rentalIsOpen
                                ? 'The rental period has ended.'
                                : action.type === 'return' && !rentalHasStarted
                                  ? 'Return requests become available when the rental starts.'
                                  : undefined
                          }
                          onClick={() => {
                            setPendingAction(action.type);
                            setActionError('');
                            setActionMessage('');
                          }}
                        >
                          <ActionIcon size={16} aria-hidden="true" />
                          {action.label}
                        </button>
                      );
                    })}
                  </div>
                )}

                {pendingAction && (
                  <div className="order-request-confirm" role="group" aria-label="Confirm demo request">
                    <p>
                      Record a <strong>{pendingAction}</strong> request for this
                      order in the local demo?
                    </p>
                    <button
                      type="button"
                      className="order-journey-primary"
                      onClick={handleRequest}
                      disabled={isSaving}
                    >
                      {isSaving ? 'Saving…' : 'Confirm demo request'}
                    </button>
                    <button
                      type="button"
                      className="order-request-cancel"
                      onClick={() => setPendingAction(null)}
                      disabled={isSaving}
                    >
                      Keep order unchanged
                    </button>
                  </div>
                )}

                {actionError && (
                  <p className="order-journey-alert" role="alert">{actionError}</p>
                )}
                {actionMessage && (
                  <p className="order-request-success" role="status">{actionMessage}</p>
                )}
                <p className="order-lifecycle-note">
                  <ClipboardList size={15} aria-hidden="true" />
                  Live tracking, cancellation approval, rental extension, return
                  pickup, and deposit refunds are not available in this frontend.
                </p>
              </section>
            </>
          ) : (
            <section className="order-journey-not-found">
              <h1>Order not found</h1>
              <p>
                This order is not saved for the signed-in account on this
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

export default OrderDetails;
