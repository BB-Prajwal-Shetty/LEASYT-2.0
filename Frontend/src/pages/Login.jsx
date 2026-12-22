import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Mail,
  Lock,
  Eye,
  EyeOff,
  AlertCircle,
  CheckCircle2,
  ArrowRight,
  MapPin,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import './Login.css';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function Login() {
  const location = useLocation();
  const navigate = useNavigate();
  const { login } = useAuth();
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    rememberMe: false,
  });

  const [errors, setErrors] = useState({});
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitted, setIsSubmitted] = useState(false);
  const [authError, setAuthError] = useState('');

  const validateField = (name, value) => {
    if (name === 'email') {
      const trimmed = value.trim();
      if (!trimmed) {
        return 'Email address is required.';
      }
      if (!EMAIL_REGEX.test(trimmed)) {
        return 'Please enter a valid email address.';
      }
    }

    if (name === 'password') {
      if (!value) {
        return 'Password is required.';
      }
      if (value.length < 6) {
        return 'Password must be at least 6 characters.';
      }
    }

    return '';
  };

  const validateForm = () => {
    const newErrors = {};
    const emailError = validateField('email', formData.email);
    const passwordError = validateField('password', formData.password);

    if (emailError) newErrors.email = emailError;
    if (passwordError) newErrors.password = passwordError;

    return newErrors;
  };

  const handleChange = (e) => {
    const { name, value, type, checked } = e.target;
    const fieldValue = type === 'checkbox' ? checked : value;

    setFormData((prev) => ({
      ...prev,
      [name]: fieldValue,
    }));

    if (isSubmitted) {
      setIsSubmitted(false);
    }

    if (errors[name]) {
      const fieldError = validateField(name, fieldValue);
      setErrors((prev) => ({
        ...prev,
        [name]: fieldError,
      }));
    }
  };

  const handleBlur = (e) => {
    const { name, value } = e.target;
    if (name === 'email' || name === 'password') {
      const fieldError = validateField(name, value);
      setErrors((prev) => ({
        ...prev,
        [name]: fieldError,
      }));
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();

    const validationErrors = validateForm();
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      setIsSubmitted(false);
      return;
    }

    setErrors({});
    setAuthError('');
    try {
      const email = formData.email.trim();
      login({ name: email, email }, formData.rememberMe);
      setIsSubmitted(true);
      const destination = location.state?.from;
      navigate(
        destination
          ? {
              pathname: destination.pathname,
              search: destination.search,
              hash: destination.hash,
            }
          : '/',
        { replace: true, state: destination?.state }
      );
    } catch {
      setIsSubmitted(false);
      setAuthError('Unable to save your demo sign-in on this device. Please try again.');
    }
  };

  return (
    <main className="login-page">
      <div className="login-container">
        <div className="login-card">
          <div className="login-brand-header">
            <Link to="/" className="login-brand-link" aria-label="LEASYT Home">
              <span className="login-brand-mark">L</span>
              <span className="login-brand-text">LEASYT</span>
            </Link>
            <span className="login-city-badge">
              <MapPin size={14} aria-hidden="true" />
              <span>Bengaluru</span>
            </span>
          </div>

          <div className="login-heading-group">
            <h1 className="login-title">Welcome back</h1>
            <p className="login-subtitle">
              Sign in to view your local demo profile, cart, and saved orders.
            </p>
          </div>

          <p className="login-demo-notice">
            Demo sign-in only: credentials are not verified, and your password
            is never saved or sent to a service. Sessions expire after 12 hours,
            or 30 days when “Remember me” is selected.
          </p>
          {location.state?.loggedOut && (
            <div className="login-success-banner" role="status">
              <CheckCircle2 size={18} aria-hidden="true" />
              <span>You have signed out of your demo session.</span>
            </div>
          )}
          {isSubmitted && (
            <div className="login-success-banner" role="status">
              <CheckCircle2 size={18} aria-hidden="true" />
              <span>
                Signed in for this demo as <strong>{formData.email.trim()}</strong>.
              </span>
            </div>
          )}
          {authError && (
            <p className="login-error-text" role="alert">
              <AlertCircle size={14} aria-hidden="true" />
              <span>{authError}</span>
            </p>
          )}

          <form className="login-form" onSubmit={handleSubmit} noValidate>
            <div className="login-field">
              <label htmlFor="login-email" className="login-label">
                Email address
              </label>
              <div
                className={`login-input-wrapper ${
                  errors.email ? 'login-input-wrapper--error' : ''
                }`}
              >
                <Mail size={18} className="login-input-icon" aria-hidden="true" />
                <input
                  id="login-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@example.com"
                  className="login-input"
                  value={formData.email}
                  onChange={handleChange}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(errors.email)}
                  aria-describedby={errors.email ? 'login-email-error' : undefined}
                />
              </div>
              {errors.email && (
                <p id="login-email-error" className="login-error-text" role="alert">
                  <AlertCircle size={14} aria-hidden="true" />
                  <span>{errors.email}</span>
                </p>
              )}
            </div>

            <div className="login-field">
              <label htmlFor="login-password" className="login-label">
                Password
              </label>
              <div
                className={`login-input-wrapper ${
                  errors.password ? 'login-input-wrapper--error' : ''
                }`}
              >
                <Lock size={18} className="login-input-icon" aria-hidden="true" />
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  className="login-input login-input--with-toggle"
                  value={formData.password}
                  onChange={handleChange}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(errors.password)}
                  aria-describedby={errors.password ? 'login-password-error' : undefined}
                />
                <button
                  type="button"
                  className="login-password-toggle"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  aria-pressed={showPassword}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              {errors.password && (
                <p id="login-password-error" className="login-error-text" role="alert">
                  <AlertCircle size={14} aria-hidden="true" />
                  <span>{errors.password}</span>
                </p>
              )}
            </div>

            <div className="login-options-row">
              <label className="login-checkbox-label" htmlFor="login-remember">
                <input
                  id="login-remember"
                  name="rememberMe"
                  type="checkbox"
                  className="login-checkbox"
                  checked={formData.rememberMe}
                  onChange={handleChange}
                />
                <span>Remember me</span>
              </label>

              <Link to="/forgot-password" className="login-forgot-link">
                Forgot password?
              </Link>
            </div>

            <button type="submit" className="login-submit-btn">
              <span>Login</span>
              <ArrowRight size={18} aria-hidden="true" />
            </button>
          </form>

          <div className="login-footer">
            <p className="login-footer-text">
              New to LEASYT?{' '}
              <Link to="/signup" state={location.state} className="login-footer-link">
                Create a new account
              </Link>
            </p>
          </div>
        </div>
      </div>
    </main>
  );
}

export default Login;