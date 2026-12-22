import { useState } from 'react';
import { RotateCcw, Save, Settings2 } from 'lucide-react';
import { CATEGORY_LIST } from '../data/categoryData';
import { MAX_RENTAL_DAYS } from '../utils/cart';
import { useAdminSession } from './AdminSessionContext';
import {
  getDefaultAdminSettings,
  loadAdminSettings,
  resetAdminSettings,
  saveAdminSettings,
} from './adminSettingsData';

function getInitialSettings(email) {
  try {
    return loadAdminSettings(email);
  } catch (error) {
    return {
      settings: getDefaultAdminSettings(email),
      error: error.message || 'Admin settings could not be loaded.',
    };
  }
}

function AdminSettings() {
  const { session } = useAdminSession();
  const [loadedSettings, setLoadedSettings] = useState(() =>
    getInitialSettings(session.email)
  );
  const [settings, setSettings] = useState(loadedSettings.settings);
  const [feedback, setFeedback] = useState(null);

  const updateSection = (section, field, value) => {
    setSettings((current) => ({
      ...current,
      [section]: {
        ...current[section],
        [field]: value,
      },
    }));
    setFeedback(null);
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    setFeedback(null);
    try {
      const savedSettings = saveAdminSettings(settings);
      setSettings(savedSettings);
      setLoadedSettings({ settings: savedSettings, error: '' });
      setFeedback({
        type: 'success',
        message: 'Settings saved in this browser’s admin demo only.',
      });
    } catch (error) {
      setFeedback({
        type: 'error',
        message: error.message || 'Settings could not be saved.',
      });
    }
  };

  const handleReset = () => {
    setFeedback(null);
    try {
      resetAdminSettings();
      const defaults = getDefaultAdminSettings(session.email);
      setSettings(defaults);
      setLoadedSettings({ settings: defaults, error: '' });
      setFeedback({
        type: 'success',
        message: 'Local demo settings were reset to the prototype defaults.',
      });
    } catch (error) {
      setFeedback({
        type: 'error',
        message: error.message || 'Local demo settings could not be reset.',
      });
    }
  };

  return (
    <section className="admin-page">
      <header className="admin-page-heading admin-settings-heading">
        <div>
          <p className="admin-eyebrow">CONFIGURATION · BROWSER-LOCAL DEMO</p>
          <h1>Settings</h1>
          <p>
            Edit prototype values and preferences for this browser. Saving
            settings does not change customer-facing policies or operations.
          </p>
        </div>
        <span className="admin-settings-badge">
          <Settings2 size={15} aria-hidden="true" />
          Local settings
        </span>
      </header>

      {loadedSettings.error && (
        <p className="admin-feedback admin-feedback--error" role="alert">
          {loadedSettings.error}
        </p>
      )}
      {feedback && (
        <p
          className={`admin-feedback admin-feedback--${feedback.type}`}
          role={feedback.type === 'error' ? 'alert' : 'status'}
        >
          {feedback.message}
        </p>
      )}

      <form className="admin-settings-form" onSubmit={handleSubmit}>
        <section className="admin-section admin-settings-section" aria-labelledby="admin-store-settings-title">
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-store-settings-title">Store information</h2>
              <p>These contact details are editable demo values, not a backend record.</p>
            </div>
          </div>
          <div className="admin-settings-fields">
            <label className="admin-field">
              <span>Store name</span>
              <input
                type="text"
                value={settings.store.name}
                onChange={(event) =>
                  updateSection('store', 'name', event.target.value)
                }
                maxLength={80}
                required
              />
            </label>
            <label className="admin-field">
              <span>Support email</span>
              <input
                type="email"
                value={settings.store.contactEmail}
                onChange={(event) =>
                  updateSection('store', 'contactEmail', event.target.value)
                }
                maxLength={160}
                required
              />
            </label>
            <label className="admin-field">
              <span>Contact phone</span>
              <input
                type="tel"
                value={settings.store.contactPhone}
                onChange={(event) =>
                  updateSection('store', 'contactPhone', event.target.value)
                }
                pattern="[0-9+\(\).\s\-]{7,24}"
                maxLength={24}
              />
            </label>
            <label className="admin-field">
              <span>Store location</span>
              <input
                type="text"
                value={settings.store.location}
                onChange={(event) =>
                  updateSection('store', 'location', event.target.value)
                }
                maxLength={160}
                required
              />
            </label>
          </div>
        </section>

        <section className="admin-section admin-settings-section" aria-labelledby="admin-delivery-settings-title">
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-delivery-settings-title">Delivery configuration</h2>
              <p>
                Bengaluru is the prototype service-area context. The timing
                and charges below are sample settings only.
              </p>
            </div>
          </div>
          <div className="admin-settings-fields">
            <label className="admin-field">
              <span>Demo service area</span>
              <input
                type="text"
                value={settings.delivery.serviceArea}
                onChange={(event) =>
                  updateSection('delivery', 'serviceArea', event.target.value)
                }
                maxLength={100}
                required
              />
            </label>
            <label className="admin-field">
              <span>Estimated delivery days (demo)</span>
              <input
                type="number"
                value={settings.delivery.estimatedDays}
                onChange={(event) =>
                  updateSection('delivery', 'estimatedDays', event.target.value)
                }
                min="1"
                max={MAX_RENTAL_DAYS}
                step="1"
                required
              />
            </label>
            <label className="admin-field">
              <span>Sample delivery fee (₹)</span>
              <input
                type="number"
                value={settings.delivery.deliveryFee}
                onChange={(event) =>
                  updateSection('delivery', 'deliveryFee', event.target.value)
                }
                min="0"
                max="100000"
                step="1"
                required
              />
            </label>
            <label className="admin-field">
              <span>Sample free-delivery threshold (₹)</span>
              <input
                type="number"
                value={settings.delivery.freeDeliveryThreshold}
                onChange={(event) =>
                  updateSection(
                    'delivery',
                    'freeDeliveryThreshold',
                    event.target.value
                  )
                }
                min="0"
                max="1000000"
                step="1"
                required
              />
            </label>
          </div>
          <p className="admin-settings-note">
            Editing this section does not schedule deliveries, confirm
            serviceability, or update customer checkout.
          </p>
        </section>

        <section className="admin-section admin-settings-section" aria-labelledby="admin-rental-settings-title">
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-rental-settings-title">Rental policies & deposits</h2>
              <p>
                Defaults reflect the current customer demo limits and sample
                category deposits; saved edits are not applied to checkout.
              </p>
            </div>
          </div>
          <div className="admin-settings-fields admin-settings-fields--compact">
            <label className="admin-field">
              <span>Minimum rental days (demo)</span>
              <input
                type="number"
                value={settings.rental.minimumDays}
                onChange={(event) =>
                  updateSection('rental', 'minimumDays', event.target.value)
                }
                min="1"
                max={MAX_RENTAL_DAYS}
                step="1"
                required
              />
            </label>
            <label className="admin-field">
              <span>Maximum rental days (demo)</span>
              <input
                type="number"
                value={settings.rental.maximumDays}
                onChange={(event) =>
                  updateSection('rental', 'maximumDays', event.target.value)
                }
                min="1"
                max={MAX_RENTAL_DAYS}
                step="1"
                required
              />
            </label>
          </div>
          <div className="admin-deposit-settings">
            {CATEGORY_LIST.map((category) => (
              <label className="admin-field" key={category.slug}>
                <span>{category.name} sample deposit (₹)</span>
                <input
                  type="number"
                  value={settings.rental.sampleDeposits[category.slug]}
                  onChange={(event) =>
                    setSettings((current) => ({
                      ...current,
                      rental: {
                        ...current.rental,
                        sampleDeposits: {
                          ...current.rental.sampleDeposits,
                          [category.slug]: event.target.value,
                        },
                      },
                    }))
                  }
                  min="0"
                  max="100000"
                  step="1"
                  required
                />
              </label>
            ))}
          </div>
          <p className="admin-settings-note">
            No deposit is collected, held, released, or refunded. These local
            estimates do not change product or checkout calculations.
          </p>
        </section>

        <section className="admin-section admin-settings-section" aria-labelledby="admin-notification-settings-title">
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-notification-settings-title">Notification preferences</h2>
              <p>Stored preferences only; no email, push, or in-app alerts are sent.</p>
            </div>
          </div>
          <div className="admin-settings-toggles">
            <label className="admin-toggle-option">
              <input
                type="checkbox"
                checked={settings.notifications.newOrders}
                onChange={(event) =>
                  updateSection('notifications', 'newOrders', event.target.checked)
                }
              />
              <span>New demo orders</span>
            </label>
            <label className="admin-toggle-option">
              <input
                type="checkbox"
                checked={settings.notifications.customerRequests}
                onChange={(event) =>
                  updateSection(
                    'notifications',
                    'customerRequests',
                    event.target.checked
                  )
                }
              />
              <span>Customer demo requests</span>
            </label>
          </div>
        </section>

        <section className="admin-section admin-settings-section" aria-labelledby="admin-profile-settings-title">
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-profile-settings-title">Admin profile</h2>
              <p>This editable profile is separate from the demo sign-in session.</p>
            </div>
          </div>
          <div className="admin-settings-fields">
            <label className="admin-field">
              <span>Display name</span>
              <input
                type="text"
                value={settings.profile.displayName}
                onChange={(event) =>
                  updateSection('profile', 'displayName', event.target.value)
                }
                maxLength={80}
                required
              />
            </label>
            <label className="admin-field">
              <span>Profile email</span>
              <input
                type="email"
                value={settings.profile.email}
                onChange={(event) =>
                  updateSection('profile', 'email', event.target.value)
                }
                maxLength={160}
                required
              />
            </label>
          </div>
        </section>

        <div className="admin-settings-actions">
          <button
            type="button"
            className="admin-button admin-button--secondary"
            onClick={handleReset}
          >
            <RotateCcw size={16} aria-hidden="true" />
            Reset to defaults
          </button>
          <button type="submit" className="admin-button admin-button--primary">
            <Save size={16} aria-hidden="true" />
            Save settings
          </button>
        </div>
      </form>

      <p className="admin-data-disclosure" role="note">
        Settings are saved in this browser only. They do not update the public
        store, rental rules, delivery partners, notifications, payments, or
        sign-in credentials.
      </p>
    </section>
  );
}

export default AdminSettings;
