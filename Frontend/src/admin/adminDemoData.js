import { CATEGORY_LIST, PRODUCTS } from '../data/categoryData.js';

export const ADMIN_DEMO_CATALOG_KEY = 'leasyt_admin_demo_catalog';
export const ADMIN_LOW_STOCK_THRESHOLD = 3;

const CATEGORY_BY_SLUG = new Map(
  CATEGORY_LIST.map((category) => [category.slug, category])
);
const PRODUCT_BY_ID = new Map(PRODUCTS.map((product) => [product.id, product]));

function isRecord(value) {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value));
}

function normalizeProductDetails(product) {
  if (!isRecord(product)) throw new Error('Enter valid product details.');

  const name = typeof product.name === 'string' ? product.name.trim() : '';
  if (!name) throw new Error('Product name is required.');

  const category = CATEGORY_BY_SLUG.get(product.category);
  if (!category) throw new Error('Choose a supported product category.');

  const pricePerDay = Number(product.pricePerDay);
  if (
    !Number.isFinite(pricePerDay) ||
    !Number.isInteger(pricePerDay) ||
    pricePerDay <= 0 ||
    pricePerDay > 100000
  ) {
    throw new Error('Enter a whole rental price between ₹1 and ₹100,000 per day.');
  }

  const image = typeof product.image === 'string' ? product.image.trim() : '';
  if (image) {
    let imageUrl;
    try {
      imageUrl = new URL(image);
    } catch {
      throw new Error('Enter a valid product image URL.');
    }
    if (imageUrl.protocol !== 'https:' && imageUrl.protocol !== 'http:') {
      throw new Error('Product image URLs must use HTTP or HTTPS.');
    }
  }

  return {
    name,
    category: category.slug,
    categoryLabel: category.name,
    pricePerDay,
    image,
  };
}

function readAdminDemoData() {
  const serialized = localStorage.getItem(ADMIN_DEMO_CATALOG_KEY);
  if (!serialized) {
    return {
      additions: [],
      overrides: {},
      inventory: {},
    };
  }

  let parsed;
  try {
    parsed = JSON.parse(serialized);
  } catch {
    throw new Error(
      'Saved admin demo catalogue data is unreadable. Clear the admin demo data before continuing.'
    );
  }

  if (
    !isRecord(parsed) ||
    !Array.isArray(parsed.additions) ||
    !isRecord(parsed.overrides) ||
    !isRecord(parsed.inventory)
  ) {
    throw new Error(
      'Saved admin demo catalogue data has an unsupported format.'
    );
  }

  const additions = parsed.additions.map((product) => {
    if (!isRecord(product) || typeof product.id !== 'string' || !product.id) {
      throw new Error('Saved admin demo product data is invalid.');
    }
    const details = normalizeProductDetails(product);
    if (PRODUCT_BY_ID.has(product.id)) {
      throw new Error('Saved admin demo product IDs conflict with the catalogue.');
    }
    return { id: product.id, ...details };
  });
  const additionIds = new Set(additions.map((product) => product.id));
  if (additionIds.size !== additions.length) {
    throw new Error('Saved admin demo product IDs must be unique.');
  }

  const overrides = {};
  Object.entries(parsed.overrides).forEach(([id, product]) => {
    if (!PRODUCT_BY_ID.has(id)) {
      throw new Error('Saved admin demo product overrides are invalid.');
    }
    overrides[id] = normalizeProductDetails(product);
  });

  const inventory = {};
  Object.entries(parsed.inventory).forEach(([id, stock]) => {
    if (
      (!PRODUCT_BY_ID.has(id) && !additionIds.has(id)) ||
      !Number.isInteger(stock) ||
      stock < 0 ||
      stock > 9999
    ) {
      throw new Error('Saved admin demo inventory data is invalid.');
    }
    inventory[id] = stock;
  });

  return { additions, overrides, inventory };
}

function writeAdminDemoData(data) {
  localStorage.setItem(ADMIN_DEMO_CATALOG_KEY, JSON.stringify(data));
}

export function getDefaultDemoStock(productId, index = 0) {
  const seed = `${productId}:${index}`;
  let hash = 0;
  for (const character of seed) {
    hash = (hash * 31 + character.charCodeAt(0)) >>> 0;
  }
  return (hash % 12) + 1;
}

export function loadAdminDemoCatalog() {
  const demoData = readAdminDemoData();
  const products = PRODUCTS.map((product) => ({
    ...product,
    ...(demoData.overrides[product.id] || {}),
    demoOnly: false,
    adminOverride: Boolean(demoData.overrides[product.id]),
  })).concat(
    demoData.additions.map((product) => ({
      ...product,
      demoOnly: true,
      adminOverride: false,
    }))
  );
  const inventory = Object.fromEntries(
    products.map((product, index) => [
      product.id,
      Object.hasOwn(demoData.inventory, product.id)
        ? demoData.inventory[product.id]
        : getDefaultDemoStock(product.id, index),
    ])
  );

  return { products, inventory };
}

function createDemoProductId(additions) {
  let id;
  do {
    id = `admin-demo-${Date.now().toString(36)}-${Math.random()
      .toString(36)
      .slice(2, 8)}`;
  } while (PRODUCT_BY_ID.has(id) || additions.some((product) => product.id === id));
  return id;
}

export function saveAdminDemoProduct(productId, productInput) {
  const details = normalizeProductDetails(productInput);
  const stock = Number(productInput.demoStock);
  if (!Number.isInteger(stock) || stock < 0 || stock > 9999) {
    throw new Error('Demo stock must be a whole number between 0 and 9999.');
  }

  const demoData = readAdminDemoData();
  let savedId = productId;
  const isCatalogueProduct = PRODUCT_BY_ID.has(productId);

  if (!productId) {
    savedId = createDemoProductId(demoData.additions);
    demoData.additions.push({ id: savedId, ...details });
  } else if (isCatalogueProduct) {
    demoData.overrides[savedId] = details;
  } else {
    const additionIndex = demoData.additions.findIndex(
      (product) => product.id === savedId
    );
    if (additionIndex < 0) {
      throw new Error('This admin demo product could not be found.');
    }
    demoData.additions[additionIndex] = { id: savedId, ...details };
  }

  demoData.inventory[savedId] = stock;
  writeAdminDemoData(demoData);

  return {
    product: {
      id: savedId,
      ...details,
      demoOnly: !isCatalogueProduct,
      adminOverride: isCatalogueProduct,
    },
    stock,
  };
}
