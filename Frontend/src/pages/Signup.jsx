import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  User,
  Mail,
  Phone,
  Lock,
  Eye,
  EyeOff,
  AlertCircle,
  ArrowRight,
  MapPin,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import './Signup.css';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_REGEX = /^(?:\+91[\s-]?)?[6-9]\d{9}$/;

function Signup() {
  const location = useLocation();
  const navigate = useNavigate();
  const { login } = useAuth();
  const [formData, setFormData] = useState({
    fullName: '',
    email: '',
    phone: '',
    password: '',
    confirmPassword: '',
    acceptTerms: false,
  });

  const [errors, setErrors] = useState({});
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [authError, setAuthError] = useState('');

  const validateField = (name, value, currentData = formData) => {
    if (name === 'fullName') {
      const trimmed = value.trim();
      if (!trimmed) {
        return 'Full name is required.';
      }
      if (trimmed.length < 2) {
        return 'Full name must be at least 2 characters.';
      }
    }

    if (name === 'email') {
      const trimmed = value.trim();
      if (!trimmed) {
        return 'Email address is required.';
      }
      if (!EMAIL_REGEX.test(trimmed)) {
        return 'Please enter a valid email address.';
      }
    }

    if (name === 'phone') {
      const normalized = value.trim().replace(/\s+/g, '');
      if (!normalized) {
        return 'Phone number is required.';
      }
      if (!PHONE_REGEX.test(normalized)) {
        return 'Enter a valid 10-digit Indian mobile number.';
      }
    }

    if (name === 'password') {
      if (!value) {
        return 'Password is required.';
      }
      if (value.length < 8) {
        return 'Password must be at least 8 characters.';
      }
    }

    if (name === 'confirmPassword') {
      if (!value) {
        return 'Please confirm your password.';
      }
      if (value !== currentData.password) {
        return 'Passwords do not match.';
      }
    }

    if (name === 'acceptTerms') {
      if (!value) {
        return 'You must accept the terms and conditions to continue.';
      }
    }

    return '';
  };

  const validateForm = () => {
    const newErrors = {};
    const fields = [
      'fullName',
      'email',
      'phone',
      'password',
      'confirmPassword',
      'acceptTerms',
    ];

    fields.forEach((field) => {
      const error = validateField(field, formData[field], formData);
      if (error) {
        newErrors[field] = error;
      }
    });

    return newErrors;
  };

  const handleChange = (e) => {
    const { name, value, type, checked } = e.target;
    const fieldValue = type === 'checkbox' ? checked : value;

    const updatedData = {
      ...formData,
      [name]: fieldValue,
    };

    setFormData(updatedData);

    if (authError) {
      setAuthError('');
    }

    setErrors((prev) => {
      const nextErrors = { ...prev };

      if (nextErrors[name]) {
        const fieldError = validateField(name, fieldValue, updatedData);
        if (fieldError) {
          nextErrors[name] = fieldError;
        } else {
          delete nextErrors[name];
        }
      }

      if (name === 'password' && nextErrors.confirmPassword) {
        const confirmError = validateField(
          'confirmPassword',
          updatedData.confirmPassword,
          updatedData
        );
        if (confirmError) {
          nextErrors.confirmPassword = confirmError;
        } else {
          delete nextErrors.confirmPassword;
        }
      }

      return nextErrors;
    });
  };

  const handleBlur = (e) => {
    const { name, value } = e.target;
    if (name !== 'acceptTerms') {
      const fieldError = validateField(name, value, formData);
      setErrors((prev) => ({
        ...prev,
        [name]: fieldError,
      }));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isSubmitting) {
      return;
    }

    const validationErrors = validateForm();
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      return;
    }

    setErrors({});
    setAuthError('');
    setIsSubmitting(true);

    const fullName = formData.fullName.trim();
    const email = formData.email.trim();
    const phone = formData.phone.trim();
    let accountCreated = false;

    try {
      await apiRequest('/auth/register', {
        method: 'POST',
        body: {
          full_name: fullName,
          email,
          password: formData.password,
          phone,
        },
      });
      accountCreated = true;

      await login(email, formData.password, false);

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
    } catch (error) {
      if (accountCreated) {
        const detail =
          error instanceof Error && error.message ? ` (${error.message})` : '';
        setAuthError(
          `Your account was created, but automatic sign-in failed${detail}. Please log in with your email and password.`
        );
      } else if (error?.status === 409) {
        setAuthError(
          error.message || 'An account with this email address already exists.'
        );
      } else {
        setAuthError(
          error instanceof Error && error.message
            ? error.message
            : 'Unable to create your account right now. Please try again.'
        );
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="signup-page">
      <div className="signup-container">
        <div className="signup-card">
          <div className="signup-brand-header">
            <Link to="/" className="signup-brand-link" aria-label="LEASYT Home">
              <span className="signup-brand-mark">L</span>
              <span className="signup-brand-text">LEASYT</span>
            </Link>
            <span className="signup-city-badge">
              <MapPin size={14} aria-hidden="true" />
              <span>Bengaluru</span>
            </span>
          </div>

          <div className="signup-heading-group">
            <h1 className="signup-title">Create your account</h1>
            <p className="signup-subtitle">
              Create your account to browse and rent books, costumes,
              jewellery, gadgets, and accessories in Bengaluru.
            </p>
          </div>

          {authError && (
            <p className="signup-error-text" role="alert">
              <AlertCircle size={14} aria-hidden="true" />
              <span>{authError}</span>
            </p>
          )}

          <form className="signup-form" onSubmit={handleSubmit} noValidate>
            <div className="signup-field">
              <label htmlFor="signup-fullname" className="signup-label">
                Full name
              </label>
              <div
                className={`signup-input-wrapper ${
                  errors.fullName ? 'signup-input-wrapper--error' : ''
                }`}
              >
                <User size={18} className="signup-input-icon" aria-hidden="true" />
                <input
                  id="signup-fullname"
                  name="fullName"
                  type="text"
                  autoComplete="name"
                  placeholder="Aarav Sharma"
                  className="signup-input"
                  value={formData.fullName}
                  onChange={handleChange}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(errors.fullName)}
                  aria-describedby={errors.fullName ? 'signup-fullname-error' : undefined}
                />
              </div>
              {errors.fullName && (
                <p id="signup-fullname-error" className="signup-error-text" role="alert">
                  <AlertCircle size={14} aria-hidden="true" />
                  <span>{errors.fullName}</span>
                </p>
              )}
            </div>

            <div className="signup-field">
              <label htmlFor="signup-email" className="signup-label">
                Email address
              </label>
              <div
                className={`signup-input-wrapper ${
                  errors.email ? 'signup-input-wrapper--error' : ''
                }`}
              >
                <Mail size={18} className="signup-input-icon" aria-hidden="true" />
                <input
                  id="signup-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@example.com"
                  className="signup-input"
                  value={formData.email}
                  onChange={handleChange}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(errors.email)}
                  aria-describedby={errors.email ? 'signup-email-error' : undefined}
                />
              </div>
              {errors.email && (
                <p id="signup-email-error" className="signup-error-text" role="alert">
                  <AlertCircle size={14} aria-hidden="true" />
                  <span>{errors.email}</span>
                </p>
              )}
            </div>

            <div className="signup-field">
              <label htmlFor="signup-phone" className="signup-label">
                Phone number
              </label>
              <div
                className={`signup-input-wrapper ${
                  errors.phone ? 'signup-input-wrapper--error' : ''
                }`}
              >
                <Phone size={18} className="signup-input-icon" aria-hidden="true" />
                <input
                  id="signup-phone"
                  name="phone"
                  type="tel"
                  autoComplete="tel"
                  placeholder="+91 98765 43210"
                  className="signup-input"
                  value={formData.phone}
                  onChange={handleChange}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(errors.phone)}
                  aria-describedby={errors.phone ? 'signup-phone-error' : undefined}
                />
              </div>
              {errors.phone && (
                <p id="signup-phone-error" className="signup-error-text" role="alert">
                  <AlertCircle size={14} aria-hidden="true" />
                  <span>{errors.phone}</span>
                </p>
              )}
            </div>

            <div className="signup-field">
              <label htmlFor="signup-password" className="signup-label">
                Password
              </label>
              <div
                className={`signup-input-wrapper ${
                  errors.password ? 'signup-input-wrapper--error' : ''
                }`}
              >
                <Lock size={18} className="signup-input-icon" aria-hidden="true" />
                <input
                  id="signup-password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  placeholder="At least 8 characters"
                  className="signup-input signup-input--with-toggle"
                  value={formData.password}
                  onChange={handleChange}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(errors.password)}
                  aria-describedby={errors.password ? 'signup-password-error' : undefined}
                />
                <button
                  type="button"
                  className="signup-password-toggle"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  aria-pressed={showPassword}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              {errors.password && (
                <p id="signup-password-error" className="signup-error-text" role="alert">
                  <AlertCircle size={14} aria-hidden="true" />
                  <span>{errors.password}</span>
                </p>
              )}
            </div>

            <div className="signup-field">
              <label htmlFor="signup-confirm-password" className="signup-label">
                Confirm password
              </label>
              <div
                className={`signup-input-wrapper ${
                  errors.confirmPassword ? 'signup-input-wrapper--error' : ''
                }`}
              >
                <Lock size={18} className="signup-input-icon" aria-hidden="true" />
                <input
                  id="signup-confirm-password"
                  name="confirmPassword"
                  type={showConfirmPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  placeholder="Re-enter your password"
                  className="signup-input signup-input--with-toggle"
                  value={formData.confirmPassword}
                  onChange={handleChange}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(errors.confirmPassword)}
                  aria-describedby={
                    errors.confirmPassword ? 'signup-confirm-password-error' : undefined
                  }
                />
                <button
                  type="button"
                  className="signup-password-toggle"
                  onClick={() => setShowConfirmPassword((prev) => !prev)}
                  aria-label={
                    showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'
                  }
                  aria-pressed={showConfirmPassword}
                >
                  {showConfirmPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              {errors.confirmPassword && (
                <p
                  id="signup-confirm-password-error"
                  className="signup-error-text"
                  role="alert"
                >
                  <AlertCircle size={14} aria-hidden="true" />
                  <span>{errors.confirmPassword}</span>
                </p>
              )}
            </div>

            <div className="signup-field">
              <label className="signup-checkbox-label" htmlFor="signup-terms">
                <input
                  id="signup-terms"
                  name="acceptTerms"
                  type="checkbox"
                  className="signup-checkbox"
                  checked={formData.acceptTerms}
                  onChange={handleChange}
                  aria-invalid={Boolean(errors.acceptTerms)}
                  aria-describedby={errors.acceptTerms ? 'signup-terms-error' : undefined}
                />
                <span>
                  I agree to the{' '}
                  <Link to="/terms" className="signup-inline-link">
                    Terms &amp; Conditions
                  </Link>{' '}
                  and{' '}
                  <Link to="/privacy" className="signup-inline-link">
                    Privacy Policy
                  </Link>
                  .
                </span>
              </label>
              {errors.acceptTerms && (
                <p id="signup-terms-error" className="signup-error-text" role="alert">
                  <AlertCircle size={14} aria-hidden="true" />
                  <span>{errors.acceptTerms}</span>
                </p>
              )}
            </div>

            <button
              type="submit"
              className="signup-submit-btn"
              disabled={isSubmitting}
              aria-busy={isSubmitting}
            >
              <span>{isSubmitting ? 'Creating account...' : 'Create Account'}</span>
              <ArrowRight size={18} aria-hidden="true" />
            </button>
          </form>

          <div className="signup-footer">
            <p className="signup-footer-text">
              Already have an account?{' '}
              <Link to="/login" state={location.state} className="signup-footer-link">
                Log in
              </Link>
            </p>
          </div>
        </div>
      </div>
    </main>
  );
}

export default Signup;