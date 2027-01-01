import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { apiRequest } from '../services/api';

const AdminSessionContext = createContext(null);
const ADMIN_TOKEN_KEY = 'leasyt_admin_access_token';

function readStoredAdminToken() {
  try {
    const token = sessionStorage.getItem(ADMIN_TOKEN_KEY);
    if (typeof token === 'string' && token.trim()) {
      return token.trim();
    }
  } catch {
    return null;
  }
  return null;
}

function saveStoredAdminToken(token) {
  sessionStorage.setItem(ADMIN_TOKEN_KEY, token);
}

function clearStoredAdminToken() {
  try {
    sessionStorage.removeItem(ADMIN_TOKEN_KEY);
  } catch {
    // Ignore storage removal errors.
  }
}

function mapBackendAdmin(profile) {
  if (!profile || typeof profile !== 'object') {
    throw new Error('Invalid administrator profile received from server.');
  }

  const email =
    typeof profile.email === 'string' ? profile.email.trim() : '';
  if (!email) {
    throw new Error('Administrator profile is missing an email address.');
  }

  const fullName =
    typeof profile.full_name === 'string' ? profile.full_name.trim() : '';
  const displayName = fullName || email;
  const roles = Array.isArray(profile.roles)
    ? profile.roles
        .filter((role) => typeof role === 'string' && role.trim() !== '')
        .map((role) => role.trim())
    : [];

  return {
    id: profile.id ?? null,
    full_name: displayName,
    name: displayName,
    email,
    is_active: Boolean(profile.is_active),
    roles,
    last_login_at: profile.last_login_at ?? null,
  };
}

export function AdminSessionProvider({ children }) {
  const [admin, setAdmin] = useState(null);
  const [token, setToken] = useState(null);
  const [loading, setLoading] = useState(true);
  const authEpochRef = useRef(0);

  useEffect(() => {
    let isMounted = true;
    const controller = new AbortController();
    const startupEpoch = authEpochRef.current;

    async function validateAdminSession() {
      const storedToken = readStoredAdminToken();
      if (!storedToken) {
        if (isMounted && authEpochRef.current === startupEpoch) {
          setAdmin(null);
          setToken(null);
          setLoading(false);
        }
        return;
      }

      try {
        const profile = await apiRequest('/admin/auth/me', {
          token: storedToken,
          signal: controller.signal,
        });

        if (!isMounted || authEpochRef.current !== startupEpoch) {
          return;
        }

        const authenticatedAdmin = mapBackendAdmin(profile);
        setToken(storedToken);
        setAdmin(authenticatedAdmin);
      } catch (error) {
        if (
          !isMounted ||
          authEpochRef.current !== startupEpoch ||
          error?.name === 'AbortError'
        ) {
          return;
        }

        if (error?.status === 401 || error?.status === 403) {
          clearStoredAdminToken();
        }
        setToken(null);
        setAdmin(null);
      } finally {
        if (isMounted && authEpochRef.current === startupEpoch) {
          setLoading(false);
        }
      }
    }

    validateAdminSession();

    return () => {
      isMounted = false;
      controller.abort();
    };
  }, []);

  const login = useCallback(async (email, password, options = {}) => {
    const { signal } = options;
    const loginEpoch = authEpochRef.current;
    const normalizedEmail = typeof email === 'string' ? email.trim() : '';
    const rawPassword = typeof password === 'string' ? password : '';

    if (!normalizedEmail) {
      throw new Error('An email address is required to sign in.');
    }
    if (!rawPassword) {
      throw new Error('A password is required to sign in.');
    }

    const tokenResponse = await apiRequest('/admin/auth/login', {
      method: 'POST',
      signal,
      body: {
        email: normalizedEmail,
        password: rawPassword,
      },
    });

    const accessToken =
      typeof tokenResponse?.access_token === 'string'
        ? tokenResponse.access_token.trim()
        : '';
    if (!accessToken) {
      throw new Error('Authentication failed: no access token returned.');
    }

    saveStoredAdminToken(accessToken);

    let profile;
    try {
      profile = await apiRequest('/admin/auth/me', {
        token: accessToken,
        signal,
      });
    } catch (error) {
      clearStoredAdminToken();
      throw error;
    }

    const authenticatedAdmin = mapBackendAdmin(profile);

    if (authEpochRef.current !== loginEpoch) {
      clearStoredAdminToken();
      throw new Error('This login request was superseded. Please try again.');
    }

    authEpochRef.current += 1;
    setToken(accessToken);
    setAdmin(authenticatedAdmin);
    setLoading(false);
    return authenticatedAdmin;
  }, []);

  const logout = useCallback(() => {
    authEpochRef.current += 1;
    clearStoredAdminToken();
    setToken(null);
    setAdmin(null);
    setLoading(false);
  }, []);

  const value = useMemo(
    () => ({
      admin,
      session: admin,
      token,
      loading,
      login,
      logout,
    }),
    [admin, token, loading, login, logout]
  );

  return (
    <AdminSessionContext.Provider value={value}>
      {children}
    </AdminSessionContext.Provider>
  );
}

// oxlint-disable-next-line react/only-export-components
export function useAdminSession() {
  const context = useContext(AdminSessionContext);
  if (!context) {
    throw new Error('useAdminSession must be used within AdminSessionProvider.');
  }
  return context;
}