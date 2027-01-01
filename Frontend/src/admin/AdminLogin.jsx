import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ArrowLeft, ShieldCheck } from 'lucide-react';
import { useAdminSession } from './AdminSessionContext';

function getAdminDestination(from) {
  if (from?.pathname?.startsWith('/admin') && from.pathname !== '/admin/login') {
    return `${from.pathname}${from.search || ''}${from.hash || ''}`;
  }
  return '/admin';
}

function AdminLogin() {
  const { admin, loading, login } = useAdminSession();
  const location = useLocation();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const isMountedRef = useRef(true);
  const submitAbortRef = useRef(null);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      submitAbortRef.current?.abort();
      submitAbortRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!loading && admin) {
      navigate(getAdminDestination(location.state?.from), { replace: true });
    }
  }, [loading, admin, location.state?.from, navigate]);

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isSubmitting || loading) {
      return;
    }

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !password) {
      setError('Enter both your administrator email and password.');
      return;
    }

    submitAbortRef.current?.abort();
    const controller = new AbortController();
    submitAbortRef.current = controller;

    setError('');
    setIsSubmitting(true);

    try {
      await login(trimmedEmail, password, { signal: controller.signal });

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      navigate(getAdminDestination(location.state?.from), { replace: true });
    } catch (submitError) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        submitError?.name === 'AbortError'
      ) {
        return;
      }

      setError(
        submitError instanceof Error && submitError.message
          ? submitError.message
          : 'Unable to sign in to the admin portal right now.'
      );
    } finally {
      if (submitAbortRef.current === controller) {
        submitAbortRef.current = null;
      }
      if (isMountedRef.current && !controller.signal.aborted) {
        setIsSubmitting(false);
      }
    }
  };

  return (
    <main className="admin-login-page">
      <section className="admin-login-card" aria-labelledby="admin-login-title">
        <Link className="admin-login-back" to="/">
          <ArrowLeft size={17} aria-hidden="true" />
          Back to LEASYT
        </Link>
        <div className="admin-login-brand" aria-hidden="true">
          <ShieldCheck size={26} />
        </div>
        <p className="admin-eyebrow">LEASYT ADMIN</p>
        <h1 id="admin-login-title">Admin sign in</h1>
        <p className="admin-login-intro">
          Sign in with your administrator email and password to access the
          LEASYT admin portal.
        </p>

        {location.state?.sessionExpired && !error && (
          <p className="admin-form-error" role="status">
            Your administrator session has expired. Please sign in again.
          </p>
        )}

        <form className="admin-login-form" onSubmit={handleSubmit}>
          <div className="admin-field">
            <label htmlFor="admin-email">Email</label>
            <input
              id="admin-email"
              name="email"
              type="email"
              autoComplete="username"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              disabled={isSubmitting}
              required
            />
          </div>
          <div className="admin-field">
            <label htmlFor="admin-password">Password</label>
            <input
              id="admin-password"
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              disabled={isSubmitting}
              required
            />
          </div>
          {error && (
            <p className="admin-form-error" role="alert">
              {error}
            </p>
          )}
          <button
            className="admin-button admin-button--primary"
            type="submit"
            disabled={isSubmitting || loading}
          >
            {isSubmitting ? 'Signing in...' : 'Sign in'}
          </button>
        </form>
        <p className="admin-login-footnote">
          Your admin session is stored in this browser tab and ends when you
          sign out or close the tab.
        </p>
      </section>
    </main>
  );
}

export default AdminLogin;