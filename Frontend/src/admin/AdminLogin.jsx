import { useEffect, useState } from 'react';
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
  const { session, startDemoSession } = useAdminSession();
  const location = useLocation();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (session && !location.state?.from) {
      navigate('/admin', { replace: true });
    }
  }, [location.state?.from, navigate, session]);

  const handleSubmit = (event) => {
    event.preventDefault();
    setError('');

    try {
      startDemoSession(email);
      navigate(getAdminDestination(location.state?.from), { replace: true });
    } catch (submitError) {
      setError(
        submitError instanceof Error
          ? submitError.message
          : 'Unable to start the admin demo session.'
      );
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
        <h1 id="admin-login-title">Admin demo sign in</h1>
        <p className="admin-login-intro">
          Enter an email and password to open the local admin preview. No
          credentials are verified, and the password is not saved.
        </p>
        <p className="admin-demo-notice" role="note">
          Demo only — this sign-in does not provide production security or
          connect to a backend.
        </p>

        <form className="admin-login-form" onSubmit={handleSubmit}>
          <div className="admin-field">
            <label htmlFor="admin-email">Demo email</label>
            <input
              id="admin-email"
              name="email"
              type="email"
              autoComplete="username"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
            />
          </div>
          <div className="admin-field">
            <label htmlFor="admin-password">Demo password</label>
            <input
              id="admin-password"
              name="password"
              type="password"
              autoComplete="off"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
          </div>
          {error && (
            <p className="admin-form-error" role="alert">
              {error}
            </p>
          )}
          <button className="admin-button admin-button--primary" type="submit">
            Open demo portal
          </button>
        </form>
        <p className="admin-login-footnote">
          The demo session is stored in this browser tab and ends when you sign
          out or close the tab.
        </p>
      </section>
    </main>
  );
}

export default AdminLogin;
