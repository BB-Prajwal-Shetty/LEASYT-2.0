import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import { CART_CHANGE_EVENT, readCart } from '../utils/cart';
import {
  Search,
  ShoppingCart,
  Menu,
  X,
  ChevronDown,
  User,
  BookOpen,
  Shirt,
  Gem,
  Smartphone,
  Watch,
  Tag,
} from 'lucide-react';
import './Header.css';

const categoryIcons = {
  books: BookOpen,
  costumes: Shirt,
  jewellery: Gem,
  gadgets: Smartphone,
  accessories: Watch,
};

function getCartItemCount() {
  return readCart([]).reduce(
    (count, item) =>
      count + (Number.isFinite(item.quantity) ? item.quantity : 0),
    0
  );
}

function Header() {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [categoriesOpen, setCategoriesOpen] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [cartCount, setCartCount] = useState(getCartItemCount);
  const [backendCategories, setBackendCategories] = useState([]);
  const [backendProducts, setBackendProducts] = useState([]);
  const [categoriesLoading, setCategoriesLoading] = useState(true);
  const [categoriesError, setCategoriesError] = useState(false);
  const categoryTriggerRef = useRef(null);
  const categoryMenuRef = useRef(null);
  const mobileSearchInputRef = useRef(null);

  useEffect(() => {
    const updateCartCount = () => setCartCount(getCartItemCount());
    window.addEventListener(CART_CHANGE_EVENT, updateCartCount);
    window.addEventListener('storage', updateCartCount);
    return () => {
      window.removeEventListener(CART_CHANGE_EVENT, updateCartCount);
      window.removeEventListener('storage', updateCartCount);
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let isActive = true;

    async function loadHeaderCatalogue() {
      setCategoriesLoading(true);
      setCategoriesError(false);

      const [categoriesResult, productsResult] = await Promise.allSettled([
        apiRequest('/categories', { signal: controller.signal }),
        apiRequest('/products?skip=0&limit=100', { signal: controller.signal }),
      ]);

      if (!isActive || controller.signal.aborted) {
        return;
      }

      if (
        categoriesResult.status === 'fulfilled' &&
        Array.isArray(categoriesResult.value)
      ) {
        const validCategories = categoriesResult.value.filter(
          (item) =>
            item &&
            typeof item.slug === 'string' &&
            item.slug.trim() !== '' &&
            typeof item.name === 'string' &&
            item.name.trim() !== ''
        );
        setBackendCategories(validCategories);
        setCategoriesError(false);
      } else {
        setBackendCategories([]);
        setCategoriesError(true);
      }

      if (
        productsResult.status === 'fulfilled' &&
        Array.isArray(productsResult.value?.items)
      ) {
        const validProducts = productsResult.value.items.filter(
          (item) =>
            item && typeof item.name === 'string' && item.name.trim() !== ''
        );
        setBackendProducts(validProducts);
      } else {
        setBackendProducts([]);
      }

      setCategoriesLoading(false);
    }

    loadHeaderCatalogue();

    return () => {
      isActive = false;
      controller.abort();
    };
  }, []);

  const categories = useMemo(
    () =>
      backendCategories.map((category) => {
        const slug = category.slug.trim();
        return {
          id: category.id ?? slug,
          name: category.name.trim(),
          icon: categoryIcons[slug] || Tag,
          path: `/categories/${encodeURIComponent(slug)}`,
        };
      }),
    [backendCategories]
  );

  const searchSuggestions = useMemo(() => {
    const seen = new Set();
    const suggestions = [];

    const addSuggestion = (rawValue) => {
      if (typeof rawValue !== 'string') {
        return;
      }
      const value = rawValue.trim();
      if (!value) {
        return;
      }
      const normalized = value.toLowerCase();
      if (seen.has(normalized)) {
        return;
      }
      seen.add(normalized);
      suggestions.push(value);
    };

    backendCategories.forEach((category) => addSuggestion(category.name));
    backendProducts.forEach((product) => addSuggestion(product.name));

    return suggestions;
  }, [backendCategories, backendProducts]);

  const toggleMobileMenu = () => {
    setMobileMenuOpen(!mobileMenuOpen);
    setCategoriesOpen(false);
  };

  const openMobileSearch = () => {
    setMobileMenuOpen(true);
    setCategoriesOpen(false);
    window.requestAnimationFrame(() => mobileSearchInputRef.current?.focus());
  };

  const handleCategoryMenuKeyDown = (event) => {
    if (event.key === 'Escape') {
      setCategoriesOpen(false);
      categoryTriggerRef.current?.focus();
    } else if (
      event.key === 'ArrowDown' &&
      event.target === categoryTriggerRef.current
    ) {
      event.preventDefault();
      setCategoriesOpen(true);
      window.requestAnimationFrame(() =>
        categoryMenuRef.current?.querySelector('a')?.focus()
      );
    }
  };

  const handleSearch = (e) => {
    e.preventDefault();
    const query = searchQuery.trim();

    if (query) {
      navigate(`/search?q=${encodeURIComponent(query)}`);
      setMobileMenuOpen(false);
    }
  };

  const handleLogout = () => {
    logout();
    setMobileMenuOpen(false);
    setAccountMenuOpen(false);
    navigate('/login', {
      replace: true,
      state: { loggedOut: true },
    });
  };

  const categoryStatusMessage = categoriesLoading
    ? 'Loading categories...'
    : categoriesError
      ? 'Unable to load categories'
      : 'No categories available';

  return (
    <header className="header">
      <div className="header-inner container">
        {/* Mobile hamburger */}
        <button
          className="header-menu-btn"
          onClick={toggleMobileMenu}
          aria-label={mobileMenuOpen ? 'Close menu' : 'Open menu'}
        >
          {mobileMenuOpen ? <X size={24} /> : <Menu size={24} />}
        </button>

        {/* Logo */}
        <Link to="/" className="header-logo" onClick={() => setMobileMenuOpen(false)}>
          LEASYT
        </Link>

        {/* Desktop Navigation */}
        <nav className="header-nav">
          <div
            className="header-nav-item dropdown"
            onMouseEnter={() => setCategoriesOpen(true)}
            onMouseLeave={() => setCategoriesOpen(false)}
            onBlur={(event) => {
              if (!event.currentTarget.contains(event.relatedTarget)) {
                setCategoriesOpen(false);
              }
            }}
            onKeyDown={handleCategoryMenuKeyDown}
          >
            <button
              ref={categoryTriggerRef}
              type="button"
              className="header-nav-link"
              aria-expanded={categoriesOpen}
              aria-controls="header-category-menu"
              onClick={() => setCategoriesOpen(true)}
            >
              Categories
              <ChevronDown size={16} />
            </button>
            {categoriesOpen && (
              <div
                ref={categoryMenuRef}
                id="header-category-menu"
                className="dropdown-menu"
              >
                {categories.length > 0 ? (
                  categories.map((cat) => (
                    <Link
                      key={cat.id}
                      to={cat.path}
                      className="dropdown-item"
                      onClick={() => setCategoriesOpen(false)}
                    >
                      <cat.icon size={18} />
                      {cat.name}
                    </Link>
                  ))
                ) : (
                  <span className="dropdown-item" role="status">
                    {categoryStatusMessage}
                  </span>
                )}
              </div>
            )}
          </div>
          <Link to="/how-it-works" className="header-nav-link">
            How It Works
          </Link>
          <Link to="/help" className="header-nav-link">
            Help
          </Link>
        </nav>

        {/* Search Bar */}
        <form className="header-search" onSubmit={handleSearch}>
          <Search size={18} className="header-search-icon" />
          <input
            type="search"
            placeholder="Search for products to rent..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            aria-label="Search products"
            list="header-search-suggestions"
          />
        </form>

        {/* Right actions */}
        <div className="header-actions">
          {user ? (
            <>
              <div className="header-account dropdown">
                <button
                  type="button"
                  className="header-auth header-account-trigger"
                  onClick={() => setAccountMenuOpen((open) => !open)}
                  aria-expanded={accountMenuOpen}
                  aria-haspopup="menu"
                  title={user.email}
                >
                  <User size={20} />
                  <span className="header-auth-text">{user.name}</span>
                  <ChevronDown size={15} />
                </button>
                {accountMenuOpen && (
                  <div className="dropdown-menu header-account-menu" role="menu">
                    <Link
                      to="/profile"
                      className="dropdown-item"
                      role="menuitem"
                      onClick={() => setAccountMenuOpen(false)}
                    >
                      <User size={18} />
                      Profile
                    </Link>
                    <Link
                      to="/my-orders"
                      className="dropdown-item"
                      role="menuitem"
                      onClick={() => setAccountMenuOpen(false)}
                    >
                      <ShoppingCart size={18} />
                      My Orders
                    </Link>
                  </div>
                )}
              </div>
              <button type="button" className="header-auth" onClick={handleLogout}>
                Logout
              </button>
            </>
          ) : (
            <Link to="/login" className="header-auth">
              <User size={20} />
              <span className="header-auth-text">Login / Sign Up</span>
            </Link>
          )}
          <Link to="/cart" className="header-cart" aria-label="Cart">
            <ShoppingCart size={22} />
            <span className="header-cart-badge">{cartCount}</span>
          </Link>
        </div>

        {/* Mobile icons */}
        <div className="header-mobile-actions">
          <button
            type="button"
            className="header-mobile-search"
            aria-label="Open product search"
            aria-expanded={mobileMenuOpen}
            aria-controls="header-mobile-menu"
            onClick={openMobileSearch}
          >
            <Search size={22} />
          </button>
          <Link to="/cart" className="header-cart" aria-label="Cart">
            <ShoppingCart size={22} />
            <span className="header-cart-badge">{cartCount}</span>
          </Link>
        </div>
      </div>

      {/* Mobile Menu */}
      {mobileMenuOpen && (
        <div className="mobile-menu" id="header-mobile-menu">
          <form className="mobile-search" onSubmit={handleSearch}>
            <Search size={18} />
            <input
              ref={mobileSearchInputRef}
              type="search"
              placeholder="Search products..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search products"
              list="header-search-suggestions"
            />
          </form>

          <nav className="mobile-nav">
            <div className="mobile-nav-section">
              <button
                type="button"
                className="mobile-nav-link mobile-categories-toggle"
                onClick={() => setCategoriesOpen(!categoriesOpen)}
                aria-expanded={categoriesOpen}
                aria-controls="header-mobile-categories"
              >
                Categories
                <ChevronDown size={18} className={categoriesOpen ? 'rotated' : ''} />
              </button>
              {categoriesOpen && (
                <div className="mobile-categories" id="header-mobile-categories">
                  {categories.length > 0 ? (
                    categories.map((cat) => (
                      <Link
                        key={cat.id}
                        to={cat.path}
                        className="mobile-category-item"
                        onClick={() => setMobileMenuOpen(false)}
                      >
                        <cat.icon size={18} />
                        {cat.name}
                      </Link>
                    ))
                  ) : (
                    <span className="mobile-category-item" role="status">
                      {categoryStatusMessage}
                    </span>
                  )}
                </div>
              )}
            </div>
            <Link
              to="/how-it-works"
              className="mobile-nav-link"
              onClick={() => setMobileMenuOpen(false)}
            >
              How It Works
            </Link>
            <Link
              to="/help"
              className="mobile-nav-link"
              onClick={() => setMobileMenuOpen(false)}
            >
              Help
            </Link>
            {user ? (
              <>
                <div className="mobile-nav-link mobile-auth" title={user.email}>
                  <User size={18} />
                  <span>{user.name}</span>
                </div>
                <Link
                  to="/profile"
                  className="mobile-nav-link mobile-auth"
                  onClick={() => setMobileMenuOpen(false)}
                >
                  Profile
                </Link>
                <Link
                  to="/my-orders"
                  className="mobile-nav-link mobile-auth"
                  onClick={() => setMobileMenuOpen(false)}
                >
                  My Orders
                </Link>
                <button
                  type="button"
                  className="mobile-nav-link mobile-auth"
                  onClick={handleLogout}
                >
                  Logout
                </button>
              </>
            ) : (
              <Link
                to="/login"
                className="mobile-nav-link mobile-auth"
                onClick={() => setMobileMenuOpen(false)}
              >
                <User size={18} />
                Login / Sign Up
              </Link>
            )}
          </nav>
        </div>
      )}
      <datalist id="header-search-suggestions">
        {searchSuggestions.map((suggestion) => (
          <option key={suggestion} value={suggestion} />
        ))}
      </datalist>
    </header>
  );
}

export default Header;