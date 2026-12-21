export const ORDERS_STORAGE_KEY = 'leasyt_orders';

export function normalizeOrderEmail(email) {
  return typeof email === 'string' ? email.trim().toLowerCase() : '';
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
          Number.isFinite(item.days) &&
          Number.isFinite(item.quantity)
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
