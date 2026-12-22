import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  ClipboardList,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Settings,
  Store,
  Users,
  X,
} from 'lucide-react';
import { useAdminSession } from './AdminSessionContext';

const ADMIN_NAV_ITEMS = [
  { label: 'Dashboard', to: '/admin', icon: LayoutDashboard, end: true },
  { label: 'Orders', to: '/admin/orders', icon: ClipboardList },
  { label: 'Products', to: '/admin/products', icon: Package },
  { label: 'Customers', to: '/admin/customers', icon: Users },
  { label: 'Analytics', to: '/admin/analytics', icon: BarChart3 },
  { label: 'Settings', to: '/admin/settings', icon: Settings },
];

function AdminLayout() {
  const { session, endDemoSession } = useAdminSession();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const menuButtonRef = useRef(null);
  const sidebarRef = useRef(null);

  const closeSidebar = () => {
    setSidebarOpen(false);
    if (window.matchMedia('(max-width: 780px)').matches) {
      window.requestAnimationFrame(() => menuButtonRef.current?.focus());
    }
  };

  useEffect(() => {
    if (
      !sidebarOpen ||
      !window.matchMedia('(max-width: 780px)').matches
    ) {
      return undefined;
    }
    sidebarRef.current
      ?.querySelector('.admin-sidebar__close')
      ?.focus();
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') closeSidebar();
      if (event.key === 'Tab') {
        const focusable = sidebarRef.current?.querySelectorAll(
          'a[href], button:not([disabled])'
        );
        if (!focusable?.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [sidebarOpen]);

  const handleLogout = () => {
    endDemoSession();
    navigate('/admin/login', { replace: true });
  };

  const navigation = (
    <nav className="admin-navigation" aria-label="Admin navigation">
      {ADMIN_NAV_ITEMS.map(({ label, to, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            `admin-navigation__link${isActive ? ' is-active' : ''}`
          }
          onClick={closeSidebar}
        >
          <Icon size={19} aria-hidden="true" />
          <span>{label}</span>
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="admin-shell">
      {sidebarOpen && (
        <button
          type="button"
          className="admin-sidebar-backdrop"
          onClick={closeSidebar}
          aria-label="Dismiss admin navigation backdrop"
        />
      )}
      <aside
        ref={sidebarRef}
        id="admin-sidebar"
        className={`admin-sidebar${sidebarOpen ? ' is-open' : ''}`}
        aria-label="Admin sidebar"
      >
        <div className="admin-sidebar__brand">
          <Link to="/admin" onClick={() => setSidebarOpen(false)}>
            <span className="admin-brand-mark" aria-hidden="true">L</span>
            <span>
              <strong>LEASYT</strong>
              <small>Admin demo</small>
            </span>
          </Link>
          <button
            type="button"
            className="admin-sidebar__close"
            onClick={closeSidebar}
            aria-label="Close admin navigation"
          >
            <X size={20} aria-hidden="true" />
          </button>
        </div>
        {navigation}
        <div className="admin-sidebar__bottom">
          <p>Local demo environment</p>
          <Link to="/" onClick={() => setSidebarOpen(false)}>
            <Store size={17} aria-hidden="true" />
            View customer website
          </Link>
        </div>
      </aside>

      <div className="admin-main">
        <header className="admin-topbar">
          <button
            ref={menuButtonRef}
            type="button"
            className="admin-menu-toggle"
            onClick={() => setSidebarOpen((open) => !open)}
            aria-label={sidebarOpen ? 'Close admin menu' : 'Open admin menu'}
            aria-expanded={sidebarOpen}
            aria-controls="admin-sidebar"
          >
            {sidebarOpen ? (
              <X size={21} aria-hidden="true" />
            ) : (
              <Menu size={21} aria-hidden="true" />
            )}
          </button>
          <div className="admin-topbar__context">
            <span className="admin-topbar__title">Admin portal</span>
            <span className="admin-demo-badge">DEMO</span>
          </div>
          <div className="admin-topbar__account">
            <span className="admin-topbar__email" title={session.email}>
              {session.email}
            </span>
            <button
              type="button"
              className="admin-logout-button"
              onClick={handleLogout}
            >
              <LogOut size={17} aria-hidden="true" />
              <span>Sign out</span>
            </button>
          </div>
        </header>

        <main className="admin-content">
          <Outlet />
        </main>
        <footer className="admin-footer">
          Demo interface only. No live business data or backend is connected.
        </footer>
      </div>
    </div>
  );
}

export default AdminLayout;
