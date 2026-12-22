import { useMemo, useState } from 'react';
import { CalendarRange } from 'lucide-react';
import { getAllDemoOrders } from '../utils/orders';
import { ANALYTICS_DATE_RANGES, calculateDemoAnalytics } from './analyticsData';

function formatCurrency(amount) {
  return `₹${Number(amount || 0).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`;
}

function AdminAnalytics() {
  const [range, setRange] = useState('30d');
  const [orders] = useState(() => getAllDemoOrders());
  const analytics = useMemo(
    () => calculateDemoAnalytics(orders, range),
    [orders, range]
  );
  const maxTrendCount = Math.max(
    1,
    ...analytics.trendBuckets.map((bucket) => bucket.orderCount)
  );
  const maxProductRentalDays = Math.max(
    1,
    ...analytics.popularProducts.map((product) => product.rentalDays)
  );
  const maxCategoryRentalDays = Math.max(
    1,
    ...analytics.popularCategories.map((category) => category.rentalDays)
  );

  return (
    <section className="admin-page">
      <header className="admin-page-heading admin-analytics-heading">
        <div>
          <p className="admin-eyebrow">ANALYTICS · BROWSER-LOCAL DEMO</p>
          <h1>Analytics</h1>
          <p>
            Explore order and rental activity recorded in this browser. Values
            are estimates, not live operations or actual revenue.
          </p>
        </div>
        <label className="admin-analytics-range">
          <CalendarRange size={17} aria-hidden="true" />
          <span className="admin-sr-only">Analytics date range</span>
          <select
            value={range}
            onChange={(event) => setRange(event.target.value)}
          >
            {ANALYTICS_DATE_RANGES.map((option) => (
              <option value={option.value} key={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      </header>

      <section className="admin-stats admin-analytics-stats" aria-label="Demo analytics summary">
        <article className="admin-stat-card">
          <span>Demo orders</span>
          <strong>{analytics.orderCount.toLocaleString('en-IN')}</strong>
          <small>Within selected range</small>
        </article>
        <article className="admin-stat-card">
          <span>Estimated rental charges</span>
          <strong>{formatCurrency(analytics.estimatedRentalCharges)}</strong>
          <small>Local estimate · not revenue</small>
        </article>
        <article className="admin-stat-card">
          <span>Rental activity</span>
          <strong>{analytics.rentalDays.toLocaleString('en-IN')}</strong>
          <small>{analytics.rentalDays === 1 ? 'rental-day' : 'rental-days'}</small>
        </article>
        <article className="admin-stat-card">
          <span>Demo customers</span>
          <strong>{analytics.customerCount.toLocaleString('en-IN')}</strong>
          <small>Unique emails in matching orders</small>
        </article>
      </section>

      <div className="admin-analytics-grid">
        <section
          className="admin-section admin-analytics-trend"
          aria-labelledby="admin-trend-title"
        >
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-trend-title">Recent order trends</h2>
              <p>{analytics.trendDescription} · selected period</p>
            </div>
          </div>
          {analytics.orderCount ? (
            <div className="admin-trend-chart" role="list" aria-label={analytics.trendDescription}>
              {analytics.trendBuckets.map((bucket) => {
                const height = bucket.orderCount
                  ? Math.max(8, (bucket.orderCount / maxTrendCount) * 100)
                  : 2;
                return (
                  <div
                    className="admin-trend-column"
                    role="listitem"
                    aria-label={`${bucket.label}: ${bucket.orderCount} demo orders`}
                    key={`${bucket.label}-${bucket.start.getTime()}`}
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
              <p>No demo orders fall within this period.</p>
            </div>
          )}
          {analytics.allTimeTrendNote && (
            <p className="admin-analytics-note">{analytics.allTimeTrendNote}</p>
          )}
        </section>

        <section
          className="admin-section admin-analytics-status"
          aria-labelledby="admin-status-title"
        >
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-status-title">Order status breakdown</h2>
              <p>Counts use the selected period.</p>
            </div>
          </div>
          <ul className="admin-analytics-status-list">
            {analytics.statusBreakdown.map((status) => {
              const percentage = analytics.orderCount
                ? (status.count / analytics.orderCount) * 100
                : 0;
              return (
                <li key={status.status}>
                  <div className="admin-analytics-status-row">
                    <span
                      className={`admin-status-pill admin-status-pill--${status.status}`}
                    >
                      {status.label}
                    </span>
                    <strong>{status.count}</strong>
                  </div>
                  <div
                    className="admin-analytics-progress"
                    role="progressbar"
                    aria-label={`${status.label} share`}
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
              <h2 id="admin-popular-products-title">Popular rental products</h2>
              <p>Ranked by rental-days in saved demo orders.</p>
            </div>
          </div>
          {analytics.popularProducts.length ? (
            <ol className="admin-analytics-ranking-list">
              {analytics.popularProducts.map((product) => (
                <li key={product.id}>
                  <div className="admin-analytics-ranking-copy">
                    <strong>{product.name}</strong>
                    <span>
                      {product.units} {product.units === 1 ? 'unit' : 'units'} ·{' '}
                      {product.rentalDays}{' '}
                      {product.rentalDays === 1 ? 'rental-day' : 'rental-days'}
                    </span>
                  </div>
                  <div
                    className="admin-analytics-progress"
                    role="progressbar"
                    aria-label={`${product.name} rental activity`}
                    aria-valuemin={0}
                    aria-valuemax={maxProductRentalDays}
                    aria-valuenow={product.rentalDays}
                  >
                    <span
                      style={{
                        width: `${(product.rentalDays / maxProductRentalDays) * 100}%`,
                      }}
                    />
                  </div>
                </li>
              ))}
            </ol>
          ) : (
            <div className="admin-empty-state admin-empty-state--compact">
              <p>Product rankings appear when demo rentals are recorded.</p>
            </div>
          )}
        </section>

        <section
          className="admin-section admin-analytics-ranking"
          aria-labelledby="admin-popular-categories-title"
        >
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-popular-categories-title">Popular categories</h2>
              <p>Rental activity grouped by category from order snapshots.</p>
            </div>
          </div>
          {analytics.popularCategories.length ? (
            <ol className="admin-analytics-ranking-list">
              {analytics.popularCategories.map((category) => (
                <li key={category.name}>
                  <div className="admin-analytics-ranking-copy">
                    <strong>{category.name}</strong>
                    <span>
                      {category.units} {category.units === 1 ? 'unit' : 'units'} ·{' '}
                      {category.rentalDays}{' '}
                      {category.rentalDays === 1 ? 'rental-day' : 'rental-days'}
                    </span>
                  </div>
                  <div
                    className="admin-analytics-progress"
                    role="progressbar"
                    aria-label={`${category.name} rental activity`}
                    aria-valuemin={0}
                    aria-valuemax={maxCategoryRentalDays}
                    aria-valuenow={category.rentalDays}
                  >
                    <span
                      style={{
                        width: `${(category.rentalDays / maxCategoryRentalDays) * 100}%`,
                      }}
                    />
                  </div>
                </li>
              ))}
            </ol>
          ) : (
            <div className="admin-empty-state admin-empty-state--compact">
              <p>Category rankings appear when demo rentals are recorded.</p>
            </div>
          )}
        </section>
      </div>

      <p className="admin-data-disclosure" role="note">
        Analytics are calculated from browser-local demo orders and the product
        details saved with each order. Rental charges are estimates only; no
        payments, live inventory, customer tracking, or production analytics
        are connected.
      </p>
    </section>
  );
}

export default AdminAnalytics;
