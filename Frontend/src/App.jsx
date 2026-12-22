import { lazy, Suspense } from 'react';
import HowItWorks from './components/HowItWorks';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import RequireAuth from './components/RequireAuth';
import { AuthProvider } from './context/AuthContext';
import { AssistantProvider } from './assistant/AssistantContext';
import Home from './pages/Home';
import Help from './pages/Help';
import About from './pages/About';
import Contact from './pages/Contact';
import Careers from './pages/Careers';
import Faqs from './pages/Faqs';
import Terms from './pages/Terms';
import Privacy from './pages/Privacy';
import Refund from './pages/Refund';
import SearchResults from './pages/SearchResults';
import CategoryPage from './pages/CategoryPage';
import Login from './pages/Login';
import Signup from './pages/Signup';
import ForgotPassword from './pages/ForgotPassword';
import Cart from './pages/Cart';
import Checkout from './pages/Checkout';
import Profile from './pages/Profile';
import MyOrders from './pages/MyOrders';
import OrderConfirmation from './pages/OrderConfirmation';
import OrderDetails from './pages/OrderDetails';
import ProductDetails from './pages/ProductDetails';
import NotFound from './pages/NotFound';
import './styles/global.css';

const AdminRoutes = lazy(() => import('./admin/AdminRoutes'));

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AssistantProvider>
          <div className="app">
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="/about" element={<About />} />
              <Route path="/contact" element={<Contact />} />
              <Route path="/careers" element={<Careers />} />
              <Route path="/faqs" element={<Faqs />} />
              <Route path="/terms" element={<Terms />} />
              <Route path="/privacy" element={<Privacy />} />
              <Route path="/refund" element={<Refund />} />
              <Route path="/how-it-works" element={<HowItWorks />} />
              <Route path="/help" element={<Help />} />
              <Route path="/search" element={<SearchResults />} />
              <Route path="/cart" element={<RequireAuth><Cart /></RequireAuth>} />
              <Route path="/checkout" element={<RequireAuth><Checkout /></RequireAuth>} />
              <Route path="/profile" element={<RequireAuth><Profile /></RequireAuth>} />
              <Route path="/my-orders" element={<RequireAuth><MyOrders /></RequireAuth>} />
              <Route path="/orders/:orderId" element={<RequireAuth><OrderDetails /></RequireAuth>} />
              <Route path="/order-confirmation/:orderId" element={<RequireAuth><OrderConfirmation /></RequireAuth>} />
              <Route path="/login" element={<Login />} />
              <Route path="/signup" element={<Signup />} />
              <Route path="/forgot-password" element={<ForgotPassword />} />
              <Route path="/products/:productId" element={<ProductDetails />} />
              <Route path="/categories/:categorySlug" element={<CategoryPage />} />
              <Route
                path="/admin/*"
                element={
                  <Suspense fallback={<p role="status">Loading admin demo…</p>}>
                    <AdminRoutes />
                  </Suspense>
                }
              />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </div>
        </AssistantProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
