import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from 'react';

const AdminSessionContext = createContext(null);
const ADMIN_SESSION_STORAGE_KEY = 'leasyt_admin_demo_session';

function readAdminSession() {
  const savedSession = sessionStorage.getItem(ADMIN_SESSION_STORAGE_KEY);
  if (!savedSession) return null;

  try {
    const parsedSession = JSON.parse(savedSession);
    if (
      parsedSession &&
      parsedSession.demo === true &&
      typeof parsedSession.email === 'string' &&
      parsedSession.email.trim()
    ) {
      return {
        email: parsedSession.email.trim(),
        demo: true,
      };
    }
  } catch {
    sessionStorage.removeItem(ADMIN_SESSION_STORAGE_KEY);
    return null;
  }

  sessionStorage.removeItem(ADMIN_SESSION_STORAGE_KEY);
  return null;
}

export function AdminSessionProvider({ children }) {
  const [session, setSession] = useState(readAdminSession);

  const startDemoSession = useCallback((email) => {
    const normalizedEmail = String(email || '').trim().toLowerCase();
    if (!normalizedEmail) {
      throw new Error('Enter an email address to start the admin demo.');
    }

    const nextSession = {
      email: normalizedEmail,
      demo: true,
    };
    sessionStorage.setItem(
      ADMIN_SESSION_STORAGE_KEY,
      JSON.stringify(nextSession)
    );
    setSession(nextSession);
  }, []);

  const endDemoSession = useCallback(() => {
    sessionStorage.removeItem(ADMIN_SESSION_STORAGE_KEY);
    setSession(null);
  }, []);

  const value = useMemo(
    () => ({ session, startDemoSession, endDemoSession }),
    [session, startDemoSession, endDemoSession]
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
