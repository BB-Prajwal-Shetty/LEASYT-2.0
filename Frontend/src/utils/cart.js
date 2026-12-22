export const CART_STORAGE_KEY = 'leasyt_cart';
export const CART_CHANGE_EVENT = 'leasyt-cart-change';

export const DELIVERY_FEE_STANDARD = 99;
export const FREE_DELIVERY_THRESHOLD = 2000;
export const MAX_RENTAL_DAYS = 30;
export const MAX_RENTAL_QUANTITY = 10;

function isValidDateInput(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return false;
  }
  const timestamp = Date.parse(`${value}T00:00:00.000Z`);
  return (
    Number.isFinite(timestamp) &&
    new Date(timestamp).toISOString().slice(0, 10) === value
  );
}

export function getRentalItemError(item, today = toDateInputValue(new Date())) {
  if (!item || typeof item !== 'object') return 'This cart entry is invalid.';
  if (!item.id || !item.name) return 'This listing is missing product details.';
  if (!Number.isFinite(item.dailyPrice) || item.dailyPrice <= 0) {
    return 'This listing has an invalid daily rental price.';
  }
  if (!Number.isFinite(item.deposit) || item.deposit < 0) {
    return 'This listing has an invalid sample deposit.';
  }
  if (!Number.isInteger(item.quantity) || item.quantity < 1 || item.quantity > MAX_RENTAL_QUANTITY) {
    return `Choose a quantity between 1 and ${MAX_RENTAL_QUANTITY}.`;
  }
  if (!Number.isInteger(item.days) || item.days < 1 || item.days > MAX_RENTAL_DAYS) {
    return `Choose a rental duration between 1 and ${MAX_RENTAL_DAYS} days.`;
  }
  if (!isValidDateInput(item.startDate)) {
    return 'Choose a valid rental start date.';
  }
  if (item.startDate < today) {
    return 'Rental start dates cannot be in the past.';
  }
  return '';
}

function createCartEntryId() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `cart-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export function readCart(fallback = []) {
  try {
    const savedCart = localStorage.getItem(CART_STORAGE_KEY);
    if (!savedCart) return fallback;

    const parsedCart = JSON.parse(savedCart);
    if (!Array.isArray(parsedCart)) return fallback;

    const usedIds = new Set();
    return parsedCart
      .filter((item) => item && typeof item === 'object' && !Array.isArray(item))
      .map((item) => {
        let cartEntryId = item.cartEntryId;
        if (typeof cartEntryId !== 'string' || !cartEntryId || usedIds.has(cartEntryId)) {
          cartEntryId = createCartEntryId();
        }
        usedIds.add(cartEntryId);
        return { ...item, cartEntryId };
      });
  } catch {
    return fallback;
  }
}

export function writeCart(items) {
  localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(items));
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(CART_CHANGE_EVENT));
  }
}

export function addCartItem(item) {
  const items = readCart([]);
  const existingIndex = items.findIndex(
    (savedItem) =>
      savedItem.id === item.id &&
      savedItem.startDate === item.startDate &&
      savedItem.days === item.days
  );

  if (existingIndex >= 0) {
    const nextQuantity =
      items[existingIndex].quantity + item.quantity;
    if (nextQuantity > MAX_RENTAL_QUANTITY) {
      throw new Error(
        `You can add up to ${MAX_RENTAL_QUANTITY} units of this listing for the same rental dates.`
      );
    }
    items[existingIndex] = {
      ...items[existingIndex],
      quantity: nextQuantity,
      days: item.days,
    };
  } else {
    items.push({ ...item, cartEntryId: createCartEntryId() });
  }

  writeCart(items);
  return items;
}

export function calculateItemRental(item) {
  return item.dailyPrice * item.days * item.quantity;
}

export function calculateItemDeposit(item) {
  return item.deposit * item.quantity;
}

export function calculateCouponDiscount(rentalSubtotal, coupon) {
  if (!coupon || rentalSubtotal <= 0) return 0;
  if (coupon.type === 'percent') {
    return Math.round((rentalSubtotal * coupon.value) / 100);
  }
  return Math.min(coupon.value, rentalSubtotal);
}

export function calculateCartTotals(cartItems, discountAmount = 0) {
  const rentalSubtotal = cartItems.reduce(
    (sum, item) => sum + calculateItemRental(item),
    0
  );
  const totalSecurityDeposit = cartItems.reduce(
    (sum, item) => sum + calculateItemDeposit(item),
    0
  );
  const totalItemCount = cartItems.reduce(
    (sum, item) => sum + item.quantity,
    0
  );
  const discountedRentalSubtotal = Math.max(
    0,
    rentalSubtotal - discountAmount
  );
  const deliveryFee =
    cartItems.length === 0
      ? 0
      : rentalSubtotal >= FREE_DELIVERY_THRESHOLD
        ? 0
        : DELIVERY_FEE_STANDARD;

  return {
    rentalSubtotal,
    totalSecurityDeposit,
    totalItemCount,
    discountedRentalSubtotal,
    deliveryFee,
    estimatedTotalPayable:
      discountedRentalSubtotal + deliveryFee + totalSecurityDeposit,
  };
}

export function formatRentalDate(dateString) {
  if (!dateString) return '';
  const [year, month, day] = dateString.split('-').map(Number);
  const date = new Date(year, month - 1, day);
  return date.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

export function toDateInputValue(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

export function addRentalDays(startDateString, days) {
  if (!startDateString || !Number.isFinite(days)) return '';
  const [year, month, day] = startDateString.split('-').map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  date.setUTCDate(date.getUTCDate() + Math.max(0, Math.floor(days) - 1));
  return `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, '0')}-${String(date.getUTCDate()).padStart(2, '0')}`;
}

export function calculateRentalDuration(startDateString, endDateString) {
  if (!startDateString || !endDateString) return 1;
  const [startYear, startMonth, startDay] = startDateString.split('-').map(Number);
  const [endYear, endMonth, endDay] = endDateString.split('-').map(Number);
  const start = Date.UTC(startYear, startMonth - 1, startDay);
  const end = Date.UTC(endYear, endMonth - 1, endDay);
  return Math.max(1, Math.floor((end - start) / 86400000) + 1);
}

export function calculateRentalEndDate(startDateString, days) {
  return formatRentalDate(addRentalDays(startDateString, days));
}
