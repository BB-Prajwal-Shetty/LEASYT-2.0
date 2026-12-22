import { CATEGORY_LIST } from '../data/categoryData.js';
import {
  DELIVERY_FEE_STANDARD,
  FREE_DELIVERY_THRESHOLD,
  MAX_RENTAL_DAYS,
} from '../utils/cart.js';

export const ADMIN_SETTINGS_STORAGE_KEY = 'leasyt_admin_demo_settings';

function getDefaultDeposits() {
  return Object.fromEntries(
    CATEGORY_LIST.map((category) => [category.slug, category.sampleDeposit])
  );
}

export function getDefaultAdminSettings(adminEmail = '') {
  return {
    store: {
      name: 'LEASYT',
      contactEmail: 'support@leasyt.in',
      contactPhone: '+91 63 6323 8988',
      location: 'Bengaluru, India',
    },
    delivery: {
      serviceArea: 'Bengaluru',
      estimatedDays: 2,
      deliveryFee: DELIVERY_FEE_STANDARD,
      freeDeliveryThreshold: FREE_DELIVERY_THRESHOLD,
    },
    rental: {
      minimumDays: 1,
      maximumDays: MAX_RENTAL_DAYS,
      sampleDeposits: getDefaultDeposits(),
    },
    notifications: {
      newOrders: false,
      customerRequests: false,
    },
    profile: {
      displayName: 'Demo administrator',
      email: adminEmail.trim().toLowerCase() || 'demo-admin@example.test',
    },
  };
}

function requireText(value, label, maxLength) {
  const text = typeof value === 'string' ? value.trim() : '';
  if (!text) throw new Error(`${label} is required.`);
  if (text.length > maxLength) {
    throw new Error(`${label} must be ${maxLength} characters or fewer.`);
  }
  return text;
}

function requireEmail(value, label) {
  const email = requireText(value, label, 160).toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    throw new Error(`Enter a valid ${label.toLowerCase()}.`);
  }
  return email;
}

function requireInteger(value, label, min, max) {
  const number = Number(value);
  if (!Number.isInteger(number) || number < min || number > max) {
    throw new Error(`${label} must be a whole number from ${min} to ${max}.`);
  }
  return number;
}

function requireSection(settings, section) {
  const value = settings?.[section];
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error(`Complete the ${section} settings.`);
  }
  return value;
}

export function validateAdminSettings(settings) {
  const store = requireSection(settings, 'store');
  const delivery = requireSection(settings, 'delivery');
  const rental = requireSection(settings, 'rental');
  const notifications = requireSection(settings, 'notifications');
  const profile = requireSection(settings, 'profile');
  const minimumDays = requireInteger(
    rental.minimumDays,
    'Minimum rental duration',
    1,
    MAX_RENTAL_DAYS
  );
  const maximumDays = requireInteger(
    rental.maximumDays,
    'Maximum rental duration',
    1,
    MAX_RENTAL_DAYS
  );
  if (maximumDays < minimumDays) {
    throw new Error('Maximum rental duration cannot be less than the minimum.');
  }

  const deposits = requireSection(rental, 'sampleDeposits');
  const sampleDeposits = Object.fromEntries(
    CATEGORY_LIST.map((category) => [
      category.slug,
      requireInteger(
        deposits[category.slug],
        `${category.name} sample deposit`,
        0,
        100000
      ),
    ])
  );
  const contactPhone =
    typeof store.contactPhone === 'string' ? store.contactPhone.trim() : '';
  if (contactPhone && !/^[+()\d\s.-]{7,24}$/.test(contactPhone)) {
    throw new Error('Enter a valid store contact phone number.');
  }
  if (
    typeof notifications.newOrders !== 'boolean' ||
    typeof notifications.customerRequests !== 'boolean'
  ) {
    throw new Error('Choose valid notification preferences.');
  }

  return {
    store: {
      name: requireText(store.name, 'Store name', 80),
      contactEmail: requireEmail(store.contactEmail, 'store contact email'),
      contactPhone,
      location: requireText(store.location, 'Store location', 160),
    },
    delivery: {
      serviceArea: requireText(delivery.serviceArea, 'Service area', 100),
      estimatedDays: requireInteger(
        delivery.estimatedDays,
        'Estimated delivery days',
        1,
        MAX_RENTAL_DAYS
      ),
      deliveryFee: requireInteger(delivery.deliveryFee, 'Sample delivery fee', 0, 100000),
      freeDeliveryThreshold: requireInteger(
        delivery.freeDeliveryThreshold,
        'Sample free-delivery threshold',
        0,
        1000000
      ),
    },
    rental: {
      minimumDays,
      maximumDays,
      sampleDeposits,
    },
    notifications: {
      newOrders: notifications.newOrders,
      customerRequests: notifications.customerRequests,
    },
    profile: {
      displayName: requireText(profile.displayName, 'Admin display name', 80),
      email: requireEmail(profile.email, 'admin profile email'),
    },
  };
}

function mergeSettings(defaults, saved) {
  if (!saved || typeof saved !== 'object' || Array.isArray(saved)) {
    throw new Error('Saved admin settings have an unsupported format.');
  }
  return {
    store: { ...defaults.store, ...saved.store },
    delivery: { ...defaults.delivery, ...saved.delivery },
    rental: {
      ...defaults.rental,
      ...saved.rental,
      sampleDeposits: {
        ...defaults.rental.sampleDeposits,
        ...saved.rental?.sampleDeposits,
      },
    },
    notifications: { ...defaults.notifications, ...saved.notifications },
    profile: { ...defaults.profile, ...saved.profile },
  };
}

export function loadAdminSettings(adminEmail = '') {
  const defaults = getDefaultAdminSettings(adminEmail);
  let serialized;
  try {
    serialized = localStorage.getItem(ADMIN_SETTINGS_STORAGE_KEY);
  } catch {
    return {
      settings: defaults,
      error: 'Admin settings could not be read from this browser.',
    };
  }
  if (!serialized) return { settings: defaults, error: '' };

  try {
    const saved = JSON.parse(serialized);
    const settings = validateAdminSettings(mergeSettings(defaults, saved));
    return { settings, error: '' };
  } catch (error) {
    return {
      settings: defaults,
      error:
        error.message ||
        'Saved admin settings are invalid. Reset the demo settings to continue.',
    };
  }
}

export function saveAdminSettings(settings) {
  const validatedSettings = validateAdminSettings(settings);
  localStorage.setItem(
    ADMIN_SETTINGS_STORAGE_KEY,
    JSON.stringify(validatedSettings)
  );
  return validatedSettings;
}

export function resetAdminSettings() {
  localStorage.removeItem(ADMIN_SETTINGS_STORAGE_KEY);
}
