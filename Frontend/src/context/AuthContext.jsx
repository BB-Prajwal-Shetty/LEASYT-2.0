import { createContext, useContext, useMemo, useState } from 'react';

const AuthContext = createContext(null);
const AUTH_STORAGE_KEY = 'leasyt_demo_session';

function readStoredUser() {
  for (const storage of [localStorage, sessionStorage]) {
    try {
      const savedSession = storage.getItem(AUTH_STORAGE_KEY);
      if (!savedSession) continue;

      const user = JSON.parse(savedSession);
      if (user && typeof user.email === 'string') {
        return {
          name: typeof user.name === 'string' ? user.name : user.email,
          email: user.email,
        };
      }
    } catch {
      storage.removeItem(AUTH_STORAGE_KEY);
    }
  }

  return null;
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(readStoredUser);

  const login = (profile, rememberMe = false) => {
    const signedInUser = {
      name: profile.name.trim() || profile.email.trim(),
      email: profile.email.trim(),
    };

    localStorage.removeItem(AUTH_STORAGE_KEY);
    sessionStorage.removeItem(AUTH_STORAGE_KEY);
    const storage = rememberMe ? localStorage : sessionStorage;
    storage.setItem(AUTH_STORAGE_KEY, JSON.stringify(signedInUser));
    setUser(signedInUser);
  };

  const logout = () => {
    localStorage.removeItem(AUTH_STORAGE_KEY);
    sessionStorage.removeItem(AUTH_STORAGE_KEY);
    setUser(null);
  };

  const value = useMemo(() => ({ user, login, logout }), [user]);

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
