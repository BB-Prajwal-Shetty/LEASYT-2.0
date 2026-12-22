import assert from 'node:assert/strict';
import test from 'node:test';
import {
  ADMIN_SETTINGS_STORAGE_KEY,
  getDefaultAdminSettings,
  loadAdminSettings,
  resetAdminSettings,
  saveAdminSettings,
  validateAdminSettings,
} from './adminSettingsData.js';

class MemoryStorage {
  values = new Map();

  getItem(key) {
    return this.values.get(String(key)) ?? null;
  }

  setItem(key, value) {
    this.values.set(String(key), String(value));
  }

  removeItem(key) {
    this.values.delete(String(key));
  }
}

function withSettingsStorage(t, run) {
  const previousStorage = globalThis.localStorage;
  const storage = new MemoryStorage();
  globalThis.localStorage = storage;
  t.after(() => {
    if (previousStorage === undefined) {
      delete globalThis.localStorage;
    } else {
      globalThis.localStorage = previousStorage;
    }
  });
  run(storage);
}

test('admin settings save, reload, and reset independently in local storage', (t) => {
  withSettingsStorage(t, (storage) => {
    const defaults = getDefaultAdminSettings('admin@leasyt.in');
    const updated = {
      ...defaults,
      store: { ...defaults.store, name: 'LEASYT Demo Store' },
      delivery: { ...defaults.delivery, estimatedDays: 4 },
    };
    saveAdminSettings(updated);

    const loaded = loadAdminSettings('admin@leasyt.in');
    assert.equal(loaded.error, '');
    assert.equal(loaded.settings.store.name, 'LEASYT Demo Store');
    assert.equal(loaded.settings.delivery.estimatedDays, 4);
    assert.notEqual(storage.getItem(ADMIN_SETTINGS_STORAGE_KEY), null);

    resetAdminSettings();
    assert.equal(storage.getItem(ADMIN_SETTINGS_STORAGE_KEY), null);
    assert.equal(
      loadAdminSettings('admin@leasyt.in').settings.delivery.estimatedDays,
      defaults.delivery.estimatedDays
    );
  });
});

test('admin settings validate email, rental durations, and category deposits', () => {
  const defaults = getDefaultAdminSettings('admin@leasyt.in');
  assert.throws(
    () =>
      validateAdminSettings({
        ...defaults,
        store: { ...defaults.store, contactEmail: 'not-an-email' },
      }),
    /valid store contact email/
  );
  assert.throws(
    () =>
      validateAdminSettings({
        ...defaults,
        rental: {
          ...defaults.rental,
          minimumDays: 10,
          maximumDays: 2,
        },
      }),
    /cannot be less than the minimum/
  );
  assert.throws(
    () =>
      validateAdminSettings({
        ...defaults,
        rental: {
          ...defaults.rental,
          sampleDeposits: {
            ...defaults.rental.sampleDeposits,
            books: -1,
          },
        },
      }),
    /whole number from 0 to 100000/
  );
});
