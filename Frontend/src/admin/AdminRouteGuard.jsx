import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAdminSession } from './AdminSessionContext';

function AdminRouteGuard() {
  const { session } = useAdminSession();
  const location = useLocation();

  if (!session) {
    return <Navigate to="/admin/login" state={{ from: location }} replace />;
  }

  return <Outlet />;
}

export default AdminRouteGuard;
