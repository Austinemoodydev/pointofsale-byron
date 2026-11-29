import { useState } from "react";
import { useNavigate } from "react-router";
import { LegalLinks } from "../components/legal/LegalPage";


type Step = "phone" | "otp";


type OTPRequestResponse = {
  success?: boolean;
  detail?: string;
  expires_in?: number;
  phone?: string;
  development_otp?: string;
  development_notice?: string;
};


type OTPVerifyResponse = {
  access: string;
  refresh: string;
  landing_page: string;

  user: {
    id: number;
    first_name: string;
    last_name: string;
    phone: string;
    role: string;
    business_id: number | null;
    branch_id: number | null;
  };
};


function normalizePhone(value: string) {
  let phone = value.replace(/\s+/g, "");

  if (phone.startsWith("07") || phone.startsWith("01")) {
    phone = `+254${phone.slice(1)}`;
  }

  if (phone.startsWith("254")) {
    phone = `+${phone}`;
  }

  return phone;
}


export default function StaffLoginPage() {
  const navigate = useNavigate();

  const [step, setStep] = useState<Step>("phone");

  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");

  const [loading, setLoading] = useState(false);

  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [developmentOtp, setDevelopmentOtp] =
    useState("");


  async function requestCode(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    setLoading(true);
    setError("");
    setMessage("");
    setDevelopmentOtp("");

    const normalized = normalizePhone(phone);

    try {
      const response = await fetch(
        "/api/v1/auth/phone/request-otp/",
        {
          method: "POST",
          credentials: "include",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify({
            phone: normalized,
          }),
        },
      );

      const data =
        (await response.json()) as OTPRequestResponse;

      if (!response.ok) {
        throw new Error(
          data.detail ||
            "Unable to send login code.",
        );
      }

      setPhone(normalized);

      if (data.development_otp) {
        setDevelopmentOtp(
          data.development_otp,
        );
      }

      setMessage(
        "Enter the 6-digit code sent to your phone.",
      );

      setStep("otp");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to request login code.",
      );
    } finally {
      setLoading(false);
    }
  }


  async function verifyCode(
    event: React.FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (!/^\d{6}$/.test(code)) {
      setError(
        "Enter the complete 6-digit code.",
      );
      return;
    }

    setLoading(true);
    setError("");

    try {
      const response = await fetch(
        "/api/v1/auth/phone/verify-otp/",
        {
          method: "POST",
          credentials: "include",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify({
            phone,
            code,
          }),
        },
      );

      const data =
        (await response.json()) as
          | OTPVerifyResponse
          | { detail?: string };

      if (!response.ok) {
        throw new Error(
          "detail" in data && data.detail
            ? data.detail
            : "Invalid login code.",
        );
      }

      const result =
        data as OTPVerifyResponse;

      localStorage.setItem(
        "dukaos_access_token",
        result.access,
      );
localStorage.setItem(
        "dukaos_refresh_token",
        result.refresh,
      );
localStorage.setItem(
        "dukaos_user",
        JSON.stringify(result.user),
      );

      localStorage.setItem(
        "user",
        JSON.stringify(result.user),
      );

      window.location.assign(
        result.landing_page || "/",
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to sign in.",
      );
    } finally {
      setLoading(false);
    }
  }


  function editPhone() {
    setStep("phone");
    setCode("");
    setError("");
    setMessage("");
    setDevelopmentOtp("");
  }


  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4 py-8">
      <div className="w-full max-w-md">
        <div className="mb-7 text-center">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-900 text-xl font-bold text-white shadow-sm">
            D
          </div>

          <h1 className="mt-4 text-2xl font-bold text-slate-900">
            DukaOS Staff
          </h1>

          <p className="mt-2 text-sm text-slate-500">
            Fast and secure access to your workplace.
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          {step === "phone" ? (
            <>
              <div>
                <h2 className="text-xl font-semibold text-slate-900">
                  Sign in with your phone
                </h2>

                <p className="mt-2 text-sm leading-6 text-slate-500">
                  Enter the phone number registered by
                  your manager or business owner.
                </p>
              </div>

              <form
                onSubmit={requestCode}
                className="mt-6"
              >
                <label className="mb-2 block text-sm font-medium text-slate-700">
                  Phone number
                </label>

                <div className="flex overflow-hidden rounded-xl border border-slate-300 bg-white focus-within:border-slate-600 focus-within:ring-1 focus-within:ring-slate-600">
                  <div className="flex items-center border-r border-slate-200 bg-slate-50 px-3 text-sm font-medium text-slate-600">
                    KE
                  </div>

                  <input
                    autoFocus
                    required
                    type="tel"
                    inputMode="tel"
                    autoComplete="tel"
                    placeholder="0712 345 678"
                    value={phone}
                    onChange={(event) =>
                      setPhone(event.target.value)
                    }
                    className="min-w-0 flex-1 border-0 px-4 py-3 text-base outline-none"
                  />
                </div>

                {error ? (
                  <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                    {error}
                  </div>
                ) : null}

                <button
                  disabled={loading}
                  className="mt-6 w-full rounded-xl bg-slate-900 px-4 py-3 text-base font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {loading
                    ? "Getting code..."
                    : "Get login code"}
                </button>
              </form>
            </>
          ) : (
            <>
              <div>
                <h2 className="text-xl font-semibold text-slate-900">
                  Enter your code
                </h2>

                <p className="mt-2 text-sm leading-6 text-slate-500">
                  We created a login code for
                </p>

                <div className="mt-1 font-semibold text-slate-900">
                  {phone}
                </div>

                <button
                  type="button"
                  onClick={editPhone}
                  className="mt-2 text-sm font-medium text-slate-600 underline"
                >
                  Change phone number
                </button>
              </div>

              {message ? (
                <div className="mt-5 rounded-lg bg-slate-50 p-3 text-sm text-slate-600">
                  {message}
                </div>
              ) : null}

              {developmentOtp ? (
                <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
                  <div className="text-xs font-semibold uppercase tracking-wide text-amber-700">
                    Development login code
                  </div>

                  <div className="mt-2 font-mono text-3xl font-bold tracking-[0.3em] text-amber-900">
                    {developmentOtp}
                  </div>

                  <div className="mt-2 text-xs text-amber-700">
                    This is shown only while Django
                    DEBUG mode is enabled.
                  </div>
                </div>
              ) : null}

              <form
                onSubmit={verifyCode}
                className="mt-6"
              >
                <label className="mb-2 block text-sm font-medium text-slate-700">
                  6-digit code
                </label>

                <input
                  autoFocus
                  required
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  placeholder="000000"
                  value={code}
                  onChange={(event) =>
                    setCode(
                      event.target.value
                        .replace(/\D/g, "")
                        .slice(0, 6),
                    )
                  }
                  className="w-full rounded-xl border border-slate-300 px-4 py-4 text-center font-mono text-2xl font-bold tracking-[0.35em] outline-none focus:border-slate-600 focus:ring-1 focus:ring-slate-600"
                />

                {error ? (
                  <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                    {error}
                  </div>
                ) : null}

                <button
                  disabled={
                    loading ||
                    code.length !== 6
                  }
                  className="mt-6 w-full rounded-xl bg-slate-900 px-4 py-3 text-base font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {loading
                    ? "Signing in..."
                    : "Sign in"}
                </button>
              </form>

              <button
                type="button"
                disabled={loading}
                onClick={() => {
                  setStep("phone");
                  setCode("");
                  setDevelopmentOtp("");
                  setMessage(
                    "Enter your phone again to request a new code.",
                  );
                }}
                className="mt-4 w-full py-2 text-sm font-medium text-slate-600"
              >
                Request another code
              </button>
            </>
          )}
        </div>

        <div className="mt-6 text-center text-sm text-slate-500">
          Owner or administrator?
          {" "}
          <a
            href="/login"
            className="font-semibold text-slate-900"
          >
            Use account login
          </a>
        </div>
        <LegalLinks className="mt-5 justify-center" />
      </div>
    </div>
  );
}
