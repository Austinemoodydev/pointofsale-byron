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
    refreshUser: () => Promise<void>;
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
    }, []);

    useEffect(() => {
        function handleSessionExpired() {
            tokenStorage.clear();
            setUser(null);
        }

        window.addEventListener(
            "dukaos:session-expired",
            handleSessionExpired,
        );

        return () => {
            window.removeEventListener(
                "dukaos:session-expired",
                handleSessionExpired,
            );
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
        } catch {
            tokenStorage.clear();
            setUser(null);
            throw new Error("Unable to load authenticated user.");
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