import { useEffect, useRef, useState } from 'react';
import { RotateCcw, Save, Settings2 } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { apiRequest } from '../services/api';
import { useAdminSession } from './AdminSessionContext';

function buildSettingsFormState(
  storeData,
  deliveryData,
  rentalData,
  depositsData,
  notificationsData,
  categories
) {
  const depositMap = {};
  const existingDepositCategories = new Set();

  (Array.isArray(depositsData?.items) ? depositsData.items : []).forEach(
    (entry) => {
      if (entry?.category_id) {
        depositMap[entry.category_id] = String(entry.security_deposit ?? '');
        existingDepositCategories.add(entry.category_id);
      }
    }
  );

  categories.forEach((cat) => {
    if (!Object.hasOwn(depositMap, cat.id)) {
      depositMap[cat.id] = '';
    }
  });

  return {
    state: {
      store: {
        store_name: storeData?.store_name || '',
        support_email: storeData?.support_email || '',
        support_phone: storeData?.support_phone || '',
        location: storeData?.location || '',
      },
      delivery: {
        service_area: deliveryData?.service_area || '',
        estimated_delivery_days: String(
          deliveryData?.estimated_delivery_days ?? 2
        ),
        delivery_fee: String(deliveryData?.delivery_fee ?? '0.00'),
        free_delivery_threshold: String(
          deliveryData?.free_delivery_threshold ?? '0.00'
        ),
      },
      rental: {
        min_rental_days: String(rentalData?.min_rental_days ?? 1),
        max_rental_days: String(rentalData?.max_rental_days ?? 30),
      },
      categoryDeposits: depositMap,
      notifications: {
        notify_new_orders: Boolean(notificationsData?.notify_new_orders),
        notify_customer_requests: Boolean(
          notificationsData?.notify_customer_requests
        ),
      },
    },
    existingDepositCategories,
  };
}

function parseMoneyInput(value, label) {
  const trimmed = String(value ?? '').trim();
  if (!trimmed || !/^\d+(?:\.\d{1,2})?$/.test(trimmed)) {
    throw new Error(
      `${label} must be a non-negative amount with up to 2 decimal places.`
    );
  }
  const num = Number(trimmed);
  if (!Number.isFinite(num) || num < 0) {
    throw new Error(`${label} must be a non-negative amount.`);
  }
  return num.toFixed(2);
}

function parseIntInput(value, label, min, max) {
  const trimmed = String(value ?? '').trim();
  if (!/^\d+$/.test(trimmed)) {
    throw new Error(`${label} must be a whole number from ${min} to ${max}.`);
  }
  const num = Number.parseInt(trimmed, 10);
  if (!Number.isInteger(num) || num < min || num > max) {
    throw new Error(`${label} must be a whole number from ${min} to ${max}.`);
  }
  return num;
}

