import assert from 'node:assert/strict';
import test from 'node:test';
import { PRODUCTS } from '../data/categoryData.js';
import {
  ADMIN_DEMO_CATALOG_KEY,
  getDefaultDemoStock,
  loadAdminDemoCatalog,
  saveAdminDemoProduct,
} from './adminDemoData.js';

class MemoryStorage {
  values = new Map();

  getItem(key) {
    return this.values.get(String(key)) ?? null;
  }

  setItem(key, value) {
    this.values.set(String(key), String(value));
  }
}

function withDemoStorage(t, run) {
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

test('admin product overrides and inventory remain separate from storefront catalogue', (t) => {
  withDemoStorage(t, (storage) => {
    const originalProduct = { ...PRODUCTS[0] };
    const initialCatalog = loadAdminDemoCatalog();
    assert.equal(initialCatalog.products.length, PRODUCTS.length);
    assert.equal(initialCatalog.inventory[originalProduct.id] >= 1, true);

    saveAdminDemoProduct(originalProduct.id, {
      name: 'Admin Demo Copy',
      category: originalProduct.category,
      pricePerDay: 99,
      image: originalProduct.image,
      demoStock: 2,
    });
    const updatedCatalog = loadAdminDemoCatalog();

    assert.equal(updatedCatalog.products[0].name, 'Admin Demo Copy');
    assert.equal(updatedCatalog.products[0].adminOverride, true);
    assert.equal(updatedCatalog.inventory[originalProduct.id], 2);
    assert.deepEqual(PRODUCTS[0], originalProduct);
    assert.equal(storage.getItem(ADMIN_DEMO_CATALOG_KEY) !== null, true);
  });
});

test('new products are admin-only demo additions and inputs are validated', (t) => {
  withDemoStorage(t, () => {
    const saved = saveAdminDemoProduct(null, {
      name: 'Sample Tripod',
      category: 'gadgets',
      pricePerDay: 150,
      image: '',
      demoStock: 4,
    });
    const catalog = loadAdminDemoCatalog();

    assert.equal(saved.product.demoOnly, true);
    assert.equal(catalog.products.length, PRODUCTS.length + 1);
    assert.equal(catalog.products.at(-1).name, 'Sample Tripod');
    assert.equal(catalog.inventory[saved.product.id], 4);
    assert.throws(
      () =>
        saveAdminDemoProduct(null, {
          name: 'Invalid category',
          category: 'unknown',
          pricePerDay: 100,
          demoStock: 2,
        }),
      /supported product category/
    );
    assert.throws(
      () =>
        saveAdminDemoProduct(null, {
          name: 'Invalid stock',
          category: 'books',
          pricePerDay: 100,
          demoStock: -1,
        }),
      /whole number/
    );
  });
});

test('default demo stock is stable and bounded', () => {
  const firstValue = getDefaultDemoStock('book-1', 0);
  assert.equal(firstValue, getDefaultDemoStock('book-1', 0));
  assert.equal(firstValue >= 1 && firstValue <= 12, true);
});
