import assert from 'node:assert/strict';
import test from 'node:test';
import { calculateDemoAnalytics } from './analyticsData.js';

function createOrder({
  id,
  createdAt,
  userEmail = 'renter@example.test',
  status = 'demo-confirmed',
  item = {},
  rentalSubtotal = 100,
}) {
  return {
    id,
    createdAt,
    userEmail,
    status,
    items: [
      {
        id: 'book-1',
        name: 'Atomic Habits',
        category: 'Books',
        days: 2,
        quantity: 1,
        dailyPrice: 35,
        ...item,
      },
    ],
    totals: { rentalSubtotal },
  };
}

test('analytics aggregates demo orders, statuses, customers, and rental activity', () => {
  const now = new Date(2026, 11, 22, 12);
  const orders = [
    createOrder({
      id: 'recent-1',
      createdAt: new Date(2026, 11, 22, 8).toISOString(),
      item: { days: 3, quantity: 2 },
      rentalSubtotal: 210,
    }),
    createOrder({
      id: 'recent-2',
      createdAt: new Date(2026, 11, 19, 8).toISOString(),
      userEmail: 'second@example.test',
      status: 'demo-return-requested',
      item: { id: 'gadgets-1', name: 'Camera', category: 'Gadgets', days: 4 },
      rentalSubtotal: 400,
    }),
    createOrder({
      id: 'older',
      createdAt: new Date(2026, 10, 1, 8).toISOString(),
      rentalSubtotal: 75,
    }),
    createOrder({
      id: 'future',
      createdAt: new Date(2026, 11, 23, 8).toISOString(),
      rentalSubtotal: 900,
    }),
  ];

  const weekly = calculateDemoAnalytics(orders, '7d', now);
  assert.equal(weekly.orderCount, 2);
  assert.equal(weekly.estimatedRentalCharges, 610);
  assert.equal(weekly.rentalDays, 10);
  assert.equal(weekly.customerCount, 2);
  assert.equal(
    weekly.statusBreakdown.find((entry) => entry.status === 'demo-return-requested')
      .count,
    1
  );
  assert.equal(weekly.popularProducts[0].name, 'Atomic Habits');
  assert.equal(weekly.popularProducts[0].rentalDays, 6);
  assert.equal(
    weekly.trendBuckets.reduce((total, bucket) => total + bucket.orderCount, 0),
    weekly.orderCount
  );

  assert.equal(calculateDemoAnalytics(orders, '30d', now).orderCount, 2);
  assert.equal(calculateDemoAnalytics(orders, 'all', now).orderCount, 3);
});

test('analytics provides zeroed summaries and trend buckets for empty ranges', () => {
  const analytics = calculateDemoAnalytics(
    [
      createOrder({
        id: 'old-order',
        createdAt: new Date(2020, 0, 1).toISOString(),
      }),
    ],
    '7d',
    new Date(2026, 11, 22, 12)
  );

  assert.equal(analytics.orderCount, 0);
  assert.equal(analytics.estimatedRentalCharges, 0);
  assert.equal(analytics.popularProducts.length, 0);
  assert.equal(analytics.trendBuckets.length, 7);
});
