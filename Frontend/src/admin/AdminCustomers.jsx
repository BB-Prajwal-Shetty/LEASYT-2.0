import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { apiRequest } from '../services/api';
import { useAdminSession } from './AdminSessionContext';

const PAGE_SIZE = 10;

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

function AdminCustomers() {
  const { token, logout } = useAdminSession();
  const navigate = useNavigate();
  const location = useLocation();

  const [customers, setCustomers] = useState([]);
  const [totalCustomers, setTotalCustomers] = useState(0);
  const [currentPage, setCurrentPage] = useState(1);

  const [searchInput, setSearchInput] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const [activeFilter, setActiveFilter] = useState('all');

  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [retryCount, setRetryCount] = useState(0);

  const [selectedCustomerId, setSelectedCustomerId] = useState(null);
  const [customerDetail, setCustomerDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');

  const detailAbortRef = useRef(null);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      detailAbortRef.current?.abort();
      detailAbortRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!token) {
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function loadCustomers() {
      setIsLoading(true);
      setLoadError('');

      const offset = (currentPage - 1) * PAGE_SIZE;
      const params = new URLSearchParams({
        offset: String(offset),
        limit: String(PAGE_SIZE),
      });
      if (appliedSearch) {
        params.set('search', appliedSearch);
      }
      if (activeFilter === 'active') {
        params.set('is_active', 'true');
      } else if (activeFilter === 'inactive') {
        params.set('is_active', 'false');
      }

      try {
        const data = await apiRequest(
          `/admin/customers?${params.toString()}`,
          {
            token,
            signal: controller.signal,
          }
        );

        if (!isActive || !isMountedRef.current || controller.signal.aborted) {
          return;
        }

        const items = Array.isArray(data?.items) ? data.items : [];
        const total =
          typeof data?.total === 'number' && Number.isFinite(data.total)
            ? Math.max(0, data.total)
            : items.length;

        setCustomers(items);
        setTotalCustomers(total);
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

        setCustomers([]);
        setTotalCustomers(0);
        setLoadError(
          err instanceof Error && err.message
            ? err.message
            : 'Unable to load customers right now.'
        );
      } finally {
        if (isActive && isMountedRef.current && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadCustomers();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [
    token,
    currentPage,
    appliedSearch,
    activeFilter,
    retryCount,
    logout,
    navigate,
    location,
  ]);

  const totalPages = Math.max(1, Math.ceil(totalCustomers / PAGE_SIZE));

  const handleSearchSubmit = (event) => {
    event.preventDefault();
    setAppliedSearch(searchInput.trim());
    setCurrentPage(1);
  };

  const handleViewCustomer = async (customerId) => {
    if (!token || !customerId) {
      return;
    }

    if (selectedCustomerId === customerId && customerDetail) {
      setSelectedCustomerId(null);
      setCustomerDetail(null);
      setDetailError('');
      return;
    }

    detailAbortRef.current?.abort();
    const controller = new AbortController();
    detailAbortRef.current = controller;

    setSelectedCustomerId(customerId);
    setCustomerDetail(null);
    setDetailError('');
    setDetailLoading(true);

    try {
      const detail = await apiRequest(
        `/admin/customers/${encodeURIComponent(customerId)}`,
        {
          token,
          signal: controller.signal,
        }
      );

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      setCustomerDetail(detail);
    } catch (err) {
      if (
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

      setDetailError(
        err instanceof Error && err.message
          ? err.message
          : 'Unable to load customer details right now.'
      );
    } finally {
      if (detailAbortRef.current === controller) {
        detailAbortRef.current = null;
      }
      if (isMountedRef.current && !controller.signal.aborted) {
        setDetailLoading(false);
      }
    }
  };

  return (
    <section className="admin-page">
      <header className="admin-page-heading">
        <div>
          <p className="admin-eyebrow">CUSTOMER DIRECTORY · LIVE BACKEND</p>
          <h1>Customers</h1>
          <p>
            Browse registered LEASYT customers, saved addresses, and order
            history.
          </p>
        </div>
        <span className="admin-result-count">
          {customers.length} shown · {totalCustomers} total
        </span>
      </header>

      {selectedCustomerId && (
        <section
          className="admin-section admin-detail-card"
          aria-live="polite"
        >
          <div className="admin-section__heading">
            <div>
              <h2>
                {customerDetail
                  ? customerDetail.full_name
                  : 'Customer details'}
              </h2>
              <p>
                {customerDetail
                  ? `${customerDetail.email}${
                      customerDetail.phone ? ` · ${customerDetail.phone}` : ''
                    }`
                  : 'Loading customer profile...'}
              </p>
            </div>
            <button
              type="button"
              className="admin-button admin-button--secondary"
              style={{ minHeight: '36px', fontSize: '0.78rem' }}
              onClick={() => {
                detailAbortRef.current?.abort();
                setSelectedCustomerId(null);
                setCustomerDetail(null);
                setDetailError('');
              }}
            >
              Close
            </button>
          </div>

          {detailLoading ? (
            <p>Loading saved addresses and recent orders...</p>
          ) : detailError ? (
            <p className="admin-feedback admin-feedback--error" role="alert">
              {detailError}
            </p>
          ) : customerDetail ? (
            <div className="admin-order-detail-grid" style={{ marginTop: '16px' }}>
              <div className="admin-order-detail-main">
                <h3>Saved addresses ({customerDetail.addresses?.length || 0})</h3>
                {customerDetail.addresses?.length > 0 ? (
                  <div style={{ display: 'grid', gap: '8px', marginTop: '10px' }}>
                    {customerDetail.addresses.map((addr) => (
                      <div
                        key={addr.id}
                        style={{
                          padding: '10px 12px',
                          borderRadius: '8px',
                          background: '#f8fafb',
                          border: '1px solid #edf0f2',
                          fontSize: '0.8rem',
                        }}
                      >
                        <strong>
                          {addr.full_name}
                          {addr.is_default ? ' (Default)' : ''}
                        </strong>
                        <p style={{ margin: '4px 0 0', color: '#62717b' }}>
                          {addr.phone} ·{' '}
                          {[
                            addr.address_line_1,
                            addr.address_line_2,
                            addr.locality,
                            addr.landmark,
                            addr.city,
                            addr.state,
                            addr.postal_code,
                          ]
                            .filter(Boolean)
                            .join(', ')}
                        </p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p>No saved addresses for this customer.</p>
                )}
              </div>

              <div className="admin-order-detail-aside">
                <h3>Recent orders ({customerDetail.order_count || 0})</h3>
                {customerDetail.orders?.length > 0 ? (
                  <div style={{ display: 'grid', gap: '8px', marginTop: '10px' }}>
                    {customerDetail.orders.map((ord) => (
                      <Link
                        key={ord.id}
                        to={`/admin/orders/${encodeURIComponent(ord.id)}`}
                        className="admin-recent-order"
                      >
                        <span className="admin-recent-order__identity">
                          <strong>{ord.order_reference}</strong>
                          <small>{formatDate(ord.created_at)}</small>
                        </span>
                        <span className="admin-recent-order__meta">
                          <span className="admin-status-pill">{ord.status}</span>
                          <small>{formatCurrency(ord.estimated_total)}</small>
                        </span>
                      </Link>
                    ))}
                  </div>
                ) : (
                  <p>No orders placed yet.</p>
                )}
              </div>
            </div>
          ) : null}
        </section>
      )}

      <section
        className="admin-section admin-customers-panel"
        aria-label="Customer directory"
      >
        <form
          className="admin-order-filters admin-customer-filters"
          onSubmit={handleSearchSubmit}
        >
          <label className="admin-search-field">
            <Search size={18} aria-hidden="true" />
            <span className="admin-sr-only">Search customers</span>
            <input
              type="search"
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="Search name, email, or phone"
            />
          </label>
          <button
            type="submit"
            className="admin-button admin-button--secondary"
            style={{ minHeight: '43px' }}
          >
            Search
          </button>
          <label className="admin-filter-field">
            <span>Account status</span>
            <select
              value={activeFilter}
              onChange={(event) => {
                setActiveFilter(event.target.value);
                setCurrentPage(1);
              }}
            >
              <option value="all">All accounts</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </select>
          </label>
        </form>

        {isLoading ? (
          <div className="admin-empty-state" role="status" aria-live="polite">
            <h2>Loading customers...</h2>
            <p>Fetching customer records from the backend.</p>
          </div>
        ) : loadError ? (
          <div className="admin-empty-state" role="alert">
            <h2>Unable to load customers</h2>
            <p>{loadError}</p>
            <button
              type="button"
              className="admin-button admin-button--secondary"
              onClick={() => setRetryCount((count) => count + 1)}
            >
              Retry
            </button>
          </div>
        ) : customers.length > 0 ? (
          <>
            <div className="admin-table-scroll">
              <table className="admin-data-table admin-customers-table">
                <thead>
                  <tr>
                    <th scope="col">Customer</th>
                    <th scope="col">Phone</th>
                    <th scope="col">Status</th>
                    <th scope="col">Orders</th>
                    <th scope="col">Joined</th>
                    <th scope="col">
                      <span className="admin-sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {customers.map((customer) => (
                    <tr key={customer.id}>
                      <td>
                        <span className="admin-customer-name">
                          {customer.full_name}
                        </span>
                        <small className="admin-table-secondary">
                          {customer.email}
                        </small>
                      </td>
                      <td>{customer.phone || '—'}</td>
                      <td>
                        <span className="admin-status-pill">
                          {customer.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </td>
                      <td>
                        <Link
                          className="admin-customer-order-link"
                          to={`/admin/orders?customer_id=${encodeURIComponent(
                            customer.id
                          )}`}
                        >
                          {customer.order_count}{' '}
                          {customer.order_count === 1 ? 'order' : 'orders'}
                        </Link>
                      </td>
                      <td>{formatDate(customer.created_at)}</td>
                      <td>
                        <button
                          type="button"
                          className="admin-button admin-button--secondary admin-product-edit"
                          onClick={() => handleViewCustomer(customer.id)}
                        >
                          {selectedCustomerId === customer.id
                            ? 'Hide'
                            : 'Details'}
                        </button>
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
              {appliedSearch || activeFilter !== 'all'
                ? 'No matching customers'
                : 'No customers yet'}
            </h2>
            <p>
              {appliedSearch || activeFilter !== 'all'
                ? 'Try another search query or account status filter.'
                : 'Registered customer accounts will appear here.'}
            </p>
            {(appliedSearch || activeFilter !== 'all') && (
              <button
                type="button"
                className="admin-button admin-button--secondary"
                onClick={() => {
                  setSearchInput('');
                  setAppliedSearch('');
                  setActiveFilter('all');
                  setCurrentPage(1);
                }}
              >
                Clear filters
              </button>
            )}
          </div>
        )}
      </section>
    </section>
  );
}

export default AdminCustomers;