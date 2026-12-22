import { PRODUCTS } from '../data/categoryData.js';

function getSearchValues(value) {
  if (typeof value === 'string' || typeof value === 'number') {
    return [String(value)];
  }
  if (Array.isArray(value)) return value.flatMap(getSearchValues);
  if (value && typeof value === 'object') {
    return Object.values(value).flatMap(getSearchValues);
  }
  return [];
}

function getSearchFields(product) {
  return [
    product.name,
    product.category,
    product.categoryLabel,
    ...getSearchValues(product.description),
    ...getSearchValues(product.attributes),
    ...getSearchValues(product.keywords),
    ...getSearchValues(product.searchTerms),
    ...getSearchValues(product.tags),
    ...getSearchValues(product.specifications),
  ].map((value) => value.toLocaleLowerCase());
}

export function getProductSearchScore(product, query) {
  const normalizedQuery = query.trim().toLocaleLowerCase();
  if (!normalizedQuery) return 0;

  const fields = getSearchFields(product);
  const tokens = normalizedQuery.split(/\s+/);
  if (!tokens.every((token) => fields.some((field) => field.includes(token)))) {
    return -1;
  }

  const name = product.name.toLocaleLowerCase();
  let score =
    name === normalizedQuery
      ? 1000
      : name.startsWith(normalizedQuery)
        ? 500
        : name.includes(normalizedQuery)
          ? 300
          : 0;

  for (const token of tokens) {
    if (name.startsWith(token)) score += 40;
    else if (name.includes(token)) score += 25;
    else if (fields.slice(1).some((field) => field.includes(token))) score += 10;
  }

  return score;
}

export function searchProducts(query) {
  if (!query.trim()) return [];

  return PRODUCTS.map((product, index) => ({
    product,
    index,
    score: getProductSearchScore(product, query),
  }))
    .filter((result) => result.score >= 0)
    .sort((a, b) => b.score - a.score || a.index - b.index)
    .map((result) => result.product);
}
