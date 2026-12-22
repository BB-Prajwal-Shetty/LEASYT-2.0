import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Search } from 'lucide-react';
import { getAllDemoOrders, normalizeOrderEmail } from '../utils/orders';

function formatDate(dateString) {
  return new Date(dateString).toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

function getDemoCustomers(orders) {
  const customers = new Map();
  const newestFirst = [...orders].sort(
    (first, second) => Date.parse(second.createdAt) - Date.parse(first.createdAt)
  );

  newestFirst.forEach((order) => {
    const email = normalizeOrderEmail(order.userEmail);
    if (!email) return;

    const customer = customers.get(email) || {
      email,
      name:
        order.address.fullName ||
        order.address.name ||
        'Name not provided',
      orderCount: 0,
      rentalDays: 0,
      categories: new Set(),
      latestOrderId: order.id,
      latestOrderAt: order.createdAt,
    };

    customer.orderCount += 1;
    order.items.forEach((item) => {
      customer.rentalDays += (item.rentalDurationDays || item.days) * item.quantity;
      if (item.category) customer.categories.add(item.category);
    });
    customers.set(email, customer);
  });

  return [...customers.values()]
    .map((customer) => ({
      ...customer,
      categories: [...customer.categories],
    }))
    .sort((first, second) => first.name.localeCompare(second.name));
}

function AdminCustomers() {
  const [customers] = useState(() => getDemoCustomers(getAllDemoOrders()));
  const [search, setSearch] = useState('');
  const filteredCustomers = useMemo(() => {
    const query = search.trim().toLowerCase();
    return customers.filter(
      (customer) =>
        !query ||
        `${customer.name} ${customer.email}`.toLowerCase().includes(query)
    );
  }, [customers, search]);

  return (
    <section className="admin-page">
      <header className="admin-page-heading">
        <div>
          <p className="admin-eyebrow">CUSTOMER DIRECTORY · BROWSER-LOCAL DEMO</p>
          <h1>Customers</h1>
          <p>
            Customer summaries are derived only from orders stored in this
            browser. No illustrative identities are added.
          </p>
        </div>
        <span className="admin-result-count">
          {filteredCustomers.length} of {customers.length} customers
        </span>
      </header>

      <section className="admin-section admin-customers-panel" aria-label="Demo customer directory">
        <div className="admin-order-filters admin-customer-filters">
          <label className="admin-search-field">
            <Search size={18} aria-hidden="true" />
            <span className="admin-sr-only">Search customers</span>
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search customer name or email"
            />
          </label>
        </div>

        {filteredCustomers.length > 0 ? (
          <div className="admin-table-scroll">
            <table className="admin-data-table admin-customers-table">
              <thead>
                <tr>
                  <th scope="col">Customer</th>
                  <th scope="col">Demo orders</th>
                  <th scope="col">Rental activity</th>
                  <th scope="col">Latest demo order</th>
                </tr>
              </thead>
              <tbody>
                {filteredCustomers.map((customer) => (
                  <tr key={customer.email}>
                    <td>
                      <span className="admin-customer-name">{customer.name}</span>
                      <small className="admin-table-secondary">
                        {customer.email}
                      </small>
                    </td>
                    <td>{customer.orderCount}</td>
                    <td>
                      <strong>{customer.rentalDays}</strong>{' '}
                      {customer.rentalDays === 1 ? 'rental-day' : 'rental-days'}
                      {customer.categories.length > 0 && (
                        <small className="admin-table-secondary">
                          {customer.categories.join(', ')}
                        </small>
                      )}
                    </td>
                    <td>
                      <Link
                        className="admin-customer-order-link"
                        to={`/admin/orders/${encodeURIComponent(customer.latestOrderId)}`}
                      >
                        {formatDate(customer.latestOrderAt)}
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="admin-empty-state">
            <h2>{customers.length ? 'No matching customers' : 'No demo customers yet'}</h2>
            <p>
              {customers.length
                ? 'Try another name or email address.'
                : 'Customers appear after a demo order is saved in this browser. No customer records or sample identities are stored here yet.'}
            </p>
            {customers.length > 0 && search && (
              <button
                type="button"
                className="admin-button admin-button--secondary"
                onClick={() => setSearch('')}
              >
                Clear search
              </button>
            )}
          </div>
        )}
      </section>

      <p className="admin-data-disclosure" role="note">
        This directory contains only customer details already present in local
        demo orders. Addresses and phone numbers are intentionally not shown.
        No backend customer database is connected.
      </p>
    </section>
  );
}

export default AdminCustomers;
