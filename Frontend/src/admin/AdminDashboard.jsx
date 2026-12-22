import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { PRODUCTS } from '../data/categoryData';

const DEMO_STATS = [
  {
    label: 'Orders',
    value: '—',
    note: 'No live order feed',
  },
  {
    label: 'Sample products',
    value: PRODUCTS.length.toString(),
    note: 'From the current demo catalogue',
  },
  {
    label: 'Customers',
    value: '—',
    note: 'No customer directory available',
  },
  {
    label: 'Inventory',
    value: 'Demo only',
    note: 'Live stock is not connected',
  },
];

const ADMIN_SECTIONS = [
  { title: 'Orders', description: 'Review demo order flows and statuses.', to: '/admin/orders' },
  { title: 'Products', description: 'Explore the sample catalogue and demo inventory.', to: '/admin/products' },
  { title: 'Customers', description: 'Preview the planned customer directory.', to: '/admin/customers' },
];

function AdminDashboard() {
  return (
    <div className="admin-page">
      <section className="admin-welcome">
        <p className="admin-eyebrow">OVERVIEW · DEMO DATA</p>
        <h1>Welcome to LEASYT Admin</h1>
        <p>
          This is the foundation for managing the rental platform. The values
          below are placeholders or sample catalogue data, not live business
          metrics.
        </p>
      </section>

      <section className="admin-stats" aria-label="Demo statistics">
        {DEMO_STATS.map((stat) => (
          <article className="admin-stat-card" key={stat.label}>
            <span>{stat.label}</span>
            <strong>{stat.value}</strong>
            <small>{stat.note}</small>
          </article>
        ))}
      </section>

      <section className="admin-section" aria-labelledby="admin-sections-title">
        <div className="admin-section__heading">
          <div>
            <h2 id="admin-sections-title">Admin sections</h2>
            <p>Choose an area to preview. Management tools will be added in later batches.</p>
          </div>
        </div>
        <div className="admin-section-links">
          {ADMIN_SECTIONS.map((section) => (
            <Link
              className="admin-section-link"
              to={section.to}
              key={section.to}
            >
              <span>
                <strong>{section.title}</strong>
                <small>{section.description}</small>
              </span>
              <ArrowRight size={18} aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>

      <p className="admin-data-disclosure" role="note">
        Demo authentication is browser-local and does not protect data. No
        orders, customers, payments, or inventory are loaded from a backend.
      </p>
    </div>
  );
}

export default AdminDashboard;
