import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  ClipboardList,
  Mail,
  Phone,
  Save,
  UserRound,
} from 'lucide-react';
import Header from '../components/Header';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { useAuth } from '../context/AuthContext';
import './Profile.css';

const PHONE_REGEX = /^(?:\+91[\s-]?)?[6-9]\d{9}$/;

function Profile() {
  const { user, updateProfile } = useAuth();
  const [formData, setFormData] = useState(() => ({
    name: user.name || '',
    phone: user.phone || '',
  }));
  const [errors, setErrors] = useState({});
  const [saveError, setSaveError] = useState('');
  const [saved, setSaved] = useState(false);

  const handleChange = (event) => {
    const { name, value } = event.target;
    setFormData((current) => ({ ...current, [name]: value }));
    setErrors((current) => ({ ...current, [name]: '' }));
    setSaveError('');
    setSaved(false);
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    const nextErrors = {};
    const name = formData.name.trim();
    const phone = formData.phone.trim();

    if (!name) {
      nextErrors.name = 'Enter your name.';
    } else if (name.length < 2) {
      nextErrors.name = 'Name must be at least 2 characters.';
    }

    if (phone && !PHONE_REGEX.test(phone.replace(/\s+/g, ''))) {
      nextErrors.phone = 'Enter a valid 10-digit Indian mobile number.';
    }

    setErrors(nextErrors);
    setSaved(false);
    setSaveError('');
    if (Object.keys(nextErrors).length > 0) return;

    try {
      const updatedUser = updateProfile({ name, phone });
      setFormData({ name: updatedUser.name, phone: updatedUser.phone });
      setSaved(true);
    } catch {
      setSaveError('Unable to save your profile on this device. Please try again.');
    }
  };

  return (
    <div className="profile-page">
      <Header />
      <main className="profile-main">
        <div className="profile-container">
          <header className="profile-page-heading">
            <div>
              <span className="profile-eyebrow">
                <UserRound size={15} />
                Your LEASYT account
              </span>
              <h1>My Profile</h1>
              <p>Keep your contact details up to date for your rentals.</p>
            </div>
            <Link to="/my-orders" className="profile-orders-link">
              <ClipboardList size={17} />
              View My Orders
            </Link>
          </header>

          <div className="profile-layout">
            <section className="profile-card profile-summary-card">
              <div className="profile-avatar" aria-hidden="true">
                {(formData.name.trim()[0] || user.email[0] || 'U').toUpperCase()}
              </div>
              <h2>{formData.name.trim() || 'LEASYT member'}</h2>
              <p>{user.email}</p>
              <span className="profile-demo-badge">Demo account</span>
              <div className="profile-summary-note">
                <CheckCircle2 size={17} />
                <span>Your details are saved on this device only.</span>
              </div>
            </section>

            <section className="profile-card profile-edit-card">
              <div className="profile-card-heading">
                <div>
                  <h2>Personal information</h2>
                  <p>Edit your name and contact number below.</p>
                </div>
              </div>

              <form className="profile-form" onSubmit={handleSubmit} noValidate>
                <label className="profile-field" htmlFor="profile-name">
                  <span>Full name</span>
                  <div className={`profile-input-wrap ${errors.name ? 'is-invalid' : ''}`}>
                    <UserRound size={18} aria-hidden="true" />
                    <input
                      id="profile-name"
                      name="name"
                      type="text"
                      autoComplete="name"
                      value={formData.name}
                      onChange={handleChange}
                      aria-invalid={Boolean(errors.name)}
                      aria-describedby={errors.name ? 'profile-name-error' : undefined}
                    />
                  </div>
                  {errors.name && (
                    <small id="profile-name-error" role="alert">
                      <AlertCircle size={13} />
                      {errors.name}
                    </small>
                  )}
                </label>

                <label className="profile-field" htmlFor="profile-email">
                  <span>Email address</span>
                  <div className="profile-input-wrap is-readonly">
                    <Mail size={18} aria-hidden="true" />
                    <input
                      id="profile-email"
                      type="email"
                      value={user.email}
                      readOnly
                      aria-readonly="true"
                    />
                  </div>
                  <small>Email is your demo account identity and cannot be changed here.</small>
                </label>

                <label className="profile-field" htmlFor="profile-phone">
                  <span>Phone number</span>
                  <div className={`profile-input-wrap ${errors.phone ? 'is-invalid' : ''}`}>
                    <Phone size={18} aria-hidden="true" />
                    <input
                      id="profile-phone"
                      name="phone"
                      type="tel"
                      autoComplete="tel"
                      placeholder="+91 98765 43210"
                      value={formData.phone}
                      onChange={handleChange}
                      aria-invalid={Boolean(errors.phone)}
                      aria-describedby={errors.phone ? 'profile-phone-error' : undefined}
                    />
                  </div>
                  {errors.phone ? (
                    <small id="profile-phone-error" role="alert">
                      <AlertCircle size={13} />
                      {errors.phone}
                    </small>
                  ) : (
                    <small>Optional. Used for rental contact details.</small>
                  )}
                </label>

                {saveError && (
                  <p className="profile-form-message is-error" role="alert">
                    <AlertCircle size={16} />
                    {saveError}
                  </p>
                )}
                {saved && (
                  <p className="profile-form-message is-success" role="status">
                    <CheckCircle2 size={16} />
                    Profile saved successfully.
                  </p>
                )}

                <button type="submit" className="profile-save-button">
                  <Save size={17} />
                  Save changes
                </button>
              </form>
            </section>
          </div>
        </div>
      </main>
      <Footer />
      <AIAssistantButton />
    </div>
  );
}

export default Profile;
