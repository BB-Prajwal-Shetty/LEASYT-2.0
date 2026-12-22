import { CATEGORY_LIST, PRODUCTS } from '../data/categoryData.js';
import { STATUS_LABELS } from '../utils/orderLabels.js';
import { normalizeOrderEmail } from '../utils/orders.js';

export const ANALYTICS_DATE_RANGES = [
  { value: '7d', label: 'Last 7 days' },
  { value: '30d', label: 'Last 30 days' },
  { value: '90d', label: 'Last 90 days' },
  { value: 'all', label: 'All time' },
];

const DAY_IN_MS = 24 * 60 * 60 * 1000;
const RANGE_DAYS = { '7d': 7, '30d': 30, '90d': 90 };
const TREND_BUCKET_COUNTS = { '7d': 7, '30d': 5, '90d': 6 };
const PRODUCT_BY_ID = new Map(PRODUCTS.map((product) => [product.id, product]));
const CATEGORY_BY_KEY = new Map(
  CATEGORY_LIST.flatMap((category) => [
    [category.slug.toLowerCase(), category.name],
    [category.name.toLowerCase(), category.name],
  ])
);

function getStartOfDay(date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

function getRangeStart(range, now) {
  if (range === 'all') return null;
  const days = RANGE_DAYS[range] || RANGE_DAYS['30d'];
  const start = getStartOfDay(now);
  start.setDate(start.getDate() - days + 1);
  return start;
}

function formatDayRange(start, end) {
  const lastDay = new Date(end.getTime() - DAY_IN_MS);
  if (start.getMonth() === lastDay.getMonth()) {
    return `${start.getDate()}–${lastDay.getDate()} ${start.toLocaleDateString('en-IN', {
      month: 'short',
    })}`;
  }
  const startLabel = start.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
  });
  const endLabel = lastDay.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
  });
  return `${startLabel}–${endLabel}`;
}

function createTrendBuckets(range, now) {
  if (range === 'all') {
    const currentMonth = new Date(now.getFullYear(), now.getMonth(), 1);
    return Array.from({ length: 6 }, (_, index) => {
      const start = new Date(
        currentMonth.getFullYear(),
        currentMonth.getMonth() - 5 + index,
        1
      );
      const end = new Date(start.getFullYear(), start.getMonth() + 1, 1);
      return {
        start,
        end,
        label: start.toLocaleDateString('en-IN', {
          month: 'short',
          year: '2-digit',
        }),
        orderCount: 0,
        estimatedRentalCharges: 0,
      };
    });
  }

  const days = RANGE_DAYS[range] || RANGE_DAYS['30d'];
  const count = TREND_BUCKET_COUNTS[range] || TREND_BUCKET_COUNTS['30d'];
  const rangeStart = getRangeStart(range, now);
  return Array.from({ length: count }, (_, index) => {
    const firstDayOffset = Math.floor((index * days) / count);
    const nextDayOffset = Math.floor(((index + 1) * days) / count);
    const start = new Date(rangeStart);
    start.setDate(start.getDate() + firstDayOffset);
    const end = new Date(rangeStart);
    end.setDate(end.getDate() + nextDayOffset);
    return {
      start,
      end,
      label:
        range === '7d'
          ? start.toLocaleDateString('en-IN', {
              weekday: 'short',
              day: 'numeric',
            })
          : formatDayRange(start, end),
      orderCount: 0,
      estimatedRentalCharges: 0,
    };
  });
}

function getOrderStatus(order) {
  return Object.hasOwn(STATUS_LABELS, order.status)
    ? order.status
    : 'demo-confirmed';
}

function getCategoryLabel(item, product) {
  const categoryValue =
    typeof item.category === 'string'
      ? item.category
      : typeof item.categoryLabel === 'string'
        ? item.categoryLabel
        : '';
  return (
    CATEGORY_BY_KEY.get(categoryValue.toLowerCase()) ||
    categoryValue ||
    product?.categoryLabel ||
    'Category not recorded'
  );
}

export function calculateDemoAnalytics(orders, range = '30d', referenceDate = new Date()) {
  const now =
    referenceDate instanceof Date ? new Date(referenceDate) : new Date(referenceDate);
  const rangeStart = getRangeStart(range, now);
  const periodOrders = orders.filter((order) => {
    const createdAt = Date.parse(order.createdAt);
    return (
      Number.isFinite(createdAt) &&
      createdAt <= now.getTime() &&
      (!rangeStart || createdAt >= rangeStart.getTime())
    );
  });
  const statusCounts = Object.fromEntries(
    Object.keys(STATUS_LABELS).map((status) => [status, 0])
  );
  const productTotals = new Map();
  const categoryTotals = new Map();
  const customers = new Set();
  let rentalDays = 0;
  let estimatedRentalCharges = 0;

  periodOrders.forEach((order) => {
    statusCounts[getOrderStatus(order)] += 1;
    estimatedRentalCharges += order.totals?.rentalSubtotal || 0;
    const email = normalizeOrderEmail(order.userEmail);
    if (email) customers.add(email);

    order.items.forEach((item) => {
      const product = PRODUCT_BY_ID.get(item.id);
      const name = item.name || product?.name || 'Listing details unavailable';
      const category = getCategoryLabel(item, product);
      const duration = item.rentalDurationDays || item.days;
      const itemRentalDays = duration * item.quantity;
      rentalDays += itemRentalDays;

      const productTotal = productTotals.get(item.id) || {
        id: item.id,
        name,
        category,
        units: 0,
        rentalDays: 0,
      };
      productTotal.units += item.quantity;
      productTotal.rentalDays += itemRentalDays;
      productTotals.set(item.id, productTotal);

      const categoryTotal = categoryTotals.get(category) || {
        name: category,
        units: 0,
        rentalDays: 0,
      };
      categoryTotal.units += item.quantity;
      categoryTotal.rentalDays += itemRentalDays;
      categoryTotals.set(category, categoryTotal);
    });
  });

  const trendBuckets = createTrendBuckets(range, now);
  periodOrders.forEach((order) => {
    const timestamp = Date.parse(order.createdAt);
    const bucket = trendBuckets.find(
      (entry) =>
        timestamp >= entry.start.getTime() && timestamp < entry.end.getTime()
    );
    if (bucket) {
      bucket.orderCount += 1;
      bucket.estimatedRentalCharges += order.totals?.rentalSubtotal || 0;
    }
  });

  return {
    orderCount: periodOrders.length,
    estimatedRentalCharges,
    rentalDays,
    customerCount: customers.size,
    statusBreakdown: Object.entries(STATUS_LABELS).map(([status, label]) => ({
      status,
      label,
      count: statusCounts[status],
    })),
    popularProducts: [...productTotals.values()]
      .sort(
        (first, second) =>
          second.rentalDays - first.rentalDays ||
          second.units - first.units ||
          first.name.localeCompare(second.name)
      )
      .slice(0, 5),
    popularCategories: [...categoryTotals.values()]
      .sort(
        (first, second) =>
          second.rentalDays - first.rentalDays ||
          first.name.localeCompare(second.name)
      )
      .slice(0, 5),
    trendBuckets,
    trendDescription:
      range === '7d'
        ? 'Orders by day'
        : range === '30d'
          ? 'Orders by 6-day period'
          : range === '90d'
            ? 'Orders by 15-day period'
            : 'Orders by month · recent 6 months',
    allTimeTrendNote:
      range === 'all'
        ? 'Summary totals use all saved orders; the trend chart shows the most recent six months.'
        : '',
  };
}
