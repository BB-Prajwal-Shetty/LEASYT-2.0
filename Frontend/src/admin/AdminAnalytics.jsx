import { useEffect, useMemo, useState } from 'react';
import { CalendarRange } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { apiRequest } from '../services/api';
import { useAdminSession } from './AdminSessionContext';
import { ORDER_STATUS_LABELS } from './AdminOrderStatusSelect';

const ANALYTICS_DATE_RANGES = [
  { value: '7d', label: 'Last 7 days', days: 7 },
  { value: '30d', label: 'Last 30 days', days: 30 },
  { value: '90d', label: 'Last 90 days', days: 90 },
  { value: '365d', label: 'Last 365 days', days: 365 },
];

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

function toUtcDateString(date) {
  return date.toISOString().slice(0, 10);
}

function computeUtcRange(days) {
  const end = new Date();
  const endUtc = new Date(
    Date.UTC(end.getUTCFullYear(), end.getUTCMonth(), end.getUTCDate())
  );
  const startUtc = new Date(endUtc);
  startUtc.setUTCDate(startUtc.getUTCDate() - (days - 1));
  return {
    startDate: toUtcDateString(startUtc),
    endDate: toUtcDateString(endUtc),
  };
}

function formatTrendDayLabel(dateString) {
  const [year, month, day] = dateString.split('-').map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  });
}

function buildTrendBuckets(dailyTrends) {
  if (!Array.isArray(dailyTrends) || dailyTrends.length === 0) {
    return [];
  }

  if (dailyTrends.length <= 7) {
    return dailyTrends.map((entry) => ({
      key: entry.date,
      label: formatTrendDayLabel(entry.date),
      orderCount: Number(entry.order_count || 0),
      paymentTotal: parseMoney(entry.successful_payment_total),
    }));
  }

  const bucketCount = 7;
  const buckets = [];
  for (let index = 0; index < bucketCount; index += 1) {
    const startIdx = Math.floor((index * dailyTrends.length) / bucketCount);
    const endIdx = Math.floor(((index + 1) * dailyTrends.length) / bucketCount);
    const slice = dailyTrends.slice(startIdx, endIdx);
    if (slice.length === 0) continue;

    const firstLabel = formatTrendDayLabel(slice[0].date);
    const lastLabel = formatTrendDayLabel(slice[slice.length - 1].date);

    buckets.push({
      key: `${slice[0].date}-${slice[slice.length - 1].date}`,
      label: slice.length === 1 ? firstLabel : `${firstLabel}–${lastLabel}`,
      orderCount: slice.reduce(
        (sum, item) => sum + Number(item.order_count || 0),
        0
      ),
      paymentTotal: slice.reduce(
        (sum, item) => sum + parseMoney(item.successful_payment_total),
        0
      ),
    });
  }

  return buckets;
}

