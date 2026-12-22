import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, Mail } from 'lucide-react';
import './ForgotPassword.css';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [submitted, setSubmitted] = useState(false);

  const handleSubmit = (event) => {
    event.preventDefault();
    const normalizedEmail = email.trim();
    if (!normalizedEmail) {
      setError('Enter your account email address.');
      setSubmitted(false);
      return;
    }
    if (!EMAIL_REGEX.test(normalizedEmail)) {
      setError('Enter a valid email address.');
      setSubmitted(false);
      return;
    }
    setError('');
    setSubmitted(true);
  };

  return (
    <main className="forgot-page">
      <section className="forgot-card" aria-labelledby="forgot-title">
        <Link to="/login" className="forgot-back-link">
          <ArrowLeft size={16} aria-hidden="true" />
          Back to sign in
        </Link>
        <span className="forgot-brand">LEASYT</span>
        <h1 id="forgot-title">Password help</h1>
        <p>
          Enter your email to check the password-help form. LEASYT demo accounts
          do not have a password reset service.
        </p>

        {submitted && (
          <div className="forgot-message" role="status">
            <CheckCircle2 size={18} aria-hidden="true" />
            <span>
              No email was sent and no password was changed. This prototype
              cannot reset demo passwords; you can sign in with any valid email
              and a password of at least six characters.
            </span>
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate>
          <label htmlFor="forgot-email">Account email</label>
          <div className="forgot-input-wrap">
            <Mail size={18} aria-hidden="true" />
            <input
              id="forgot-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => {
                setEmail(event.target.value);
                setError('');
                setSubmitted(false);
              }}
              aria-invalid={Boolean(error)}
              aria-describedby={error ? 'forgot-email-error' : undefined}
            />
          </div>
          {error && (
            <small id="forgot-email-error" role="alert">{error}</small>
          )}
          <button type="submit">Continue</button>
        </form>

        <p className="forgot-signup">
          New to the demo? <Link to="/signup">Create a demo account</Link>
        </p>
      </section>
    </main>
  );
}

export default ForgotPassword;
