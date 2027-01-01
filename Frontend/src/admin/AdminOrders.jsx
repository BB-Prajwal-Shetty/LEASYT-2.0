import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Link,
  useLocation,
  useNavigate,
  useSearchParams,
} from 'react-router-dom';
import { ArrowRight, ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { apiRequest } from '../services/api';
import { useAdminSession } from './AdminSessionContext';
import AdminOrderStatusSelect, {
  ORDER_STATUS_LABELS,
} from './AdminOrderStatusSelect';

const PAGE_SIZE = 10;

function parseMoney(value) {
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value : 0;
  }
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : 0;
  }
  return 0;
}

function formatCurrency(amount) {
  return `₹${parseMoney(amount).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`;
}

function formatDate(dateString) {
  if (!dateString) return '';
  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

function AdminOrders() {
  const { token, logout } = useAdminSession();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();

  const customerIdFilter = (searchParams.get('customer_id') || '').trim();
  const initialStatus = searchParams.get('status') || 'all';

  const [orders, setOrders] = useState([]);
  const [totalOrders, setTotalOrders] = useState(0);
  const [currentPage, setCurrentPage] = useState(1);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [retryCount, setRetryCount] = useState(0);

  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState(
    Object.hasOwn(ORDER_STATUS_LABELS, initialStatus) ? initialStatus : 'all'
  );
  const [updatingId, setUpdatingId] = useState('');
  const [feedback, setFeedback] = useState(null);

  const isMountedRef = useRef(true);
  const controllersRef = useRef(new Set());

  useEffect(() => {
    isMountedRef.current = true;
    const controllers = controllersRef.current;
    return () => {
      isMountedRef.current = false;
      controllers.forEach((controller) => controller.abort());
      controllers.clear();
    };
  }, []);

  useEffect(() => {
    if (!token) {
      return undefined;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    let isActive = true;

    async function loadOrders() {
      setIsLoading(true);
      setLoadError('');

      const offset = (currentPage - 1) * PAGE_SIZE;
      const params = new URLSearchParams({
        offset: String(offset),
        limit: String(PAGE_SIZE),
      });
      if (statusFilter !== 'all') {
        params.set('status', statusFilter);
      }
      if (customerIdFilter) {
        params.set('customer_id', customerIdFilter);
      }

      try {
        const data = await apiRequest(`/admin/orders?${params.toString()}`, {
          token,
          signal: controller.signal,
        });

        if (!isActive || !isMountedRef.current || controller.signal.aborted) {
          return;
        }

        const items = Array.isArray(data?.items) ? data.items : [];
        const total =
          typeof data?.total === 'number' && Number.isFinite(data.total)
            ? Math.max(0, data.total)
            : items.length;

        setOrders(items);
        setTotalOrders(total);
      } catch (err) {
        if (
          !isActive ||
          !isMountedRef.current ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        if (
          err?.status === 401 ||
          (err?.status === 403 && /inactive/i.test(err?.message || ''))
        ) {
          logout();
          navigate('/admin/login', {
            replace: true,
            state: { from: location, sessionExpired: true },
          });
          return;
        }

        setOrders([]);
        setTotalOrders(0);
        setLoadError(
          err instanceof Error && err.message
            ? err.message
            : 'Unable to load orders right now.'
        );
      } finally {
        controllersRef.current.delete(controller);
        if (isActive && isMountedRef.current && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadOrders();

    return () => {
      isActive = false;
      controller.abort();
      controllersRef.current.delete(controller);
    };
  }, [
    token,
    currentPage,
    statusFilter,
    customerIdFilter,
    retryCount,
    logout,
    navigate,
    location,
  ]);

  const totalPages = Math.max(1, Math.ceil(totalOrders / PAGE_SIZE));

  useEffect(() => {
    if (!isLoading && !loadError && currentPage > totalPages) {
      setCurrentPage(totalPages);
    }
  }, [isLoading, loadError, currentPage, totalPages]);

  const filteredOrders = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    if (!normalizedQuery) {
      return orders;
    }

    return orders.filter((order) => {
      const searchableText = [
        order.order_reference,
        order.id,
        order.customer?.full_name,
        order.customer?.email,
        order.customer?.phone,
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return searchableText.includes(normalizedQuery);
    });
  }, [orders, query]);

  const handleStatusChange = async (orderId, nextStatus) => {
    if (updatingId || !token) {
      return;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    setUpdatingId(orderId);
    setFeedback(null);

    try {
      const updatedDetail = await apiRequest(
        `/admin/orders/${encodeURIComponent(orderId)}/status`,
        {
          method: 'PATCH',
          token,
          signal: controller.signal,
          body: { status: nextStatus },
        }
      );

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      setOrders((currentOrders) => {
        const mapped = currentOrders.map((order) =>
          order.id === updatedDetail.id
            ? {
                ...order,
                status: updatedDetail.status,
                updated_at: updatedDetail.updated_at,
              }
            : order
        );
        if (statusFilter !== 'all') {
          return mapped.filter((order) => order.status === statusFilter);
        }
        return mapped;
      });

      if (statusFilter !== 'all' && updatedDetail.status !== statusFilter) {
        setTotalOrders((currentTotal) => Math.max(0, currentTotal - 1));
      }

      setFeedback({
        type: 'success',
        message: `Order ${updatedDetail.order_reference} updated to ${
          ORDER_STATUS_LABELS[updatedDetail.status] || updatedDetail.status
        }.`,
      });
    } catch (error) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        error?.name === 'AbortError'
      ) {
        return;
      }

      if (
        error?.status === 401 ||
        (error?.status === 403 && /inactive/i.test(error?.message || ''))
      ) {
        logout();
        navigate('/admin/login', {
          replace: true,
          state: { from: location, sessionExpired: true },
        });
        return;
      }

      setFeedback({
        type: 'error',
        message:
          error instanceof Error && error.message
            ? error.message
            : 'The order status could not be updated.',
      });
    } finally {
      controllersRef.current.delete(controller);
      if (isMountedRef.current) {
        setUpdatingId('');
      }
    }
  };

  const handleStatusFilterChange = (nextFilter) => {
    setStatusFilter(nextFilter);
    setCurrentPage(1);
    setFeedback(null);
  };

  const clearCustomerFilter = () => {
    const nextParams = new URLSearchParams(searchParams);
    nextParams.delete('customer_id');
    setSearchParams(nextParams, { replace: true });
    setCurrentPage(1);
  };

  const handleRetry = () => {
    setRetryCount((count) => count + 1);
  };

  return (
    <section className="admin-page">
      <header className="admin-page-heading">
        <div>
          <p className="admin-eyebrow">ORDER MANAGEMENT · LIVE BACKEND</p>
          <h1>Orders</h1>
          <p>
            Review customer orders and apply forward fulfillment status
            transitions.
          </p>
        </div>
        <span className="admin-result-count">
          {filteredOrders.length} shown · {totalOrders} total
        </span>
      </header>

      <section
        className="admin-section admin-orders-panel"
        aria-label="Order filters and results"
      >
        <div className="admin-order-filters">
          <label className="admin-search-field">
            <Search size={18} aria-hidden="true" />
            <span className="admin-sr-only">Filter loaded orders</span>
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Filter current page by reference or customer"
            />
          </label>
          <label className="admin-filter-field">
            <span>Status</span>
            <select
              value={statusFilter}
              onChange={(event) => handleStatusFilterChange(event.target.value)}
            >
              <option value="all">All statuses</option>
              {Object.entries(ORDER_STATUS_LABELS).map(([value, label]) => (
                <option value={value} key={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {customerIdFilter && (
            <button
              type="button"
              className="admin-button admin-button--secondary"
              onClick={clearCustomerFilter}
            >
              Clear customer filter
            </button>
          )}
        </div>

        {feedback && (
          <p
            className={`admin-feedback admin-feedback--${feedback.type}`}
            role={feedback.type === 'error' ? 'alert' : 'status'}
          >
            {feedback.message}
          </p>
        )}

        {isLoading ? (
          <div className="admin-empty-state" role="status" aria-live="polite">
            <h2>Loading orders...</h2>
            <p>Fetching customer orders from the backend.</p>
          </div>
        ) : loadError ? (
          <div className="admin-empty-state" role="alert">
            <h2>Unable to load orders</h2>
            <p>{loadError}</p>
            <button
              type="button"
              className="admin-button admin-button--secondary"
              onClick={handleRetry}
            >
              Retry
            </button>
          </div>
        ) : filteredOrders.length > 0 ? (
          <>
            <div className="admin-table-scroll">
              <table className="admin-orders-table">
                <thead>
                  <tr>
                    <th scope="col">Order</th>
                    <th scope="col">Customer</th>
                    <th scope="col">Placed</th>
                    <th scope="col">Units</th>
                    <th scope="col">Total</th>
                    <th scope="col">Status</th>
                    <th scope="col">
                      <span className="admin-sr-only">Details</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {filteredOrders.map((order) => (
                    <tr key={order.id}>
                      <td>
                        <Link
                          className="admin-order-reference"
                          to={`/admin/orders/${encodeURIComponent(order.id)}`}
                        >
                          {order.order_reference}
                        </Link>
                      </td>
                      <td>
                        <span className="admin-table-primary">
                          {order.customer?.full_name || 'Customer'}
                        </span>
                        <small className="admin-table-secondary">
                          {order.customer?.email || ''}
                        </small>
                      </td>
                      <td>{formatDate(order.created_at)}</td>
                      <td>
                        {order.item_count}{' '}
                        {order.item_count === 1 ? 'unit' : 'units'}
                      </td>
                      <td>{formatCurrency(order.estimated_total)}</td>
                      <td>
                        <AdminOrderStatusSelect
                          orderId={order.order_reference || order.id}
                          status={order.status}
                          onChange={(nextStatus) =>
                            handleStatusChange(order.id, nextStatus)
                          }
                          disabled={updatingId === order.id}
                        />
                      </td>
                      <td>
                        <Link
                          className="admin-table-action"
                          to={`/admin/orders/${encodeURIComponent(order.id)}`}
                          aria-label={`View details for order ${order.order_reference}`}
                        >
                          <ArrowRight size={17} aria-hidden="true" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {totalPages > 1 && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: '12px',
                  padding: '14px 18px',
                  borderTop: '1px solid #edf0f2',
                }}
              >
                <span style={{ color: '#62717b', fontSize: '0.8rem' }}>
                  Page <strong>{currentPage}</strong> of{' '}
                  <strong>{totalPages}</strong>
                </span>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <button
                    type="button"
                    className="admin-button admin-button--secondary"
                    style={{ minHeight: '36px', fontSize: '0.8rem' }}
                    onClick={() => setCurrentPage((page) => Math.max(1, page - 1))}
                    disabled={currentPage <= 1 || isLoading}
                  >
                    <ChevronLeft size={15} aria-hidden="true" />
                    Previous
                  </button>
                  <button
                    type="button"
                    className="admin-button admin-button--secondary"
                    style={{ minHeight: '36px', fontSize: '0.8rem' }}
                    onClick={() =>
                      setCurrentPage((page) => Math.min(totalPages, page + 1))
                    }
                    disabled={currentPage >= totalPages || isLoading}
                  >
                    Next
                    <ChevronRight size={15} aria-hidden="true" />
                  </button>
                </div>
              </div>
            )}
          </>
        ) : (
          <div className="admin-empty-state">
            <h2>
              {totalOrders === 0 && statusFilter === 'all' && !customerIdFilter
                ? 'No orders yet'
                : 'No matching orders'}
            </h2>
            <p>
              {totalOrders === 0 && statusFilter === 'all' && !customerIdFilter
                ? 'Customer orders will appear here after checkout.'
                : 'Try a different page filter, status selection, or clear the search input.'}
            </p>
            {(query || statusFilter !== 'all' || customerIdFilter) && (
              <button
                type="button"
                className="admin-button admin-button--secondary"
                onClick={() => {
                  setQuery('');
                  setStatusFilter('all');
                  if (customerIdFilter) {
                    clearCustomerFilter();
                  } else {
                    setCurrentPage(1);
                  }
                }}
              >
                Clear filters
              </button>
            )}
          </div>
        )}
      </section>

      <p className="admin-data-disclosure" role="note">
        Status filtering and pagination query the backend directly; text search
        filters orders on the currently loaded page. Customer cancellation and
        return requests must be reviewed through the customer-request workflow.
      </p>
    </section>
  );
}

export default AdminOrders;