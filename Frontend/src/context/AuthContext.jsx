import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import {
  apiRequest,
  clearStoredAuthToken,
  readStoredAuthToken,
  saveStoredAuthToken,
} from '../services/api';

const AuthContext = createContext(null);

function mapBackendUser(profile) {
  if (!profile || typeof profile !== 'object') {
    throw new Error('Invalid user profile received from server.');
  }

  const email =
    typeof profile.email === 'string' ? profile.email.trim() : '';
  if (!email) {
    throw new Error('User profile is missing an email address.');
  }

  const fullName =
    typeof profile.full_name === 'string' ? profile.full_name.trim() : '';
  const displayName = fullName || email;

  return {
    id: profile.id ?? null,
    name: displayName,
    full_name: displayName,
    email,
    phone: typeof profile.phone === 'string' ? profile.phone.trim() : '',
    is_active: Boolean(profile.is_active),
    email_verified: Boolean(profile.email_verified),
    created_at: profile.created_at ?? null,
  };
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const authEpochRef = useRef(0);

  useEffect(() => {
    let isMounted = true;
    const controller = new AbortController();
    const startupEpoch = authEpochRef.current;

    async function validateSession() {
      const storedToken = readStoredAuthToken();
      if (!storedToken) {
        if (isMounted && authEpochRef.current === startupEpoch) {
          setUser(null);
          setLoading(false);
        }
        return;
      }

      try {
        const profile = await apiRequest('/auth/me', {
          token: storedToken,
          signal: controller.signal,
        });

        if (!isMounted || authEpochRef.current !== startupEpoch) {
          return;
        }

        setUser(mapBackendUser(profile));
      } catch (error) {
        if (
          !isMounted ||
          authEpochRef.current !== startupEpoch ||
          error?.name === 'AbortError'
        ) {
          return;
        }

        if (error?.status === 401 || error?.status === 403) {
          clearStoredAuthToken();
        }
        setUser(null);
      } finally {
        if (isMounted && authEpochRef.current === startupEpoch) {
          setLoading(false);
        }
      }
    }

    validateSession();

    return () => {
      isMounted = false;
      controller.abort();
    };
  }, []);

  const login = useCallback(async (email, password, rememberMe = false) => {
    const loginEpoch = authEpochRef.current;
    const normalizedEmail = typeof email === 'string' ? email.trim() : '';
    const rawPassword = typeof password === 'string' ? password : '';

    if (!normalizedEmail) {
      throw new Error('An email address is required to sign in.');
    }
    if (!rawPassword) {
      throw new Error('A password is required to sign in.');
    }

    const tokenResponse = await apiRequest('/auth/login', {
      method: 'POST',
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

    const profile = await apiRequest('/auth/me', {
      token: accessToken,
    });
    const signedInUser = mapBackendUser(profile);

    if (authEpochRef.current !== loginEpoch) {
      throw new Error('This login request was superseded. Please try again.');
    }

    authEpochRef.current += 1;
    saveStoredAuthToken(accessToken, Boolean(rememberMe));
    setUser(signedInUser);
    setLoading(false);
    return signedInUser;
  }, []);

  const updateProfile = useCallback(
    (updates) => {
      if (!user) {
        throw new Error('A signed-in user is required to update the profile.');
      }
      if (!updates || typeof updates !== 'object') {
        throw new Error('Profile updates must be provided as an object.');
      }

      const nextEmail =
        updates.email === undefined
          ? user.email
          : String(updates.email).trim();
      if (!nextEmail) {
        throw new Error('An email address is required to update the profile.');
      }

      const nextName =
        updates.name === undefined
          ? user.name
          : String(updates.name).trim() || nextEmail;

      const updatedUser = {
        ...user,
        name: nextName,
        full_name: nextName,
        email: nextEmail,
        phone:
          updates.phone === undefined
            ? user.phone
            : String(updates.phone).trim(),
      };

      setUser(updatedUser);
      return updatedUser;
    },
    [user]
  );

  const logout = useCallback(() => {
    authEpochRef.current += 1;
    clearStoredAuthToken();
    setUser(null);
    setLoading(false);
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, logout, updateProfile }),
    [user, loading, login, logout, updateProfile]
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