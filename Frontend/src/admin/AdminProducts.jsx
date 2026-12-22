import { useEffect, useMemo, useRef, useState } from 'react';
import { Package, Plus, Search, X } from 'lucide-react';
import { CATEGORY_LIST, PRODUCTS } from '../data/categoryData';
import {
  ADMIN_LOW_STOCK_THRESHOLD,
  getDefaultDemoStock,
  loadAdminDemoCatalog,
  saveAdminDemoProduct,
} from './adminDemoData';

function getInitialCatalogState() {
  try {
    return { ...loadAdminDemoCatalog(), error: '' };
  } catch (error) {
    return {
      products: PRODUCTS.map((product) => ({
        ...product,
        demoOnly: false,
        adminOverride: false,
      })),
      inventory: {},
      error:
        error.message ||
        'Admin demo catalogue data could not be loaded from this browser.',
    };
  }
}

function formatCurrency(amount) {
  return `₹${Number(amount || 0).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`;
}

function AdminProductImage({ product }) {
  const [failed, setFailed] = useState(false);

  if (!product.image || failed) {
    return (
      <span className="admin-product-image__fallback" aria-hidden="true">
        <Package size={22} />
      </span>
    );
  }

  return (
    <img
      className="admin-product-image"
      src={product.image}
      alt={product.name}
      loading="lazy"
      onError={() => setFailed(true)}
    />
  );
}

