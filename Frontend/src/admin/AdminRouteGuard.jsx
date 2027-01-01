import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAdminSession } from './AdminSessionContext';

function AdminRouteGuard() {
  const { admin, loading } = useAdminSession();
  const location = useLocation();

  if (loading) {
    return (
      <main className="admin-login-page">
        <section
          className="admin-login-card"
          role="status"
          aria-live="polite"
        >
          <p className="admin-eyebrow">LEASYT ADMIN</p>
          <h1>Verifying session...</h1>
          <p className="admin-login-intro">
            Checking your administrator credentials.
          </p>
        </section>
      </main>
    );
  }

  if (!admin) {
    return <Navigate to="/admin/login" state={{ from: location }} replace />;
  }

  return <Outlet />;
}

export default AdminRouteGuard;