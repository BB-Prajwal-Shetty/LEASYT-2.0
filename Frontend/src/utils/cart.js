export const CART_STORAGE_KEY = 'leasyt_cart';

export const DELIVERY_FEE_STANDARD = 99;
export const FREE_DELIVERY_THRESHOLD = 2000;

export function readCart(fallback = []) {
  try {
    const savedCart = localStorage.getItem(CART_STORAGE_KEY);
    if (!savedCart) return fallback;

    const parsedCart = JSON.parse(savedCart);
    return Array.isArray(parsedCart) ? parsedCart : fallback;
  } catch {
    return fallback;
  }
}

export function writeCart(items) {
  localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(items));
}

export function addCartItem(item) {
  const items = readCart([]);
  const existingIndex = items.findIndex(
    (savedItem) =>
      savedItem.id === item.id && savedItem.startDate === item.startDate
  );

  if (existingIndex >= 0) {
    items[existingIndex] = {
      ...items[existingIndex],
      quantity: items[existingIndex].quantity + item.quantity,
      days: item.days,
    };
  } else {
    items.push(item);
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

export function calculateRentalEndDate(startDateString, days) {
  if (!startDateString) return '';
  const [year, month, day] = startDateString.split('-').map(Number);
  const date = new Date(year, month - 1, day);
  date.setDate(date.getDate() + days);
  return formatRentalDate(
    `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
  );
}
