import { Navigate, Route, Routes } from 'react-router-dom';
import AdminDashboard from './AdminDashboard';
import AdminLayout from './AdminLayout';
import AdminLogin from './AdminLogin';
import AdminPlaceholder from './AdminPlaceholder';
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
            <Route
              path="orders"
              element={
                <AdminPlaceholder
                  title="Orders"
                  description="The order list, details, and demo status controls are planned for a later batch."
                />
              }
            />
            <Route
              path="products"
              element={
                <AdminPlaceholder
                  title="Products"
                  description="Product and inventory management will be added in a later batch."
                />
              }
            />
            <Route
              path="customers"
              element={
                <AdminPlaceholder
                  title="Customers"
                  description="Customer records are not available in the current frontend demo."
                />
              }
            />
            <Route
              path="analytics"
              element={
                <AdminPlaceholder
                  title="Analytics"
                  description="Basic analytics will be based on clearly labelled demo data in a later batch."
                />
              }
            />
            <Route
              path="settings"
              element={
                <AdminPlaceholder
                  title="Settings"
                  description="Admin preferences and integration notes are planned for a later batch."
                />
              }
            />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Routes>
    </AdminSessionProvider>
  );
}

export default AdminRoutes;