function AdminSettings() {
  const { admin, token, logout } = useAdminSession();
  const navigate = useNavigate();
  const location = useLocation();

  const isSuperAdmin = Boolean(admin?.roles?.includes('super_admin'));

  const [categories, setCategories] = useState([]);
  const [settings, setSettings] = useState(null);
  const [savedSnapshot, setSavedSnapshot] = useState(null);
  const [existingDepositIds, setExistingDepositIds] = useState(new Set());

  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [restricted, setRestricted] = useState(false);
  const [retryCount, setRetryCount] = useState(0);

  const [isSaving, setIsSaving] = useState(false);
  const [feedback, setFeedback] = useState(null);

  const isMountedRef = useRef(true);
  const saveAbortRef = useRef(null);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      saveAbortRef.current?.abort();
      saveAbortRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!token) {
      return undefined;
    }

    if (!isSuperAdmin) {
      setIsLoading(false);
      setRestricted(true);
      setSettings(null);
      return undefined;
    }

    const controller = new AbortController();
    let isActive = true;

    async function loadSettings() {
      setIsLoading(true);
      setLoadError('');
      setRestricted(false);

      try {
        const [
          storeData,
          deliveryData,
          rentalData,
          depositsData,
          notificationsData,
          categoriesData,
        ] = await Promise.all([
          apiRequest('/admin/settings/store', {
            token,
            signal: controller.signal,
          }),
          apiRequest('/admin/settings/delivery', {
            token,
            signal: controller.signal,
          }),
          apiRequest('/admin/settings/rental', {
            token,
            signal: controller.signal,
          }),
          apiRequest('/admin/settings/category-deposits', {
            token,
            signal: controller.signal,
          }),
          apiRequest('/admin/settings/notifications', {
            token,
            signal: controller.signal,
          }),
          apiRequest('/categories', { signal: controller.signal }),
        ]);

        if (!isActive || !isMountedRef.current || controller.signal.aborted) {
          return;
        }

        const resolvedCategories = Array.isArray(categoriesData)
          ? categoriesData
          : [];
        const { state, existingDepositCategories } = buildSettingsFormState(
          storeData,
          deliveryData,
          rentalData,
          depositsData,
          notificationsData,
          resolvedCategories
        );

        setCategories(resolvedCategories);
        setSettings(state);
        setSavedSnapshot(state);
        setExistingDepositIds(existingDepositCategories);
      } catch (err) {
        if (
          !isActive ||
          !isMountedRef.current ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        if (
          err?.status === 401 ||
          (err?.status === 403 && /inactive/i.test(err?.message || ''))
        ) {
          logout();
          navigate('/admin/login', {
            replace: true,
            state: { from: location, sessionExpired: true },
          });
          return;
        }

        if (err?.status === 403) {
          setRestricted(true);
        } else {
          setLoadError(
            err instanceof Error && err.message
              ? err.message
              : 'Unable to load admin settings right now.'
          );
        }
      } finally {
        if (isActive && isMountedRef.current && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadSettings();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, [token, isSuperAdmin, retryCount, logout, navigate, location]);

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

  const handleDiscardChanges = () => {
    if (!savedSnapshot || isSaving) {
      return;
    }
    setSettings(savedSnapshot);
    setFeedback({
      type: 'success',
      message: 'Unsaved changes reverted to the last loaded backend values.',
    });
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isSaving || !settings || !token) {
      return;
    }

    setFeedback(null);

    let storePayload;
    let deliveryPayload;
    let rentalPayload;
    let notificationsPayload;
    let depositPayloads;

    try {
      const storeName = settings.store.store_name.trim();
      const supportEmail = settings.store.support_email.trim();
      const supportPhone = settings.store.support_phone.trim();
      const storeLocation = settings.store.location.trim();
      if (!storeName || !supportEmail || !supportPhone || !storeLocation) {
        throw new Error('All store information fields are required.');
      }
      storePayload = {
        store_name: storeName,
        support_email: supportEmail,
        support_phone: supportPhone,
        location: storeLocation,
      };

      const serviceArea = settings.delivery.service_area.trim();
      if (!serviceArea) {
        throw new Error('Service area is required.');
      }
      deliveryPayload = {
        service_area: serviceArea,
        estimated_delivery_days: parseIntInput(
          settings.delivery.estimated_delivery_days,
          'Estimated delivery days',
          1,
          30
        ),
        delivery_fee: parseMoneyInput(
          settings.delivery.delivery_fee,
          'Delivery fee'
        ),
        free_delivery_threshold: parseMoneyInput(
          settings.delivery.free_delivery_threshold,
          'Free-delivery threshold'
        ),
      };

      const minDays = parseIntInput(
        settings.rental.min_rental_days,
        'Minimum rental days',
        1,
        30
      );
      const maxDays = parseIntInput(
        settings.rental.max_rental_days,
        'Maximum rental days',
        1,
        30
      );
      if (maxDays < minDays) {
        throw new Error(
          'Maximum rental days cannot be less than minimum rental days.'
        );
      }
      rentalPayload = {
        min_rental_days: minDays,
        max_rental_days: maxDays,
      };

      notificationsPayload = {
        notify_new_orders: Boolean(settings.notifications.notify_new_orders),
        notify_customer_requests: Boolean(
          settings.notifications.notify_customer_requests
        ),
      };

      depositPayloads = [];
      for (const category of categories) {
        const rawVal = String(
          settings.categoryDeposits[category.id] ?? ''
        ).trim();
        if (!rawVal) {
          if (existingDepositIds.has(category.id)) {
            throw new Error(
              `Enter a security deposit for ${category.name}.`
            );
          }
          continue;
        }
        depositPayloads.push({
          categoryId: category.id,
          payload: {
            security_deposit: parseMoneyInput(
              rawVal,
              `${category.name} security deposit`
            ),
          },
        });
      }
    } catch (validationError) {
      setFeedback({
        type: 'error',
        message: validationError.message,
      });
      return;
    }

    saveAbortRef.current?.abort();
    const controller = new AbortController();
    saveAbortRef.current = controller;
    setIsSaving(true);

    try {
      const [
        savedStore,
        savedDelivery,
        savedRental,
        savedNotifications,
        ...savedDeposits
      ] = await Promise.all([
        apiRequest('/admin/settings/store', {
          method: 'PUT',
          token,
          signal: controller.signal,
          body: storePayload,
        }),
        apiRequest('/admin/settings/delivery', {
          method: 'PUT',
          token,
          signal: controller.signal,
          body: deliveryPayload,
        }),
        apiRequest('/admin/settings/rental', {
          method: 'PUT',
          token,
          signal: controller.signal,
          body: rentalPayload,
        }),
        apiRequest('/admin/settings/notifications', {
          method: 'PUT',
          token,
          signal: controller.signal,
          body: notificationsPayload,
        }),
        ...depositPayloads.map((entry) =>
          apiRequest(
            `/admin/settings/category-deposits/${encodeURIComponent(
              entry.categoryId
            )}`,
            {
              method: 'PUT',
              token,
              signal: controller.signal,
              body: entry.payload,
            }
          )
        ),
      ]);

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      const { state, existingDepositCategories } = buildSettingsFormState(
        savedStore,
        savedDelivery,
        savedRental,
        { items: savedDeposits },
        savedNotifications,
        categories
      );

      setSettings(state);
      setSavedSnapshot(state);
      setExistingDepositIds(existingDepositCategories);
      setFeedback({
        type: 'success',
        message: 'Settings saved to the backend.',
      });
    } catch (error) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        error?.name === 'AbortError'
      ) {
        return;
      }

      if (
        error?.status === 401 ||
        (error?.status === 403 && /inactive/i.test(error?.message || ''))
      ) {
        logout();
        navigate('/admin/login', {
          replace: true,
          state: { from: location, sessionExpired: true },
        });
        return;
      }

      setRetryCount((count) => count + 1);
      setFeedback({
        type: 'error',
        message:
          error instanceof Error && error.message
            ? `${error.message} Reloading the latest backend settings to check which changes were saved.`
            : 'Settings could not be fully saved. Reloading the latest backend settings.',
      });
    } finally {
      if (saveAbortRef.current === controller) {
        saveAbortRef.current = null;
      }
      if (isMountedRef.current && !controller.signal.aborted) {
        setIsSaving(false);
      }
    }
  };

  return (
    <section className="admin-page">
      <header className="admin-page-heading admin-settings-heading">
        <div>
          <p className="admin-eyebrow">CONFIGURATION · LIVE BACKEND</p>
          <h1>Settings</h1>
          <p>
            Manage store information, delivery thresholds, rental limits,
            category deposits, and admin notification preferences.
          </p>
        </div>
        <span className="admin-settings-badge">
          <Settings2 size={15} aria-hidden="true" />
          Backend settings
        </span>
      </header>

      {isLoading ? (
        <section className="admin-section" role="status" aria-live="polite">
          <div className="admin-empty-state admin-empty-state--compact">
            <h2>Loading settings...</h2>
            <p>Fetching platform configuration from the backend.</p>
          </div>
        </section>
      ) : restricted ? (
        <section className="admin-section" role="alert">
          <div className="admin-empty-state admin-empty-state--compact">
            <h2>Super administrator access required</h2>
            <p>
              Platform settings require the <code>super_admin</code> role.
            </p>
          </div>
        </section>
      ) : loadError ? (
        <section className="admin-section" role="alert">
          <div className="admin-empty-state admin-empty-state--compact">
            <h2>Unable to load settings</h2>
            <p>{loadError}</p>
            <button
              type="button"
              className="admin-button admin-button--secondary"
              onClick={() => setRetryCount((count) => count + 1)}
            >
              Retry
            </button>
          </div>
        </section>
      ) : settings ? (
        <>
          {feedback && (
            <p
              className={`admin-feedback admin-feedback--${feedback.type}`}
              role={feedback.type === 'error' ? 'alert' : 'status'}
              style={{ margin: '0 0 18px' }}
            >
              {feedback.message}
            </p>
          )}

          <form className="admin-settings-form" onSubmit={handleSubmit}>
            <section
              className="admin-section admin-settings-section"
              aria-labelledby="admin-store-settings-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-store-settings-title">Store information</h2>
                  <p>Configured store identity and support contact details.</p>
                </div>
              </div>
              <div className="admin-settings-fields">
                <label className="admin-field">
                  <span>Store name</span>
                  <input
                    type="text"
                    value={settings.store.store_name}
                    onChange={(event) =>
                      updateSection('store', 'store_name', event.target.value)
                    }
                    maxLength={150}
                    disabled={isSaving}
                    required
                  />
                </label>
                <label className="admin-field">
                  <span>Support email</span>
                  <input
                    type="email"
                    value={settings.store.support_email}
                    onChange={(event) =>
                      updateSection(
                        'store',
                        'support_email',
                        event.target.value
                      )
                    }
                    maxLength={255}
                    disabled={isSaving}
                    required
                  />
                </label>
                <label className="admin-field">
                  <span>Support phone</span>
                  <input
                    type="tel"
                    value={settings.store.support_phone}
                    onChange={(event) =>
                      updateSection(
                        'store',
                        'support_phone',
                        event.target.value
                      )
                    }
                    maxLength={20}
                    disabled={isSaving}
                    required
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
                    maxLength={150}
                    disabled={isSaving}
                    required
                  />
                </label>
              </div>
            </section>

            <section
              className="admin-section admin-settings-section"
              aria-labelledby="admin-delivery-settings-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-delivery-settings-title">
                    Delivery configuration
                  </h2>
                  <p>
                    Delivery fee and free-delivery threshold applied during
                    backend order calculation.
                  </p>
                </div>
              </div>
              <div className="admin-settings-fields">
                <label className="admin-field">
                  <span>Service area</span>
                  <input
                    type="text"
                    value={settings.delivery.service_area}
                    onChange={(event) =>
                      updateSection(
                        'delivery',
                        'service_area',
                        event.target.value
                      )
                    }
                    maxLength={150}
                    disabled={isSaving}
                    required
                  />
                </label>
                <label className="admin-field">
                  <span>Estimated delivery days</span>
                  <input
                    type="number"
                    value={settings.delivery.estimated_delivery_days}
                    onChange={(event) =>
                      updateSection(
                        'delivery',
                        'estimated_delivery_days',
                        event.target.value
                      )
                    }
                    min="1"
                    max="30"
                    step="1"
                    disabled={isSaving}
                    required
                  />
                </label>
                <label className="admin-field">
                  <span>Delivery fee (₹)</span>
                  <input
                    type="number"
                    value={settings.delivery.delivery_fee}
                    onChange={(event) =>
                      updateSection(
                        'delivery',
                        'delivery_fee',
                        event.target.value
                      )
                    }
                    min="0"
                    step="0.01"
                    disabled={isSaving}
                    required
                  />
                </label>
                <label className="admin-field">
                  <span>Free-delivery threshold (₹)</span>
                  <input
                    type="number"
                    value={settings.delivery.free_delivery_threshold}
                    onChange={(event) =>
                      updateSection(
                        'delivery',
                        'free_delivery_threshold',
                        event.target.value
                      )
                    }
                    min="0"
                    step="0.01"
                    disabled={isSaving}
                    required
                  />
                </label>
              </div>
            </section>

            <section
              className="admin-section admin-settings-section"
              aria-labelledby="admin-rental-settings-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-rental-settings-title">
                    Rental policies & category deposits
                  </h2>
                  <p>
                    Allowed rental day bounds and category-level security
                    deposit defaults.
                  </p>
                </div>
              </div>
              <div className="admin-settings-fields admin-settings-fields--compact">
                <label className="admin-field">
                  <span>Minimum rental days</span>
                  <input
                    type="number"
                    value={settings.rental.min_rental_days}
                    onChange={(event) =>
                      updateSection(
                        'rental',
                        'min_rental_days',
                        event.target.value
                      )
                    }
                    min="1"
                    max="30"
                    step="1"
                    disabled={isSaving}
                    required
                  />
                </label>
                <label className="admin-field">
                  <span>Maximum rental days</span>
                  <input
                    type="number"
                    value={settings.rental.max_rental_days}
                    onChange={(event) =>
                      updateSection(
                        'rental',
                        'max_rental_days',
                        event.target.value
                      )
                    }
                    min="1"
                    max="30"
                    step="1"
                    disabled={isSaving}
                    required
                  />
                </label>
              </div>
              {categories.length > 0 && (
                <div className="admin-deposit-settings">
                  {categories.map((category) => (
                    <label className="admin-field" key={category.id}>
                      <span>{category.name} deposit (₹)</span>
                      <input
                        type="number"
                        value={settings.categoryDeposits[category.id] ?? ''}
                        onChange={(event) =>
                          updateSection(
                            'categoryDeposits',
                            category.id,
                            event.target.value
                          )
                        }
                        min="0"
                        step="0.01"
                        placeholder="Not set"
                        disabled={isSaving}
                      />
                    </label>
                  ))}
                </div>
              )}
              <p className="admin-settings-note">
                Security deposit amounts shown during checkout are prototype
                estimates; no live deposit is collected or refunded.
              </p>
            </section>

            <section
              className="admin-section admin-settings-section"
              aria-labelledby="admin-notification-settings-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-notification-settings-title">
                    Notification preferences
                  </h2>
                  <p>
                    Saved per administrator account via the backend preferences
                    endpoint.
                  </p>
                </div>
              </div>
              <div className="admin-settings-toggles">
                <label className="admin-toggle-option">
                  <input
                    type="checkbox"
                    checked={settings.notifications.notify_new_orders}
                    onChange={(event) =>
                      updateSection(
                        'notifications',
                        'notify_new_orders',
                        event.target.checked
                      )
                    }
                    disabled={isSaving}
                  />
                  <span>New orders</span>
                </label>
                <label className="admin-toggle-option">
                  <input
                    type="checkbox"
                    checked={settings.notifications.notify_customer_requests}
                    onChange={(event) =>
                      updateSection(
                        'notifications',
                        'notify_customer_requests',
                        event.target.checked
                      )
                    }
                    disabled={isSaving}
                  />
                  <span>Customer requests</span>
                </label>
              </div>
            </section>

            <section
              className="admin-section admin-settings-section"
              aria-labelledby="admin-profile-settings-title"
            >
              <div className="admin-section__heading">
                <div>
                  <h2 id="admin-profile-settings-title">
                    Authenticated admin profile
                  </h2>
                  <p>
                    Read-only account details from{' '}
                    <code>/admin/auth/me</code>. Admin profile editing is not
                    supported by the backend API.
                  </p>
                </div>
              </div>
              <div className="admin-settings-fields">
                <label className="admin-field">
                  <span>Full name</span>
                  <input
                    type="text"
                    value={admin?.full_name || ''}
                    readOnly
                    disabled
                  />
                </label>
                <label className="admin-field">
                  <span>Email</span>
                  <input
                    type="email"
                    value={admin?.email || ''}
                    readOnly
                    disabled
                  />
                </label>
                <label className="admin-field">
                  <span>Roles</span>
                  <input
                    type="text"
                    value={
                      Array.isArray(admin?.roles) ? admin.roles.join(', ') : ''
                    }
                    readOnly
                    disabled
                  />
                </label>
              </div>
            </section>

            <div className="admin-settings-actions">
              <button
                type="button"
                className="admin-button admin-button--secondary"
                onClick={handleDiscardChanges}
                disabled={isSaving}
              >
                <RotateCcw size={16} aria-hidden="true" />
                Discard changes
              </button>
              <button
                type="submit"
                className="admin-button admin-button--primary"
                disabled={isSaving}
              >
                <Save size={16} aria-hidden="true" />
                {isSaving ? 'Saving...' : 'Save settings'}
              </button>
            </div>
          </form>
        </>
      ) : null}
    </section>
  );
}

export default AdminSettings;