function AdminAnalytics() {
  const { admin, token, logout } = useAdminSession();
  const navigate = useNavigate();
  const location = useLocation();

  const isSuperAdmin = Boolean(admin?.roles?.includes('super_admin'));

  const [range, setRange] = useState('30d');
  const [analytics, setAnalytics] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [restricted, setRestricted] = useState(false);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    if (!token) {
      return undefined;
    }

    if (!isSuperAdmin) {
      setIsLoading(false);
      setRestricted(true);
      setAnalytics(null);
      return undefined;
    }

    const rangeConfig =
      ANALYTICS_DATE_RANGES.find((entry) => entry.value === range) ||
      ANALYTICS_DATE_RANGES[1];
    const { startDate, endDate } = computeUtcRange(rangeConfig.days);

    const controller = new AbortController();
    let isActive = true;

    async function loadAnalytics() {
      setIsLoading(true);
      setLoadError('');
      setRestricted(false);

      const params = new URLSearchParams({
        start_date: startDate,
        end_date: endDate,
      });

      try {
        const data = await apiRequest(
          `/admin/dashboard?${params.toString()}`,
          {
            token,
            signal: controller.signal,
          }
        );

        if (!isActive || controller.signal.aborted) {
          return;
        }

        setAnalytics(data);
      } catch (err) {
        if (
          !isActive ||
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

        if (err?.status === 403) {
          setRestricted(true);
          setAnalytics(null);
        } else {
          setLoadError(
            err instanceof Error && err.message
              ? err.message
              : 'Unable to load analytics right now.'
          );
          setAnalytics(null);
        }
      } finally {
        if (isActive && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadAnalytics();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [token, isSuperAdmin, range, retryCount, logout, navigate, location]);

  const trendBuckets = useMemo(
    () => buildTrendBuckets(analytics?.daily_trends),
    [analytics]
  );
  const maxTrendCount = Math.max(
    1,
    ...trendBuckets.map((bucket) => bucket.orderCount)
  );
  const topProducts = Array.isArray(analytics?.top_rented_products)
    ? analytics.top_rented_products
    : [];
  const maxProductQuantity = Math.max(
    1,
    ...topProducts.map((product) => Number(product.total_quantity_rented || 0))
  );

  const overview = analytics?.overview;
  const revenue = analytics?.revenue_analytics;
  const inventory = analytics?.inventory_analytics;
  const countsByStatus = analytics?.order_analytics?.counts_by_status || {};
  const totalOrders = Number(overview?.total_orders || 0);

  return (
    <section className="admin-page">
      <header className="admin-page-heading admin-analytics-heading">
        <div>
          <p className="admin-eyebrow">ANALYTICS · LIVE BACKEND</p>
          <h1>Analytics</h1>
          <p>
            Platform order, payment, inventory, and top-product analytics from
            the backend dashboard API.
          </p>
        </div>
        <label className="admin-analytics-range">
          <CalendarRange size={17} aria-hidden="true" />
          <span className="admin-sr-only">Analytics date range</span>
          <select
            value={range}
            onChange={(event) => setRange(event.target.value)}
            disabled={isLoading || restricted}
          >
            {ANALYTICS_DATE_RANGES.map((option) => (
              <option value={option.value} key={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      </header>

      {isLoading ? (
        <section className="admin-section" role="status" aria-live="polite">
          <div className="admin-empty-state admin-empty-state--compact">
            <h2>Loading analytics...</h2>
            <p>Fetching metrics for the selected date range.</p>
          </div>
        </section>
      ) : restricted ? (
        <section className="admin-section" role="alert">
          <div className="admin-empty-state admin-empty-state--compact">
            <h2>Super administrator access required</h2>
            <p>
              Analytics endpoints require the <code>super_admin</code> role.
            </p>
          </div>
        </section>
      ) : loadError ? (
        <section className="admin-section" role="alert">
          <div className="admin-empty-state admin-empty-state--compact">
            <h2>Unable to load analytics</h2>
            <p>{loadError}</p>
            <button
              type="button"
              className="admin-button admin-button--secondary"
              onClick={() => setRetryCount((count) => count + 1)}
            >
              Retry
            </button>
          </div>
        </section>
      ) : analytics ? (
        <>
          <section
            className="admin-stats admin-analytics-stats"
            aria-label="Analytics summary"
          >
            <article className="admin-stat-card">
              <span>Orders</span>
              <strong>{totalOrders.toLocaleString('en-IN')}</strong>
              <small>
                {analytics.start_date} to {analytics.end_date} (UTC)
              </small>
            </article>
            <article className="admin-stat-card">
              <span>Net revenue</span>
              <strong>{formatCurrency(revenue?.net_revenue)}</strong>
              <small>
                {formatCurrency(revenue?.gross_successful_payments)} paid ·{' '}
                {formatCurrency(revenue?.completed_refunds)} refunded
              </small>
            </article>
            <article className="admin-stat-card">
              <span>Available inventory</span>
              <strong>
                {Number(inventory?.available_quantity || 0).toLocaleString(
                  'en-IN'
                )}
              </strong>
              <small>
                {Number(inventory?.reserved_quantity || 0)} reserved of{' '}
                {Number(inventory?.total_quantity || 0)} total
              </small>
            </article>
            <article className="admin-stat-card">
              <span>Total customers</span>
              <strong>
                {Number(overview?.total_customers || 0).toLocaleString('en-IN')}
              </strong>
              <small>
                {Number(overview?.active_products || 0)} active /{' '}
                {Number(overview?.inactive_products || 0)} inactive products
              </small>
            </article>
          </section>

          <div className="admin-analytics-grid">
            <section
              className="admin-section admin-analytics-trend"
              aria-labelledby="admin-trend-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-trend-title">Order trends</h2>
                  <p>
                    {analytics.start_date} to {analytics.end_date} (UTC)
                  </p>
                </div>
              </div>
              {totalOrders > 0 && trendBuckets.length > 0 ? (
                <div
                  className="admin-trend-chart"
                  role="list"
                  aria-label="Order trend buckets"
                >
                  {trendBuckets.map((bucket) => {
                    const height = bucket.orderCount
                      ? Math.max(8, (bucket.orderCount / maxTrendCount) * 100)
                      : 2;
                    return (
                      <div
                        className="admin-trend-column"
                        role="listitem"
                        aria-label={`${bucket.label}: ${bucket.orderCount} orders`}
                        key={bucket.key}
                      >
                        <span className="admin-trend-column__count">
                          {bucket.orderCount}
                        </span>
                        <div className="admin-trend-column__track">
                          <span
                            className="admin-trend-column__bar"
                            style={{ height: `${height}%` }}
                            aria-hidden="true"
                          />
                        </div>
                        <span className="admin-trend-column__label">
                          {bucket.label}
                        </span>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="admin-empty-state admin-empty-state--compact">
                  <p>No orders fall within this period.</p>
                </div>
              )}
            </section>

            <section
              className="admin-section admin-analytics-status"
              aria-labelledby="admin-status-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-status-title">Order status breakdown</h2>
                  <p>Counts across the selected UTC date range.</p>
                </div>
              </div>
              <ul className="admin-analytics-status-list">
                {Object.entries(ORDER_STATUS_LABELS).map(([status, label]) => {
                  const count = Number(countsByStatus[status] || 0);
                  const percentage = totalOrders
                    ? (count / totalOrders) * 100
                    : 0;
                  return (
                    <li key={status}>
                      <div className="admin-analytics-status-row">
                        <span className="admin-status-pill">{label}</span>
                        <strong>{count}</strong>
                      </div>
                      <div
                        className="admin-analytics-progress"
                        role="progressbar"
                        aria-label={`${label} share`}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={Math.round(percentage)}
                      >
                        <span style={{ width: `${percentage}%` }} />
                      </div>
                    </li>
                  );
                })}
              </ul>
            </section>

            <section
              className="admin-section admin-analytics-ranking"
              aria-labelledby="admin-popular-products-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-popular-products-title">
                    Top rented products
                  </h2>
                  <p>
                    Ranked by quantity rented in delivered, returned, and
                    completed orders.
                  </p>
                </div>
              </div>
              {topProducts.length > 0 ? (
                <ol className="admin-analytics-ranking-list">
                  {topProducts.map((product, index) => {
                    const qty = Number(product.total_quantity_rented || 0);
                    return (
                      <li key={product.product_id || `${product.product_name}-${index}`}>
                        <div className="admin-analytics-ranking-copy">
                          <strong>{product.product_name}</strong>
                          <span>
                            {qty} {qty === 1 ? 'unit' : 'units'}
                          </span>
                        </div>
                        <div
                          className="admin-analytics-progress"
                          role="progressbar"
                          aria-label={`${product.product_name} rented units`}
                          aria-valuemin={0}
                          aria-valuemax={maxProductQuantity}
                          aria-valuenow={qty}
                        >
                          <span
                            style={{
                              width: `${(qty / maxProductQuantity) * 100}%`,
                            }}
                          />
                        </div>
                      </li>
                    );
                  })}
                </ol>
              ) : (
                <div className="admin-empty-state admin-empty-state--compact">
                  <p>
                    No qualifying delivered, returned, or completed rentals in
                    this period.
                  </p>
                </div>
              )}
            </section>

            <section
              className="admin-section admin-analytics-ranking"
              aria-labelledby="admin-revenue-breakdown-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-revenue-breakdown-title">
                    Payment & inventory summary
                  </h2>
                  <p>
                    Recorded INR payments, refunds, and current warehouse stock.
                  </p>
                </div>
              </div>
              <div className="admin-price-breakdown" style={{ marginTop: '14px' }}>
                <div>
                  <span>Gross successful payments ({revenue?.currency || 'INR'})</span>
                  <strong>
                    {formatCurrency(revenue?.gross_successful_payments)}
                  </strong>
                </div>
                <div>
                  <span>Completed refunds ({revenue?.currency || 'INR'})</span>
                  <strong>{formatCurrency(revenue?.completed_refunds)}</strong>
                </div>
                <div className="admin-price-breakdown__total">
                  <span>Net revenue ({revenue?.currency || 'INR'})</span>
                  <strong>{formatCurrency(revenue?.net_revenue)}</strong>
                </div>
                <div>
                  <span>Total warehouse stock</span>
                  <strong>
                    {Number(inventory?.total_quantity || 0).toLocaleString(
                      'en-IN'
                    )}{' '}
                    units
                  </strong>
                </div>
                <div>
                  <span>Reserved stock</span>
                  <strong>
                    {Number(inventory?.reserved_quantity || 0).toLocaleString(
                      'en-IN'
                    )}{' '}
                    units
                  </strong>
                </div>
              </div>
            </section>
          </div>
        </>
      ) : null}
    </section>
  );
}

export default AdminAnalytics;