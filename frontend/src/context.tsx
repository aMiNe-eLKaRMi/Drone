import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import type { ReactNode } from "react";
import { api, getToken, post, setToken } from "./api";
import type { User } from "./types";

interface AppContextType {
  user: User | null;
  loading: boolean;
  startupError: string;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  updateUser: (u: User | null) => void;
  version: number;
  refresh: () => void;
  toast: (message: string, error?: boolean) => void;
}
const Context = createContext<AppContextType>(null!);
export const useApp = () => useContext(Context);

export function AppProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(!!getToken());
  const [startupError, setStartupError] = useState("");
  const [version, setVersion] = useState(0);
  const [notification, setNotification] = useState<{
    message: string;
    error: boolean;
    id: number;
  } | null>(null);
  const toast = useCallback(
    (message: string, error = false) =>
      setNotification({ message, error, id: Date.now() }),
    [],
  );
  const refresh = useCallback(() => setVersion((v) => v + 1), []);
  useEffect(() => {
    if (getToken())
      api<User>("/auth/me")
        .then(setUser)
        .catch((e) => {
          if (getToken()) setStartupError(e.message);
        })
        .finally(() => setLoading(false));
    const expire = () => {
      setUser(null);
      toast("Votre session a expiré. Veuillez vous reconnecter.", true);
    };
    window.addEventListener("residia-session-expired", expire);
    return () => window.removeEventListener("residia-session-expired", expire);
  }, [toast]);
  useEffect(() => {
    if (!notification) return;
    const timer = setTimeout(() => setNotification(null), 6000);
    return () => clearTimeout(timer);
  }, [notification]);
  async function login(email: string, password: string) {
    const data = await post<{ access_token: string; user: User }>(
      "/auth/login",
      { email, password },
    );
    setToken(data.access_token);
    setUser(data.user);
    setStartupError("");
    refresh();
  }
  async function logout() {
    await post("/auth/logout");
    setToken(null);
    setUser(null);
    refresh();
  }
  return (
    <Context.Provider
      value={{
        user,
        loading,
        startupError,
        login,
        logout,
        updateUser: setUser,
        version,
        refresh,
        toast,
      }}
    >
      {children}
      {notification && (
        <div
          role={notification.error ? "alert" : "status"}
          className={`toast ${notification.error ? "toast-error" : ""}`}
          onClick={() => setNotification(null)}
        >
          {notification.message}
          <button
            aria-label="Fermer la notification"
            onClick={() => setNotification(null)}
          >
            ×
          </button>
        </div>
      )}
    </Context.Provider>
  );
}
