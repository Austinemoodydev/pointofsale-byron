const ACCESS_TOKEN_KEY = "dukaos_access_token";
const REFRESH_TOKEN_KEY = "dukaos_refresh_token";

export function getAccessToken(): string | null {
    if (typeof window === "undefined") {
        return null;
    }

    return localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
    if (typeof window === "undefined") {
        return null;
    }

    return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setTokens(
    accessToken: string,
    refreshToken?: string | null
): void {
    localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);

    if (refreshToken) {
        localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
    }
}

export function clearTokens(): void {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
}

export function isAuthenticated(): boolean {
    return Boolean(getAccessToken());
}