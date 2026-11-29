import {
    createContext,
    useContext,
    useEffect,
    useMemo,
    useState,
    type ReactNode,
} from "react";

import { authApi, tokenStorage, type CurrentUser } from "../lib/api";

interface AuthContextValue {
    user: CurrentUser | null;
    isAuthenticated: boolean;
    isLoading: boolean;
    logout: () => void;
    refreshUser: () => Promise<CurrentUser | null>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

interface AuthProviderProps {
    children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
    const [user, setUser] = useState<CurrentUser | null>(null);
    const [isLoading, setIsLoading] = useState(true);

    const loadCurrentUser = async () => {
        const accessToken = tokenStorage.getAccess();

        if (!accessToken) {
            setUser(null);
            setIsLoading(false);
            return;
        }

        try {
            const currentUser = await authApi.me();
            setUser(currentUser);
        } catch {
            tokenStorage.clear();
            setUser(null);
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => {
        void loadCurrentUser();

        const syncAuthentication = (event: StorageEvent) => {
            if (
                event.key === "dukaos_access_token" ||
                event.key === "dukaos_refresh_token" ||
                event.key === null
            ) {
                void loadCurrentUser();
            }
        };
        const expireSession = () => {
            tokenStorage.clear();
            setUser(null);
        };

        window.addEventListener("storage", syncAuthentication);
        window.addEventListener("dukaos:session-expired", expireSession);
        return () => {
            window.removeEventListener("storage", syncAuthentication);
            window.removeEventListener("dukaos:session-expired", expireSession);
        };
    }, []);

    const logout = () => {
        authApi.logout();
        setUser(null);
    };

    const refreshUser = async () => {
        try {
            const currentUser = await authApi.me();
            setUser(currentUser);
            return currentUser;
        } catch {
            tokenStorage.clear();
            setUser(null);
            return null;
        }
    };

    const value = useMemo<AuthContextValue>(
        () => ({
            user,
            isAuthenticated: Boolean(user),
            isLoading,
            logout,
            refreshUser,
        }),
        [user, isLoading],
    );

    return (
        <AuthContext.Provider value={value}>
            {children}
        </AuthContext.Provider>
    );
}

export function useAuth(): AuthContextValue {
    const context = useContext(AuthContext);

    if (!context) {
        throw new Error("useAuth must be used inside an AuthProvider");
    }

    return context;
}