function AdminProducts() {
  const [catalog, setCatalog] = useState(getInitialCatalogState);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [stockFilter, setStockFilter] = useState('all');
  const [form, setForm] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const formSectionRef = useRef(null);
  const addButtonRef = useRef(null);
  const wasFormOpen = useRef(false);

  useEffect(() => {
    if (form) {
      formSectionRef.current?.scrollIntoView({ block: 'start' });
      formSectionRef.current?.querySelector('input')?.focus({
        preventScroll: true,
      });
    } else if (wasFormOpen.current) {
      addButtonRef.current?.focus();
    }
    wasFormOpen.current = Boolean(form);
  }, [form]);

  const rows = useMemo(() => {
    const query = search.trim().toLowerCase();
    return catalog.products.filter((product) => {
      const stock = catalog.inventory[product.id];
      const matchesSearch =
        !query ||
        `${product.name} ${product.categoryLabel} ${product.id}`
          .toLowerCase()
          .includes(query);
      const matchesCategory =
        categoryFilter === 'all' || product.category === categoryFilter;
      const matchesStock =
        stockFilter !== 'low' ||
        (Number.isInteger(stock) && stock <= ADMIN_LOW_STOCK_THRESHOLD);
      return matchesSearch && matchesCategory && matchesStock;
    });
  }, [catalog, search, categoryFilter, stockFilter]);

  const stockValues = Object.values(catalog.inventory);
  const lowStockCount = stockValues.filter(
    (stock) => stock <= ADMIN_LOW_STOCK_THRESHOLD
  ).length;
  const totalDemoStock = stockValues.reduce((total, stock) => total + stock, 0);

  const openNewProductForm = () => {
    setEditingId(null);
    setForm({
      name: '',
      category: CATEGORY_LIST[0].slug,
      pricePerDay: '',
      image: '',
      demoStock: '5',
    });
    setFeedback(null);
  };

  const openEditProductForm = (product) => {
    setEditingId(product.id);
    setForm({
      name: product.name,
      category: product.category,
      pricePerDay: String(product.pricePerDay),
      image: product.image || '',
      demoStock: String(
        catalog.inventory[product.id] ??
          getDefaultDemoStock(
            product.id,
            catalog.products.findIndex((entry) => entry.id === product.id)
          )
      ),
    });
    setFeedback(null);
  };

  const closeForm = () => {
    setForm(null);
    setEditingId(null);
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    setFeedback(null);
    try {
      const result = saveAdminDemoProduct(editingId, {
        ...form,
        pricePerDay: Number(form.pricePerDay),
        demoStock: Number(form.demoStock),
      });
      setCatalog((currentCatalog) => {
        const hasProduct = currentCatalog.products.some(
          (product) => product.id === result.product.id
        );
        return {
          ...currentCatalog,
          products: hasProduct
            ? currentCatalog.products.map((product) =>
                product.id === result.product.id ? result.product : product
              )
            : [...currentCatalog.products, result.product],
          inventory: {
            ...currentCatalog.inventory,
            [result.product.id]: result.stock,
          },
          error: '',
        };
      });
      setFeedback({
        type: 'success',
        message:
          'Saved to this browser’s admin demo only. The customer catalogue is unchanged.',
      });
      closeForm();
    } catch (error) {
      setFeedback({
        type: 'error',
        message: error.message || 'The admin demo product could not be saved.',
      });
    }
  };

  return (
    <section className="admin-page">
      <header className="admin-page-heading admin-products-heading">
        <div>
          <p className="admin-eyebrow">CATALOGUE & INVENTORY · ADMIN DEMO</p>
          <h1>Products & inventory</h1>
          <p>
            Review the canonical catalogue. Changes and stock estimates here
            are local to the admin demo and never update customer listings.
          </p>
        </div>
        <button
          ref={addButtonRef}
          type="button"
          className="admin-button admin-button--primary"
          onClick={form ? closeForm : openNewProductForm}
          aria-expanded={Boolean(form)}
          aria-controls={form ? 'admin-product-form' : undefined}
        >
          {form ? <X size={17} aria-hidden="true" /> : <Plus size={17} aria-hidden="true" />}
          {form ? 'Close form' : 'Add demo product'}
        </button>
      </header>

      <section className="admin-stats admin-product-stats" aria-label="Demo inventory overview">
        <article className="admin-stat-card">
          <span>Catalogue listings</span>
          <strong>{catalog.products.length.toLocaleString('en-IN')}</strong>
          <small>Customer catalogue plus admin-only additions</small>
        </article>
        <article className="admin-stat-card">
          <span>Low demo stock</span>
          <strong>{catalog.error ? '—' : lowStockCount.toLocaleString('en-IN')}</strong>
          <small>At or below {ADMIN_LOW_STOCK_THRESHOLD} sample units</small>
        </article>
        <article className="admin-stat-card">
          <span>Demo stock units</span>
          <strong>{catalog.error ? '—' : totalDemoStock.toLocaleString('en-IN')}</strong>
          <small>Illustrative only; not live availability</small>
        </article>
      </section>

      {catalog.error && (
        <p className="admin-feedback admin-feedback--error" role="alert">
          {catalog.error}
        </p>
      )}
      {feedback && (
        <p
          className={`admin-feedback admin-feedback--${feedback.type}`}
          role={feedback.type === 'error' ? 'alert' : 'status'}
        >
          {feedback.message}
        </p>
      )}

      {form && (
        <section
          ref={formSectionRef}
          className="admin-section admin-product-form-section"
          id="admin-product-form"
          aria-labelledby="admin-product-form-title"
        >
          <div className="admin-section__heading">
            <div>
              <h2 id="admin-product-form-title">
                {editingId ? 'Edit admin demo product' : 'Add admin demo product'}
              </h2>
              <p>
                This browser-local copy does not change the customer-facing
                catalogue or product availability.
              </p>
            </div>
          </div>
          <form className="admin-product-form" onSubmit={handleSubmit}>
            <div className="admin-product-form__fields">
              <label className="admin-field">
                <span>Product name</span>
                <input
                  type="text"
                  name="name"
                  value={form.name}
                  onChange={(event) =>
                    setForm({ ...form, name: event.target.value })
                  }
                  maxLength={100}
                  required
                />
              </label>
              <label className="admin-field">
                <span>Category</span>
                <select
                  name="category"
                  value={form.category}
                  onChange={(event) =>
                    setForm({ ...form, category: event.target.value })
                  }
                  required
                >
                  {CATEGORY_LIST.map((category) => (
                    <option value={category.slug} key={category.slug}>
                      {category.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="admin-field">
                <span>Rental price per day (₹)</span>
                <input
                  type="number"
                  name="pricePerDay"
                  value={form.pricePerDay}
                  onChange={(event) =>
                    setForm({ ...form, pricePerDay: event.target.value })
                  }
                  min="1"
                  max="100000"
                  step="1"
                  required
                />
              </label>
              <label className="admin-field">
                <span>Demo stock units</span>
                <input
                  type="number"
                  name="demoStock"
                  value={form.demoStock}
                  onChange={(event) =>
                    setForm({ ...form, demoStock: event.target.value })
                  }
                  min="0"
                  max="9999"
                  step="1"
                  required
                />
              </label>
              <label className="admin-field admin-product-form__image-field">
                <span>Product image URL (optional)</span>
                <input
                  type="url"
                  name="image"
                  value={form.image}
                  onChange={(event) =>
                    setForm({ ...form, image: event.target.value })
                  }
                  placeholder="https://example.com/image.jpg"
                />
              </label>
            </div>
            <div className="admin-product-form__actions">
              <button type="button" className="admin-button admin-button--secondary" onClick={closeForm}>
                Cancel
              </button>
              <button type="submit" className="admin-button admin-button--primary">
                Save demo product
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="admin-section admin-products-panel" aria-label="Product catalogue and demo stock">
        <div className="admin-order-filters admin-product-filters">
          <label className="admin-search-field">
            <Search size={18} aria-hidden="true" />
            <span className="admin-sr-only">Search products</span>
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search product name or category"
            />
          </label>
          <label className="admin-filter-field">
            <span>Category</span>
            <select
              value={categoryFilter}
              onChange={(event) => setCategoryFilter(event.target.value)}
            >
              <option value="all">All categories</option>
              {CATEGORY_LIST.map((category) => (
                <option value={category.slug} key={category.slug}>
                  {category.name}
                </option>
              ))}
            </select>
          </label>
          <label className="admin-filter-field">
            <span>Stock level</span>
            <select
              value={stockFilter}
              onChange={(event) => setStockFilter(event.target.value)}
            >
              <option value="all">All demo stock</option>
              <option value="low">Low demo stock</option>
            </select>
          </label>
        </div>

        <div className="admin-products-result-count" aria-live="polite">
          Showing {rows.length} of {catalog.products.length} listings
        </div>

        {rows.length > 0 ? (
          <div className="admin-table-scroll">
            <table className="admin-data-table admin-products-table">
              <thead>
                <tr>
                  <th scope="col">Product</th>
                  <th scope="col">Category</th>
                  <th scope="col">Rental price</th>
                  <th scope="col">Demo stock</th>
                  <th scope="col"><span className="admin-sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {rows.map((product) => {
                  const stock = catalog.inventory[product.id];
                  const isLowStock =
                    Number.isInteger(stock) &&
                    stock <= ADMIN_LOW_STOCK_THRESHOLD;
                  return (
                    <tr key={product.id}>
                      <td>
                        <div className="admin-product-identity">
                          <AdminProductImage product={product} />
                          <span>
                            <strong>{product.name}</strong>
                            <small>
                              {product.demoOnly
                                ? 'Admin-only demo product'
                                : product.adminOverride
                                  ? 'Admin demo override · storefront unchanged'
                                  : 'Customer catalogue listing'}
                            </small>
                          </span>
                        </div>
                      </td>
                      <td>{product.categoryLabel}</td>
                      <td>{formatCurrency(product.pricePerDay)} / day</td>
                      <td>
                        {Number.isInteger(stock) ? (
                          <span
                            className={`admin-stock-indicator${isLowStock ? ' is-low' : ''}`}
                          >
                            <strong>{stock}</strong>
                            <span>
                              {isLowStock ? 'Low demo stock' : 'Demo units'}
                            </span>
                          </span>
                        ) : (
                          <span className="admin-table-secondary">
                            Demo stock unavailable
                          </span>
                        )}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="admin-button admin-button--secondary admin-product-edit"
                          onClick={() => openEditProductForm(product)}
                          aria-label={`Edit demo details for ${product.name}`}
                        >
                          Edit
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="admin-empty-state">
            <h2>No matching products</h2>
            <p>Try a different search term, category, or stock filter.</p>
            <button
              type="button"
              className="admin-button admin-button--secondary"
              onClick={() => {
                setSearch('');
                setCategoryFilter('all');
                setStockFilter('all');
              }}
            >
              Clear filters
            </button>
          </div>
        )}
      </section>

      <p className="admin-data-disclosure" role="note">
        Demo inventory is illustrative browser-local data, not physical stock
        or a promise of availability. Admin-only product edits are not used by
        customer browsing, search, cart, pricing, or checkout.
      </p>
    </section>
  );
}

export default AdminProducts;
