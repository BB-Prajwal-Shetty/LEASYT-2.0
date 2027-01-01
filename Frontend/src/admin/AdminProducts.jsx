import { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Package, Plus, Search, X } from 'lucide-react';
import { apiRequest } from '../services/api';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAdminSession } from './AdminSessionContext';

const ADMIN_LOW_STOCK_THRESHOLD = 3;
const PAGE_SIZE = 20;

function parseMoney(value) {
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value : 0;
  }
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : 0;
  }
  return 0;
}

function formatCurrency(amount) {
  return `₹${parseMoney(amount).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`;
}

function slugify(value) {
  return String(value || '')
    .toLowerCase()
    .replace(/['’]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

function getPrimaryImage(product) {
  const images = Array.isArray(product?.images) ? product.images : [];
  const valid = images.filter(
    (img) => img && typeof img.image_url === 'string' && img.image_url.trim()
  );
  if (!valid.length) return null;
  return valid.find((img) => img.is_primary) || valid[0];
}

function getInventorySummary(product) {
  const records = Array.isArray(product?.inventory_records)
    ? product.inventory_records
    : [];
  if (records.length === 0) {
    return {
      hasRecord: false,
      primaryRecord: null,
      total: 0,
      reserved: 0,
      available: 0,
    };
  }
  const primaryRecord = records[0];
  return {
    hasRecord: true,
    primaryRecord,
    total: records.reduce((sum, rec) => sum + Number(rec.total_quantity || 0), 0),
    reserved: records.reduce(
      (sum, rec) => sum + Number(rec.reserved_quantity || 0),
      0
    ),
    available: records.reduce(
      (sum, rec) => sum + Number(rec.available_quantity || 0),
      0
    ),
  };
}

function AdminProductImage({ product }) {
  const primary = getPrimaryImage(product);
  const imageUrl = primary?.image_url?.trim() || '';
  const [failedUrl, setFailedUrl] = useState(null);

  if (!imageUrl || failedUrl === imageUrl) {
    return (
      <span className="admin-product-image__fallback" aria-hidden="true">
        <Package size={22} />
      </span>
    );
  }

  return (
    <img
      className="admin-product-image"
      src={imageUrl}
      alt={primary?.alt_text || product.name}
      loading="lazy"
      onError={() => setFailedUrl(imageUrl)}
    />
  );
}

function AdminProducts() {
  const { admin, token, logout } = useAdminSession();
  const navigate = useNavigate();
  const location = useLocation();

  const isSuperAdmin = Boolean(admin?.roles?.includes('super_admin'));

  const [products, setProducts] = useState([]);
  const [totalProducts, setTotalProducts] = useState(0);
  const [categories, setCategories] = useState([]);
  const [warehouses, setWarehouses] = useState([]);
  const [currentPage, setCurrentPage] = useState(1);

  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [retryCount, setRetryCount] = useState(0);

  const [searchInput, setSearchInput] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [activeFilter, setActiveFilter] = useState('all');
  const [stockFilter, setStockFilter] = useState('all');

  const [form, setForm] = useState(null);
  const [editingProduct, setEditingProduct] = useState(null);
  const [slugTouched, setSlugTouched] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [togglingId, setTogglingId] = useState('');
  const [feedback, setFeedback] = useState(null);

  const isMountedRef = useRef(true);
  const controllersRef = useRef(new Set());
  const formSectionRef = useRef(null);
  const addButtonRef = useRef(null);
  const wasFormOpen = useRef(false);

  useEffect(() => {
    isMountedRef.current = true;
    const controllers = controllersRef.current;
    return () => {
      isMountedRef.current = false;
      controllers.forEach((controller) => controller.abort());
      controllers.clear();
    };
  }, []);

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

  // Load categories and known warehouses from backend.
  useEffect(() => {
    if (!token) {
      return undefined;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    let isActive = true;

    async function loadReferenceData() {
      const [categoriesResult, inventoryResult] = await Promise.allSettled([
        apiRequest('/categories', { signal: controller.signal }),
        apiRequest('/admin/inventory?skip=0&limit=100', {
          token,
          signal: controller.signal,
        }),
      ]);

      if (!isActive || !isMountedRef.current || controller.signal.aborted) {
        return;
      }

      if (
        categoriesResult.status === 'fulfilled' &&
        Array.isArray(categoriesResult.value)
      ) {
        setCategories(categoriesResult.value);
      }

      if (
        inventoryResult.status === 'fulfilled' &&
        Array.isArray(inventoryResult.value?.items)
      ) {
        const warehouseMap = new Map();
        inventoryResult.value.items.forEach((item) => {
          if (item?.warehouse?.id && !warehouseMap.has(item.warehouse.id)) {
            warehouseMap.set(item.warehouse.id, item.warehouse);
          }
        });
        setWarehouses(Array.from(warehouseMap.values()));
      }
    }

    loadReferenceData();

    return () => {
      isActive = false;
      controller.abort();
      controllersRef.current.delete(controller);
    };
  }, [token, retryCount]);

  // Load paginated admin products from backend.
  useEffect(() => {
    if (!token) {
      return undefined;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    let isActive = true;

    async function loadProducts() {
      setIsLoading(true);
      setLoadError('');

      const buildQuery = (skipValue, limitValue) => {
        const params = new URLSearchParams({
          skip: String(skipValue),
          limit: String(limitValue),
        });
        if (appliedSearch) {
          params.set('search', appliedSearch);
        }
        if (categoryFilter !== 'all') {
          params.set('category_id', categoryFilter);
        }
        if (activeFilter === 'active') {
          params.set('is_active', 'true');
        } else if (activeFilter === 'inactive') {
          params.set('is_active', 'false');
        }
        return params.toString();
      };

      try {
        let items = [];
        let total = 0;

        if (stockFilter === 'low') {
          const firstData = await apiRequest(
            `/admin/products?${buildQuery(0, 100)}`,
            { token, signal: controller.signal }
          );

          if (!isActive || !isMountedRef.current || controller.signal.aborted) {
            return;
          }

          items = Array.isArray(firstData?.items) ? firstData.items : [];
          total =
            typeof firstData?.total === 'number' ? firstData.total : items.length;

          if (total > items.length && items.length > 0) {
            const offsets = [];
            for (let offset = items.length; offset < total; offset += 100) {
              offsets.push(offset);
            }
            const remaining = await Promise.all(
              offsets.map((offset) =>
                apiRequest(`/admin/products?${buildQuery(offset, 100)}`, {
                  token,
                  signal: controller.signal,
                })
              )
            );
            if (!isActive || !isMountedRef.current || controller.signal.aborted) {
              return;
            }
            remaining.forEach((page) => {
              if (Array.isArray(page?.items)) {
                items.push(...page.items);
              }
            });
          }
        } else {
          const skip = (currentPage - 1) * PAGE_SIZE;
          const data = await apiRequest(
            `/admin/products?${buildQuery(skip, PAGE_SIZE)}`,
            { token, signal: controller.signal }
          );

          if (!isActive || !isMountedRef.current || controller.signal.aborted) {
            return;
          }

          items = Array.isArray(data?.items) ? data.items : [];
          total = typeof data?.total === 'number' ? data.total : items.length;
        }

        setProducts(items);
        setTotalProducts(total);

        setCategories((prev) => {
          const map = new Map(prev.map((cat) => [cat.id, cat]));
          items.forEach((prod) => {
            if (prod?.category?.id && !map.has(prod.category.id)) {
              map.set(prod.category.id, prod.category);
            }
          });
          return Array.from(map.values());
        });

        setWarehouses((prev) => {
          const map = new Map(prev.map((wh) => [wh.id, wh]));
          items.forEach((prod) => {
            (prod.inventory_records || []).forEach((rec) => {
              if (rec?.warehouse?.id && !map.has(rec.warehouse.id)) {
                map.set(rec.warehouse.id, rec.warehouse);
              }
            });
          });
          return Array.from(map.values());
        });
      } catch (err) {
        if (
          !isActive ||
          !isMountedRef.current ||
          controller.signal.aborted ||
          err?.name === 'AbortError'
        ) {
          return;
        }

        if (
          err?.status === 401 ||
          (err?.status === 403 && /inactive/i.test(err?.message || ''))
        ) {
          logout();
          navigate('/admin/login', {
            replace: true,
            state: { from: location, sessionExpired: true },
          });
          return;
        }

        setProducts([]);
        setTotalProducts(0);
        setLoadError(
          err instanceof Error && err.message
            ? err.message
            : 'Unable to load products right now.'
        );
      } finally {
        controllersRef.current.delete(controller);
        if (isActive && isMountedRef.current && !controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    loadProducts();

    return () => {
      isActive = false;
      controller.abort();
      controllersRef.current.delete(controller);
    };
  }, [
    token,
    currentPage,
    appliedSearch,
    categoryFilter,
    activeFilter,
    stockFilter,
    retryCount,
    logout,
    navigate,
    location,
  ]);

  const rows = useMemo(() => {
    if (stockFilter !== 'low') {
      return products;
    }
    return products.filter((product) => {
      const summary = getInventorySummary(product);
      return (
        summary.hasRecord && summary.available <= ADMIN_LOW_STOCK_THRESHOLD
      );
    });
  }, [products, stockFilter]);

  const pageSummaries = useMemo(
    () => products.map((product) => getInventorySummary(product)),
    [products]
  );

  const lowStockCount = pageSummaries.filter(
    (summary) =>
      summary.hasRecord && summary.available <= ADMIN_LOW_STOCK_THRESHOLD
  ).length;
  const loadedAvailableUnits = pageSummaries.reduce(
    (sum, summary) => sum + summary.available,
    0
  );

  const totalPages =
    stockFilter === 'low'
      ? 1
      : Math.max(1, Math.ceil(totalProducts / PAGE_SIZE));

  const openNewProductForm = () => {
    setEditingProduct(null);
    setSlugTouched(false);
    setForm({
      name: '',
      slug: '',
      sku: '',
      category_id: categories[0]?.id || '',
      daily_rental_price: '',
      security_deposit: '0.00',
      description: '',
      image_url: '',
      is_active: true,
      is_featured: false,
      warehouse_id: warehouses[0]?.id || '',
      total_quantity: '5',
    });
    setFeedback(null);
  };

  const openEditProductForm = (product) => {
    const primaryImage = getPrimaryImage(product);
    const invSummary = getInventorySummary(product);
    setEditingProduct(product);
    setSlugTouched(true);
    setForm({
      name: product.name || '',
      slug: product.slug || '',
      sku: product.sku || '',
      category_id: product.category?.id || categories[0]?.id || '',
      daily_rental_price: String(product.daily_rental_price ?? ''),
      security_deposit: String(product.security_deposit ?? '0.00'),
      description: product.description || '',
      image_url: primaryImage?.image_url || '',
      is_active: Boolean(product.is_active),
      is_featured: Boolean(product.is_featured),
      warehouse_id:
        invSummary.primaryRecord?.warehouse?.id || warehouses[0]?.id || '',
      total_quantity: invSummary.hasRecord
        ? String(invSummary.primaryRecord.total_quantity)
        : '',
    });
    setFeedback(null);
  };

  const closeForm = () => {
    setForm(null);
    setEditingProduct(null);
    setSlugTouched(false);
  };

  const handleSearchSubmit = (event) => {
    event.preventDefault();
    setAppliedSearch(searchInput.trim());
    setCurrentPage(1);
  };

  const handleToggleProductStatus = async (product) => {
    if (!isSuperAdmin || togglingId || !token) {
      return;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    setTogglingId(product.id);
    setFeedback(null);

    try {
      const updated = await apiRequest(
        `/admin/products/${encodeURIComponent(product.id)}/status`,
        {
          method: 'PATCH',
          token,
          signal: controller.signal,
          body: { is_active: !product.is_active },
        }
      );

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      setProducts((current) =>
        current.map((entry) => (entry.id === updated.id ? updated : entry))
      );
      setFeedback({
        type: 'success',
        message: `${updated.name} marked as ${
          updated.is_active ? 'active' : 'inactive'
        }.`,
      });
    } catch (error) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        error?.name === 'AbortError'
      ) {
        return;
      }
      if (
        error?.status === 401 ||
        (error?.status === 403 && /inactive/i.test(error?.message || ''))
      ) {
        logout();
        navigate('/admin/login', {
          replace: true,
          state: { from: location, sessionExpired: true },
        });
        return;
      }
      setFeedback({
        type: 'error',
        message:
          error instanceof Error && error.message
            ? error.message
            : 'Unable to update product status.',
      });
    } finally {
      controllersRef.current.delete(controller);
      if (isMountedRef.current) {
        setTogglingId('');
      }
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isSaving || !form || !token) {
      return;
    }

    setFeedback(null);

    const trimmedTotalQty = String(form.total_quantity ?? '').trim();
    const hasQtyInput = trimmedTotalQty !== '';
    const parsedQty = hasQtyInput ? Number(trimmedTotalQty) : null;
    if (hasQtyInput && (!Number.isInteger(parsedQty) || parsedQty < 0)) {
      setFeedback({
        type: 'error',
        message: 'Inventory quantity must be a whole number (0 or greater).',
      });
      return;
    }

    const controller = new AbortController();
    controllersRef.current.add(controller);
    setIsSaving(true);

    try {
      let savedProduct = editingProduct;

      if (isSuperAdmin) {
        const dailyPriceNum = Number(form.daily_rental_price);
        const depositNum = Number(form.security_deposit || 0);
        if (!Number.isFinite(dailyPriceNum) || dailyPriceNum < 0) {
          throw new Error('Enter a valid non-negative daily rental price.');
        }
        if (!Number.isFinite(depositNum) || depositNum < 0) {
          throw new Error('Enter a valid non-negative security deposit.');
        }

        const trimmedImageUrl = form.image_url.trim();
        const trimmedName = form.name.trim();
        const trimmedSlug = form.slug.trim().toLowerCase();
        const trimmedSku = form.sku.trim().toUpperCase();
        const trimmedDesc = form.description.trim();

        if (!editingProduct) {
          const createPayload = {
            category_id: form.category_id,
            name: trimmedName,
            slug: trimmedSlug,
            sku: trimmedSku,
            description: trimmedDesc || null,
            daily_rental_price: dailyPriceNum.toFixed(2),
            security_deposit: depositNum.toFixed(2),
            is_active: Boolean(form.is_active),
            is_featured: Boolean(form.is_featured),
            images: trimmedImageUrl
              ? [
                  {
                    image_url: trimmedImageUrl,
                    alt_text: trimmedName,
                    display_order: 0,
                    is_primary: true,
                  },
                ]
              : [],
            attributes: [],
          };

          savedProduct = await apiRequest('/admin/products', {
            method: 'POST',
            token,
            signal: controller.signal,
            body: createPayload,
          });
        } else {
          const updatePayload = {
            category_id: form.category_id,
            name: trimmedName,
            slug: trimmedSlug,
            sku: trimmedSku,
            description: trimmedDesc || null,
            daily_rental_price: dailyPriceNum.toFixed(2),
            security_deposit: depositNum.toFixed(2),
            is_active: Boolean(form.is_active),
            is_featured: Boolean(form.is_featured),
          };

          const existingPrimary = getPrimaryImage(editingProduct);
          const existingPrimaryUrl = existingPrimary?.image_url?.trim() || '';
          if (trimmedImageUrl !== existingPrimaryUrl) {
            const existingImages = Array.isArray(editingProduct.images)
              ? editingProduct.images
              : [];
            if (!trimmedImageUrl) {
              updatePayload.images = existingImages
                .filter((img) => img.image_url?.trim() !== existingPrimaryUrl)
                .map((img, index) => ({
                  image_url: img.image_url.trim(),
                  alt_text: img.alt_text || null,
                  display_order: img.display_order ?? index,
                  is_primary: index === 0,
                }));
            } else if (existingImages.length > 0 && existingPrimary) {
              updatePayload.images = existingImages.map((img) =>
                img.id === existingPrimary.id
                  ? {
                      image_url: trimmedImageUrl,
                      alt_text: img.alt_text || trimmedName,
                      display_order: img.display_order ?? 0,
                      is_primary: true,
                    }
                  : {
                      image_url: img.image_url.trim(),
                      alt_text: img.alt_text || null,
                      display_order: img.display_order ?? 0,
                      is_primary: Boolean(img.is_primary),
                    }
              );
            } else {
              updatePayload.images = [
                {
                  image_url: trimmedImageUrl,
                  alt_text: trimmedName,
                  display_order: 0,
                  is_primary: true,
                },
              ];
            }
          }

          savedProduct = await apiRequest(
            `/admin/products/${encodeURIComponent(editingProduct.id)}`,
            {
              method: 'PATCH',
              token,
              signal: controller.signal,
              body: updatePayload,
            }
          );
        }
      }

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      let inventoryWarning = '';
      if (hasQtyInput && savedProduct?.id) {
        const invSummary = getInventorySummary(
          editingProduct || savedProduct
        );
        try {
          if (invSummary.hasRecord && invSummary.primaryRecord?.id) {
            if (parsedQty !== invSummary.primaryRecord.total_quantity) {
              await apiRequest(
                `/admin/inventory/${encodeURIComponent(
                  invSummary.primaryRecord.id
                )}`,
                {
                  method: 'PATCH',
                  token,
                  signal: controller.signal,
                  body: { total_quantity: parsedQty },
                }
              );
            }
          } else if (form.warehouse_id) {
            await apiRequest('/admin/inventory', {
              method: 'POST',
              token,
              signal: controller.signal,
              body: {
                product_id: savedProduct.id,
                warehouse_id: form.warehouse_id,
                total_quantity: parsedQty,
              },
            });
          } else {
            inventoryWarning =
              ' Product saved, but no warehouse was found to create an inventory record.';
          }
        } catch (invErr) {
          if (
            invErr?.status === 401 ||
            (invErr?.status === 403 && /inactive/i.test(invErr?.message || ''))
          ) {
            throw invErr;
          }
          inventoryWarning = ` Product saved, but inventory update failed: ${
            invErr?.message || 'unknown error'
          }`;
        }
      }

      if (!isMountedRef.current || controller.signal.aborted) {
        return;
      }

      setFeedback({
        type: inventoryWarning ? 'error' : 'success',
        message: `${
          editingProduct ? 'Updated' : 'Created'
        } "${savedProduct.name}" in the backend.${inventoryWarning}`,
      });
      closeForm();
      setRetryCount((count) => count + 1);
    } catch (error) {
      if (
        !isMountedRef.current ||
        controller.signal.aborted ||
        error?.name === 'AbortError'
      ) {
        return;
      }

      if (
        error?.status === 401 ||
        (error?.status === 403 && /inactive/i.test(error?.message || ''))
      ) {
        logout();
        navigate('/admin/login', {
          replace: true,
          state: { from: location, sessionExpired: true },
        });
        return;
      }

      setFeedback({
        type: 'error',
        message:
          error instanceof Error && error.message
            ? error.message
            : 'The product could not be saved.',
      });
    } finally {
      controllersRef.current.delete(controller);
      if (isMountedRef.current) {
        setIsSaving(false);
      }
    }
  };

  return (
    <section className="admin-page">
      <header className="admin-page-heading admin-products-heading">
        <div>
          <p className="admin-eyebrow">CATALOGUE & INVENTORY · LIVE BACKEND</p>
          <h1>Products & inventory</h1>
          <p>
            Manage live rental products, status flags, and warehouse stock
            quantities.
          </p>
        </div>
        {isSuperAdmin && (
          <button
            ref={addButtonRef}
            type="button"
            className="admin-button admin-button--primary"
            onClick={form ? closeForm : openNewProductForm}
            aria-expanded={Boolean(form)}
            aria-controls={form ? 'admin-product-form' : undefined}
          >
            {form ? (
              <X size={17} aria-hidden="true" />
            ) : (
              <Plus size={17} aria-hidden="true" />
            )}
            {form ? 'Close form' : 'Add product'}
          </button>
        )}
      </header>

      <section
        className="admin-stats admin-product-stats"
        aria-label="Catalogue overview"
      >
        <article className="admin-stat-card">
          <span>Matching products</span>
          <strong>{totalProducts.toLocaleString('en-IN')}</strong>
          <small>Returned by backend filters</small>
        </article>
        <article className="admin-stat-card">
          <span>Low stock (loaded)</span>
          <strong>{isLoading ? '—' : lowStockCount.toLocaleString('en-IN')}</strong>
          <small>Available at or below {ADMIN_LOW_STOCK_THRESHOLD} units</small>
        </article>
        <article className="admin-stat-card">
          <span>Available units (loaded)</span>
          <strong>
            {isLoading ? '—' : loadedAvailableUnits.toLocaleString('en-IN')}
          </strong>
          <small>Total minus reserved on loaded items</small>
        </article>
      </section>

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
                {editingProduct
                  ? isSuperAdmin
                    ? 'Edit product & inventory'
                    : 'Update warehouse inventory'
                  : 'Create new product'}
              </h2>
              <p>
                {isSuperAdmin
                  ? 'Changes are saved directly to the backend catalogue and inventory.'
                  : 'Your warehouse_ops role allows updating inventory quantities.'}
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
                  onChange={(event) => {
                    const nextName = event.target.value;
                    setForm((prev) => ({
                      ...prev,
                      name: nextName,
                      slug:
                        !editingProduct && !slugTouched
                          ? slugify(nextName)
                          : prev.slug,
                    }));
                  }}
                  maxLength={200}
                  disabled={!isSuperAdmin || isSaving}
                  required
                />
              </label>
              <label className="admin-field">
                <span>Slug</span>
                <input
                  type="text"
                  name="slug"
                  value={form.slug}
                  onChange={(event) => {
                    setSlugTouched(true);
                    setForm({ ...form, slug: event.target.value });
                  }}
                  maxLength={220}
                  disabled={!isSuperAdmin || isSaving}
                  required
                />
              </label>
              <label className="admin-field">
                <span>SKU</span>
                <input
                  type="text"
                  name="sku"
                  value={form.sku}
                  onChange={(event) =>
                    setForm({ ...form, sku: event.target.value })
                  }
                  maxLength={64}
                  disabled={!isSuperAdmin || isSaving}
                  required
                />
              </label>
              <label className="admin-field">
                <span>Category</span>
                <select
                  name="category_id"
                  value={form.category_id}
                  onChange={(event) =>
                    setForm({ ...form, category_id: event.target.value })
                  }
                  disabled={!isSuperAdmin || isSaving}
                  required
                >
                  {categories.map((category) => (
                    <option value={category.id} key={category.id}>
                      {category.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="admin-field">
                <span>Daily rental price (₹)</span>
                <input
                  type="number"
                  name="daily_rental_price"
                  value={form.daily_rental_price}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      daily_rental_price: event.target.value,
                    })
                  }
                  min="0"
                  step="0.01"
                  disabled={!isSuperAdmin || isSaving}
                  required
                />
              </label>
              <label className="admin-field">
                <span>Security deposit (₹)</span>
                <input
                  type="number"
                  name="security_deposit"
                  value={form.security_deposit}
                  onChange={(event) =>
                    setForm({ ...form, security_deposit: event.target.value })
                  }
                  min="0"
                  step="0.01"
                  disabled={!isSuperAdmin || isSaving}
                  required
                />
              </label>
              <label className="admin-field">
                <span>Total stock quantity</span>
                <input
                  type="number"
                  name="total_quantity"
                  value={form.total_quantity}
                  onChange={(event) =>
                    setForm({ ...form, total_quantity: event.target.value })
                  }
                  min="0"
                  step="1"
                  disabled={isSaving}
                />
              </label>
              {warehouses.length > 0 && (
                <label className="admin-field">
                  <span>Warehouse</span>
                  <select
                    name="warehouse_id"
                    value={form.warehouse_id}
                    onChange={(event) =>
                      setForm({ ...form, warehouse_id: event.target.value })
                    }
                    disabled={
                      isSaving ||
                      Boolean(
                        editingProduct &&
                          getInventorySummary(editingProduct).hasRecord
                      )
                    }
                  >
                    {warehouses.map((wh) => (
                      <option value={wh.id} key={wh.id}>
                        {wh.name || wh.code || wh.id}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <label className="admin-field admin-product-form__image-field">
                <span>Primary image URL (optional)</span>
                <input
                  type="url"
                  name="image_url"
                  value={form.image_url}
                  onChange={(event) =>
                    setForm({ ...form, image_url: event.target.value })
                  }
                  placeholder="https://example.com/image.jpg"
                  disabled={!isSuperAdmin || isSaving}
                />
              </label>
              <label className="admin-field admin-product-form__image-field">
                <span>Description (optional)</span>
                <input
                  type="text"
                  name="description"
                  value={form.description}
                  onChange={(event) =>
                    setForm({ ...form, description: event.target.value })
                  }
                  disabled={!isSuperAdmin || isSaving}
                />
              </label>
              {isSuperAdmin && (
                <div
                  className="admin-settings-toggles admin-product-form__image-field"
                >
                  <label className="admin-toggle-option">
                    <input
                      type="checkbox"
                      checked={form.is_active}
                      onChange={(event) =>
                        setForm({ ...form, is_active: event.target.checked })
                      }
                      disabled={isSaving}
                    />
                    <span>Active in storefront</span>
                  </label>
                  <label className="admin-toggle-option">
                    <input
                      type="checkbox"
                      checked={form.is_featured}
                      onChange={(event) =>
                        setForm({ ...form, is_featured: event.target.checked })
                      }
                      disabled={isSaving}
                    />
                    <span>Featured product</span>
                  </label>
                </div>
              )}
            </div>
            <div className="admin-product-form__actions">
              <button
                type="button"
                className="admin-button admin-button--secondary"
                onClick={closeForm}
                disabled={isSaving}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="admin-button admin-button--primary"
                disabled={isSaving}
              >
                {isSaving ? 'Saving...' : 'Save'}
              </button>
            </div>
          </form>
        </section>
      )}

      <section
        className="admin-section admin-products-panel"
        aria-label="Product catalogue and inventory"
      >
        <form
          className="admin-order-filters admin-product-filters"
          onSubmit={handleSearchSubmit}
        >
          <label className="admin-search-field">
            <Search size={18} aria-hidden="true" />
            <span className="admin-sr-only">Search products</span>
            <input
              type="search"
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="Search name, SKU, or description"
            />
          </label>
          <button
            type="submit"
            className="admin-button admin-button--secondary"
            style={{ minHeight: '43px' }}
          >
            Search
          </button>
          <label className="admin-filter-field">
            <span>Category</span>
            <select
              value={categoryFilter}
              onChange={(event) => {
                setCategoryFilter(event.target.value);
                setCurrentPage(1);
              }}
            >
              <option value="all">All categories</option>
              {categories.map((category) => (
                <option value={category.id} key={category.id}>
                  {category.name}
                </option>
              ))}
            </select>
          </label>
          <label className="admin-filter-field">
            <span>Status</span>
            <select
              value={activeFilter}
              onChange={(event) => {
                setActiveFilter(event.target.value);
                setCurrentPage(1);
              }}
            >
              <option value="all">All statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </select>
          </label>
          <label className="admin-filter-field">
            <span>Stock level</span>
            <select
              value={stockFilter}
              onChange={(event) => {
                setStockFilter(event.target.value);
                setCurrentPage(1);
              }}
            >
              <option value="all">All stock</option>
              <option value="low">Low stock</option>
            </select>
          </label>
        </form>

        <div className="admin-products-result-count" aria-live="polite">
          Showing {rows.length} of {totalProducts} products
        </div>

        {isLoading ? (
          <div className="admin-empty-state" role="status" aria-live="polite">
            <h2>Loading products...</h2>
            <p>Fetching products and inventory from the backend.</p>
          </div>
        ) : loadError ? (
          <div className="admin-empty-state" role="alert">
            <h2>Unable to load products</h2>
            <p>{loadError}</p>
            <button
              type="button"
              className="admin-button admin-button--secondary"
              onClick={() => setRetryCount((count) => count + 1)}
            >
              Retry
            </button>
          </div>
        ) : rows.length > 0 ? (
          <>
            <div className="admin-table-scroll">
              <table className="admin-data-table admin-products-table">
                <thead>
                  <tr>
                    <th scope="col">Product</th>
                    <th scope="col">Category</th>
                    <th scope="col">Rental price</th>
                    <th scope="col">Inventory</th>
                    <th scope="col">Status</th>
                    <th scope="col">
                      <span className="admin-sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((product) => {
                    const invSummary = getInventorySummary(product);
                    const isLowStock =
                      invSummary.hasRecord &&
                      invSummary.available <= ADMIN_LOW_STOCK_THRESHOLD;

                    return (
                      <tr key={product.id}>
                        <td>
                          <div className="admin-product-identity">
                            <AdminProductImage product={product} />
                            <span>
                              <strong>{product.name}</strong>
                              <small>SKU: {product.sku}</small>
                            </span>
                          </div>
                        </td>
                        <td>{product.category?.name || '—'}</td>
                        <td>
                          {formatCurrency(product.daily_rental_price)} / day
                          <small className="admin-table-secondary">
                            Deposit: {formatCurrency(product.security_deposit)}
                          </small>
                        </td>
                        <td>
                          {invSummary.hasRecord ? (
                            <span
                              className={`admin-stock-indicator${
                                isLowStock ? ' is-low' : ''
                              }`}
                            >
                              <strong>{invSummary.available}</strong>
                              <span>
                                {invSummary.total} total · {invSummary.reserved}{' '}
                                reserved
                              </span>
                            </span>
                          ) : (
                            <span className="admin-table-secondary">
                              No inventory record
                            </span>
                          )}
                        </td>
                        <td>
                          <span className="admin-status-pill">
                            {product.is_active ? 'Active' : 'Inactive'}
                          </span>
                        </td>
                        <td>
                          <div style={{ display: 'flex', gap: '8px' }}>
                            <button
                              type="button"
                              className="admin-button admin-button--secondary admin-product-edit"
                              onClick={() => openEditProductForm(product)}
                            >
                              {isSuperAdmin ? 'Edit' : 'Stock'}
                            </button>
                            {isSuperAdmin && (
                              <button
                                type="button"
                                className="admin-button admin-button--secondary admin-product-edit"
                                onClick={() => handleToggleProductStatus(product)}
                                disabled={togglingId === product.id}
                              >
                                {product.is_active ? 'Deactivate' : 'Activate'}
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {totalPages > 1 && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: '12px',
                  padding: '14px 18px',
                  borderTop: '1px solid #edf0f2',
                }}
              >
                <span style={{ color: '#62717b', fontSize: '0.8rem' }}>
                  Page <strong>{currentPage}</strong> of{' '}
                  <strong>{totalPages}</strong>
                </span>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <button
                    type="button"
                    className="admin-button admin-button--secondary"
                    style={{ minHeight: '36px', fontSize: '0.8rem' }}
                    onClick={() => setCurrentPage((page) => Math.max(1, page - 1))}
                    disabled={currentPage <= 1 || isLoading}
                  >
                    <ChevronLeft size={15} aria-hidden="true" />
                    Previous
                  </button>
                  <button
                    type="button"
                    className="admin-button admin-button--secondary"
                    style={{ minHeight: '36px', fontSize: '0.8rem' }}
                    onClick={() =>
                      setCurrentPage((page) => Math.min(totalPages, page + 1))
                    }
                    disabled={currentPage >= totalPages || isLoading}
                  >
                    Next
                    <ChevronRight size={15} aria-hidden="true" />
                  </button>
                </div>
              </div>
            )}
          </>
        ) : (
          <div className="admin-empty-state">
            <h2>No matching products</h2>
            <p>Try a different search term, category, status, or stock filter.</p>
            <button
              type="button"
              className="admin-button admin-button--secondary"
              onClick={() => {
                setSearchInput('');
                setAppliedSearch('');
                setCategoryFilter('all');
                setActiveFilter('all');
                setStockFilter('all');
                setCurrentPage(1);
              }}
            >
              Clear filters
            </button>
          </div>
        )}
      </section>
    </section>
  );
}

export default AdminProducts;