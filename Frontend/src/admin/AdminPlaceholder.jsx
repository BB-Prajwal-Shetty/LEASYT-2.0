import { Link } from 'react-router-dom';
import { ArrowLeft, Construction } from 'lucide-react';

function AdminPlaceholder({ title, description }) {
  return (
    <section className="admin-page admin-placeholder">
      <Link className="admin-back-link" to="/admin">
        <ArrowLeft size={16} aria-hidden="true" />
        Dashboard
      </Link>
      <div className="admin-placeholder__icon" aria-hidden="true">
        <Construction size={25} />
      </div>
      <p className="admin-eyebrow">ADMIN DEMO · FOUNDATION</p>
      <h1>{title}</h1>
      <p>{description}</p>
      <p className="admin-data-disclosure" role="note">
        This section is not connected to live LEASYT data and will be built in a
        later admin batch.
      </p>
    </section>
  );
}

export default AdminPlaceholder;
