import assert from 'node:assert/strict';
import test from 'node:test';
import {
  getAllDemoOrders,
  getDemoOrderById,
  getOrdersForUser,
  ORDERS_STORAGE_KEY,
  recordOrderRequest,
  saveOrder,
  updateDemoOrderStatus,
} from './orders.js';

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

test('admin demo status updates persist and keep customer order requests compatible', (t) => {
  const previousStorage = globalThis.localStorage;
  globalThis.localStorage = new MemoryStorage();
  t.after(() => {
    if (previousStorage === undefined) {
      delete globalThis.localStorage;
    } else {
      globalThis.localStorage = previousStorage;
    }
  });

  const order = {
    id: 'LY-ADMIN-TEST',
    createdAt: new Date().toISOString(),
    status: 'demo-confirmed',
    paymentMethod: 'upi',
    items: [
      {
        id: 'book-1',
        name: 'Atomic Habits',
        days: 2,
        quantity: 1,
        dailyPrice: 35,
        deposit: 300,
      },
    ],
    address: { fullName: 'Demo Customer' },
    totals: {
      rentalSubtotal: 70,
      totalSecurityDeposit: 300,
      deliveryFee: 99,
      estimatedTotalPayable: 469,
    },
  };
  saveOrder(order, 'Customer@Example.test');

  assert.equal(getAllDemoOrders().length, 1);
  assert.equal(getDemoOrderById(order.id)?.userEmail, 'customer@example.test');

  const adminUpdated = updateDemoOrderStatus(
    order.id,
    'demo-return-requested'
  );
  assert.equal(adminUpdated.customerRequest.type, 'return');
  assert.equal(
    getDemoOrderById(order.id)?.status,
    'demo-return-requested'
  );
  assert.throws(
    () => recordOrderRequest(order.id, 'customer@example.test', 'return'),
    /already been recorded/
  );

  const resetOrder = updateDemoOrderStatus(order.id, 'demo-confirmed');
  assert.equal(Object.hasOwn(resetOrder, 'customerRequest'), false);

  const customerUpdated = recordOrderRequest(
    order.id,
    'customer@example.test',
    'return'
  );
  assert.equal(customerUpdated.status, 'demo-return-requested');
  assert.equal(getOrdersForUser('customer@example.test').length, 1);
  assert.equal(
    globalThis.localStorage.getItem(ORDERS_STORAGE_KEY) !== null,
    true
  );
  assert.throws(
    () => updateDemoOrderStatus(order.id, 'shipped'),
    /supported demo order status/
  );
  assert.throws(
    () => updateDemoOrderStatus('missing-order', 'demo-confirmed'),
    /could not be found/
  );
});
