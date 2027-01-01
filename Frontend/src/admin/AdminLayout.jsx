import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  Bell,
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
import { apiRequest } from '../services/api';

const ADMIN_NAV_ITEMS = [
  { label: 'Dashboard', to: '/admin', icon: LayoutDashboard, end: true },
  { label: 'Orders', to: '/admin/orders', icon: ClipboardList },
  { label: 'Products', to: '/admin/products', icon: Package },
  { label: 'Customers', to: '/admin/customers', icon: Users },
  { label: 'Analytics', to: '/admin/analytics', icon: BarChart3 },
  { label: 'Settings', to: '/admin/settings', icon: Settings },
];

function AdminLayout() {
  const { admin, token, logout } = useAdminSession();
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notificationOpen, setNotificationOpen] = useState(false);
  const [notificationError, setNotificationError] = useState('');
  const [toastNotification, setToastNotification] = useState(null);
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const menuButtonRef = useRef(null);
  const sidebarRef = useRef(null);
  const notificationIdsRef = useRef(new Set());
  const hasLoadedNotificationsRef = useRef(false);

  useEffect(() => {
    if (!token) {
      return undefined;
    }

    let active = true;

    const loadNotifications = async () => {
      try {
        const response = await apiRequest('/admin/notifications?limit=30', {
          token,
        });

        if (!active) return;

        const receivedNotifications = Array.isArray(response.items)
          ? response.items
          : [];

        if (!hasLoadedNotificationsRef.current) {
          receivedNotifications.forEach((item) => {
            notificationIdsRef.current.add(item.id);
          });
          hasLoadedNotificationsRef.current = true;
        } else {
          const newNotification = receivedNotifications.find(
            (item) => !notificationIdsRef.current.has(item.id)
          );

          if (newNotification) {
            setToastNotification(newNotification);
          }

          receivedNotifications.forEach((item) => {
            notificationIdsRef.current.add(item.id);
          });
        }

        setNotifications(receivedNotifications);
        setUnreadCount(Number(response.unread_count) || 0);
        setNotificationError('');
      } catch {
        if (active) {
          setNotificationError('Unable to load notifications. Retrying automatically.');
        }
      }
    };

    loadNotifications();
    const intervalId = window.setInterval(loadNotifications, 10000);

    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [token]);

  useEffect(() => {
    if (!toastNotification) {
      return undefined;
    }

    const timeoutId = window.setTimeout(() => {
      setToastNotification(null);
    }, 6000);

    return () => window.clearTimeout(timeoutId);
  }, [toastNotification]);

  const handleNotificationClick = async (notification) => {
    try {
      if (!notification.is_read) {
        await apiRequest(
          `/admin/notifications/${encodeURIComponent(notification.id)}/read`,
          { method: 'PATCH', token }
        );

        setNotifications((current) =>
          current.map((item) =>
            item.id === notification.id ? { ...item, is_read: true } : item
          )
        );
        setUnreadCount((count) => Math.max(0, count - 1));
      }

      setToastNotification(null);
      setNotificationOpen(false);
      navigate(`/admin/orders/${encodeURIComponent(notification.order_id)}`);
    } catch {
      setNotificationError('Could not update this notification. Please try again.');
    }
  };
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
    logout();
    navigate('/admin/login', { replace: true });
  };

  const adminLabel = admin?.full_name
    ? admin.email && admin.full_name !== admin.email
      ? `${admin.full_name} (${admin.email})`
      : admin.full_name
    : admin?.email || '';

  const adminTitle = admin?.roles?.length
    ? `${admin?.email || ''} · Roles: ${admin.roles.join(', ')}`
    : admin?.email || '';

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
              <small>Admin portal</small>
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
          <p>Admin portal</p>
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
          </div>
          <div className="admin-notification-bell">
            <button
              type="button"
              className="admin-notification-bell__trigger"
              aria-label={`Notifications${unreadCount > 0 ? `, ${unreadCount} unread` : ''}`}
              aria-expanded={notificationOpen}
              aria-haspopup="true"
              onClick={() => setNotificationOpen((open) => !open)}
            >
              <Bell size={20} aria-hidden="true" />
              {unreadCount > 0 && (
                <span className="admin-notification-bell__badge">
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </button>

            {notificationOpen && (
              <section
                className="admin-notification-panel"
                aria-label="Notifications"
              >
                <div className="admin-notification-panel__header">
                  <div>
                    <h2>Notifications</h2>
                    <p>
                      {unreadCount === 0
                        ? 'You are all caught up'
                        : `${unreadCount} unread notification${unreadCount === 1 ? '' : 's'}`}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="admin-notification-panel__close"
                    onClick={() => setNotificationOpen(false)}
                    aria-label="Close notifications"
                  >
                    <X size={18} aria-hidden="true" />
                  </button>
                </div>

                {notificationError && (
                  <p className="admin-notification-panel__error" role="status">
                    {notificationError}
                  </p>
                )}

                <div className="admin-notification-panel__list">
                  {notifications.length === 0 ? (
                    <div className="admin-notification-panel__empty">
                      <Bell size={24} aria-hidden="true" />
                      <p>No notifications yet.</p>
                      <span>New order alerts will appear here.</span>
                    </div>
                  ) : (
                    notifications.map((notification) => (
                      <button
                        type="button"
                        key={notification.id}
                        className={`admin-notification-item${notification.is_read ? '' : ' is-unread'}`}
                        onClick={() => handleNotificationClick(notification)}
                      >
                        <span className="admin-notification-item__indicator" />
                        <span className="admin-notification-item__content">
                          <strong>{notification.title}</strong>
                          <span>{notification.message}</span>
                          <time dateTime={notification.created_at}>
                            {new Date(notification.created_at).toLocaleString()}
                          </time>
                        </span>
                      </button>
                    ))
                  )}
                </div>
                <div className="admin-notification-panel__footer">
                  Updates automatically every 10 seconds
                </div>
              </section>
            )}
          </div>
          <div className="admin-topbar__account">
            <span className="admin-topbar__email" title={adminTitle}>
              {adminLabel}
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

        {toastNotification && (
          <div className="admin-order-toast" role="status" aria-live="polite">
            <div className="admin-order-toast__icon" aria-hidden="true">
              <Bell size={21} />
            </div>
            <button
              type="button"
              className="admin-order-toast__content"
              onClick={() => handleNotificationClick(toastNotification)}
            >
              <span className="admin-order-toast__eyebrow">
                New order received
              </span>
              <strong>{toastNotification.title}</strong>
              <span>{toastNotification.message}</span>
              <span className="admin-order-toast__action">View order</span>
            </button>
            <button
              type="button"
              className="admin-order-toast__dismiss"
              onClick={() => setToastNotification(null)}
              aria-label="Dismiss new order notification"
            >
              <X size={18} aria-hidden="true" />
            </button>
          </div>
        )}

        <main className="admin-content">
          <Outlet />
        </main>
        <footer className="admin-footer">
          LEASYT Admin Portal — authenticated administrator session.
        </footer>
      </div>
    </div>
  );
}

export default AdminLayout;