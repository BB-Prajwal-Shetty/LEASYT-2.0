import { STATUS_LABELS } from './orderLabels.js';

export const ORDERS_STORAGE_KEY = 'leasyt_orders';

const REQUEST_STATUS_BY_TYPE = {
  cancellation: 'demo-cancellation-requested',
  extension: 'demo-extension-requested',
  return: 'demo-return-requested',
};
const REQUEST_TYPE_BY_STATUS = Object.fromEntries(
  Object.entries(REQUEST_STATUS_BY_TYPE).map(([type, status]) => [status, type])
);

export function normalizeOrderEmail(email) {
  return typeof email === 'string' ? email.trim().toLowerCase() : '';
}

export function createDemoOrderReference() {
  const suffix =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID().replace(/-/g, '').slice(0, 10)
      : Math.random().toString(36).slice(2, 12);
  return `LY-${Date.now().toString(36).toUpperCase()}-${suffix.toUpperCase()}`;
}

function isValidOrder(order) {
  return Boolean(
    order &&
      typeof order === 'object' &&
      typeof order.id === 'string' &&
      order.id.trim() &&
      normalizeOrderEmail(order.userEmail) &&
      typeof order.createdAt === 'string' &&
      !Number.isNaN(Date.parse(order.createdAt)) &&
      typeof order.paymentMethod === 'string' &&
      Array.isArray(order.items) &&
      order.items.every(
        (item) =>
          item &&
          typeof item === 'object' &&
          typeof item.id === 'string' &&
          Number.isInteger(item.days) &&
          item.days >= 1 &&
          Number.isInteger(item.quantity) &&
          item.quantity >= 1 &&
          Number.isFinite(item.dailyPrice) &&
          Number.isFinite(item.deposit)
      ) &&
      order.address &&
      typeof order.address === 'object' &&
      !Array.isArray(order.address) &&
      order.totals &&
      typeof order.totals === 'object' &&
      Number.isFinite(order.totals.rentalSubtotal) &&
      Number.isFinite(order.totals.totalSecurityDeposit) &&
      Number.isFinite(order.totals.deliveryFee) &&
      Number.isFinite(order.totals.estimatedTotalPayable)
  );
}

function readStoredOrders() {
  try {
    const storedOrders = localStorage.getItem(ORDERS_STORAGE_KEY);
    if (!storedOrders) return [];

    const parsedOrders = JSON.parse(storedOrders);
    if (!Array.isArray(parsedOrders)) return [];

    return parsedOrders.filter(isValidOrder);
  } catch {
    return [];
  }
}

export function getAllDemoOrders() {
  return readStoredOrders();
}

export function getDemoOrderById(orderId) {
  if (typeof orderId !== 'string' || !orderId.trim()) return null;
  return readStoredOrders().find((order) => order.id === orderId) || null;
}

export function updateDemoOrderStatus(orderId, status) {
  if (typeof orderId !== 'string' || !orderId.trim()) {
    throw new Error('A valid demo order reference is required.');
  }
  if (typeof status !== 'string' || !Object.hasOwn(STATUS_LABELS, status)) {
    throw new Error('Choose a supported demo order status.');
  }

  const orders = readStoredOrders();
  const orderIndex = orders.findIndex((order) => order.id === orderId);
  if (orderIndex < 0) throw new Error('This demo order could not be found.');

  const order = orders[orderIndex];
  const { customerRequest, ...orderWithoutRequest } = order;
  const requestType = REQUEST_TYPE_BY_STATUS[status];
  const updatedOrder = requestType
    ? {
        ...orderWithoutRequest,
        status,
        customerRequest: {
          type: requestType,
          status: 'demo-requested',
          createdAt:
            customerRequest?.type === requestType && customerRequest.createdAt
              ? customerRequest.createdAt
              : new Date().toISOString(),
        },
      }
    : { ...orderWithoutRequest, status };

  orders[orderIndex] = updatedOrder;
  localStorage.setItem(ORDERS_STORAGE_KEY, JSON.stringify(orders));
  return updatedOrder;
}

export function saveOrder(order, userEmail) {
  const normalizedEmail = normalizeOrderEmail(userEmail);
  if (!normalizedEmail) {
    throw new Error('A signed-in user email is required to save an order.');
  }
  const savedOrder = {
    ...order,
    userEmail: normalizedEmail,
  };
  if (!isValidOrder(savedOrder)) {
    throw new Error('A valid order is required.');
  }

  const orders = readStoredOrders();
  const existingIndex = orders.findIndex(
    (existingOrder) =>
      existingOrder.id === savedOrder.id &&
      normalizeOrderEmail(existingOrder.userEmail) === normalizedEmail
  );

  if (existingIndex >= 0) {
    orders[existingIndex] = savedOrder;
  } else {
    orders.unshift(savedOrder);
  }

  localStorage.setItem(ORDERS_STORAGE_KEY, JSON.stringify(orders));
  return savedOrder;
}

export function getOrdersForUser(userEmail) {
  const normalizedEmail = normalizeOrderEmail(userEmail);
  if (!normalizedEmail) return [];

  return readStoredOrders().filter(
    (order) => normalizeOrderEmail(order.userEmail) === normalizedEmail
  );
}

export function getOrderForUser(userEmail, orderId) {
  const normalizedEmail = normalizeOrderEmail(userEmail);
  if (!normalizedEmail || typeof orderId !== 'string') return null;

  return (
    readStoredOrders().find(
      (order) =>
        order.id === orderId &&
        normalizeOrderEmail(order.userEmail) === normalizedEmail
    ) || null
  );
}

export function recordOrderRequest(orderId, userEmail, requestType) {
  const normalizedEmail = normalizeOrderEmail(userEmail);
  if (!normalizedEmail) {
    throw new Error('A signed-in user email is required to update an order.');
  }
  if (!Object.hasOwn(REQUEST_STATUS_BY_TYPE, requestType)) {
    throw new Error('Choose a supported demo order request.');
  }

  const orders = readStoredOrders();
  const orderIndex = orders.findIndex(
    (order) =>
      order.id === orderId &&
      normalizeOrderEmail(order.userEmail) === normalizedEmail
  );
  if (orderIndex < 0) throw new Error('This order could not be found.');

  const order = orders[orderIndex];
  if (order.status !== 'demo-confirmed' || order.customerRequest) {
    throw new Error('A customer request has already been recorded for this order.');
  }

  const updatedOrder = {
    ...order,
    status: REQUEST_STATUS_BY_TYPE[requestType],
    customerRequest: {
      type: requestType,
      status: 'demo-requested',
      createdAt: new Date().toISOString(),
    },
  };
  orders[orderIndex] = updatedOrder;
  localStorage.setItem(ORDERS_STORAGE_KEY, JSON.stringify(orders));
  return updatedOrder;
}
