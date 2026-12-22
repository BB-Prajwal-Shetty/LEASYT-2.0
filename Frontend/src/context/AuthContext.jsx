import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from 'react';

const AuthContext = createContext(null);
const AUTH_STORAGE_KEY = 'leasyt_demo_session';
const DEMO_SESSION_DURATION_MS = 12 * 60 * 60 * 1000;
const DEMO_REMEMBER_DURATION_MS = 30 * 24 * 60 * 60 * 1000;

function readStoredUser() {
  for (const storage of [localStorage, sessionStorage]) {
    try {
      const savedSession = storage.getItem(AUTH_STORAGE_KEY);
      if (!savedSession) continue;

      const user = JSON.parse(savedSession);
      if (user && typeof user.email === 'string' && user.email.trim()) {
        const hasExpiry = Number.isFinite(user.expiresAt);
        const expiresAt = hasExpiry
          ? user.expiresAt
          : Date.now() + DEMO_SESSION_DURATION_MS;
        if (expiresAt <= Date.now()) {
          storage.removeItem(AUTH_STORAGE_KEY);
          continue;
        }
        const storedUser = {
          name: typeof user.name === 'string' ? user.name : user.email,
          email: user.email.trim(),
          phone: typeof user.phone === 'string' ? user.phone : '',
          expiresAt,
        };
        if (!hasExpiry) {
          storage.setItem(AUTH_STORAGE_KEY, JSON.stringify(storedUser));
        }
        return storedUser;
      }
    } catch {
      continue;
    }
  }

  return null;
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(readStoredUser);

  const login = useCallback((profile, rememberMe = false) => {
    const signedInUser = {
      name:
        String(profile.name || '').trim() ||
        String(profile.email || '').trim(),
      email: String(profile.email || '').trim(),
      phone: String(profile.phone || '').trim(),
      expiresAt:
        Date.now() +
        (rememberMe
          ? DEMO_REMEMBER_DURATION_MS
          : DEMO_SESSION_DURATION_MS),
    };

    if (!signedInUser.email) {
      throw new Error('An email address is required to create a demo session.');
    }

    localStorage.removeItem(AUTH_STORAGE_KEY);
    sessionStorage.removeItem(AUTH_STORAGE_KEY);
    const storage = rememberMe ? localStorage : sessionStorage;
    storage.setItem(AUTH_STORAGE_KEY, JSON.stringify(signedInUser));
    setUser(signedInUser);
  }, []);

  const updateProfile = useCallback((updates) => {
    if (!user) {
      throw new Error('A signed-in user is required to update the profile.');
    }
    if (!updates || typeof updates !== 'object') {
      throw new Error('Profile updates must be provided as an object.');
    }

    const updatedUser = {
      name:
        updates.name === undefined
          ? user.name
          : String(updates.name).trim() || user.email,
      email:
        updates.email === undefined
          ? user.email
          : String(updates.email).trim(),
      phone:
        updates.phone === undefined
          ? user.phone
          : String(updates.phone).trim(),
      expiresAt: user.expiresAt,
    };

    if (!updatedUser.email) {
      throw new Error('An email address is required to update the profile.');
    }

    const storage = localStorage.getItem(AUTH_STORAGE_KEY)
      ? localStorage
      : sessionStorage;
    storage.setItem(AUTH_STORAGE_KEY, JSON.stringify(updatedUser));
    setUser(updatedUser);
    return updatedUser;
  }, [user]);

  const logout = useCallback(() => {
    localStorage.removeItem(AUTH_STORAGE_KEY);
    sessionStorage.removeItem(AUTH_STORAGE_KEY);
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, login, logout, updateProfile }),
    [user, login, logout, updateProfile]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// oxlint-disable-next-line react/only-export-components
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider.');
  }
  return context;
}
