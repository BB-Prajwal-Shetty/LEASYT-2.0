import { Navigate, Route, Routes } from 'react-router-dom';
import AdminDashboard from './AdminDashboard';
import AdminCustomers from './AdminCustomers';
import AdminLayout from './AdminLayout';
import AdminAnalytics from './AdminAnalytics';
import AdminLogin from './AdminLogin';
import AdminOrderDetails from './AdminOrderDetails';
import AdminOrders from './AdminOrders';
import AdminProducts from './AdminProducts';
import AdminSettings from './AdminSettings';
import AdminRouteGuard from './AdminRouteGuard';
import { AdminSessionProvider } from './AdminSessionContext';
import './admin.css';

function AdminRoutes() {
  return (
    <AdminSessionProvider>
      <Routes>
        <Route path="login" element={<AdminLogin />} />
        <Route element={<AdminRouteGuard />}>
          <Route element={<AdminLayout />}>
            <Route index element={<AdminDashboard />} />
            <Route path="orders" element={<AdminOrders />} />
            <Route path="orders/:orderId" element={<AdminOrderDetails />} />
            <Route path="products" element={<AdminProducts />} />
            <Route path="customers" element={<AdminCustomers />} />
            <Route path="analytics" element={<AdminAnalytics />} />
            <Route path="settings" element={<AdminSettings />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Routes>
    </AdminSessionProvider>
  );
}

export default AdminRoutes;
