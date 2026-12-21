import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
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
} from 'lucide-react';
import './Header.css';

const categories = [
  { name: 'Books', icon: BookOpen, path: '/categories/books' },
  { name: 'Costumes', icon: Shirt, path: '/categories/costumes' },
  { name: 'Jewellery', icon: Gem, path: '/categories/jewellery' },
  { name: 'Gadgets', icon: Smartphone, path: '/categories/gadgets' },
  { name: 'Accessories', icon: Watch, path: '/categories/accessories' },
];

function Header() {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [categoriesOpen, setCategoriesOpen] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');

  const toggleMobileMenu = () => {
    setMobileMenuOpen(!mobileMenuOpen);
    setCategoriesOpen(false);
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
    navigate('/');
  };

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
          >
            <button className="header-nav-link">
              Categories
              <ChevronDown size={16} />
            </button>
            {categoriesOpen && (
              <div className="dropdown-menu">
                {categories.map((cat) => (
                  <Link
                    key={cat.name}
                    to={cat.path}
                    className="dropdown-item"
                    onClick={() => setCategoriesOpen(false)}
                  >
                    <cat.icon size={18} />
                    {cat.name}
                  </Link>
                ))}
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
            <span className="header-cart-badge">0</span>
          </Link>
        </div>

        {/* Mobile icons */}
        <div className="header-mobile-actions">
          <button className="header-mobile-search" aria-label="Search">
            <Search size={22} />
          </button>
          <Link to="/cart" className="header-cart" aria-label="Cart">
            <ShoppingCart size={22} />
            <span className="header-cart-badge">0</span>
          </Link>
        </div>
      </div>

      {/* Mobile Menu */}
      {mobileMenuOpen && (
        <div className="mobile-menu">
          <form className="mobile-search" onSubmit={handleSearch}>
            <Search size={18} />
            <input
              type="search"
              placeholder="Search products..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search products"
            />
          </form>

          <nav className="mobile-nav">
            <div className="mobile-nav-section">
              <button
                className="mobile-nav-link mobile-categories-toggle"
                onClick={() => setCategoriesOpen(!categoriesOpen)}
              >
                Categories
                <ChevronDown size={18} className={categoriesOpen ? 'rotated' : ''} />
              </button>
              {categoriesOpen && (
                <div className="mobile-categories">
                  {categories.map((cat) => (
                    <Link
                      key={cat.name}
                      to={cat.path}
                      className="mobile-category-item"
                      onClick={() => setMobileMenuOpen(false)}
                    >
                      <cat.icon size={18} />
                      {cat.name}
                    </Link>
                  ))}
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
    </header>
  );
}

export default Header;
