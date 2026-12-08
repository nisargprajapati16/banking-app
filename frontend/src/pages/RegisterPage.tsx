import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ApiClientError } from "../api/client";
import { ErrorBanner } from "../components/ErrorBanner";
import { ThemeToggle } from "../components/ThemeToggle";
import { useAuth } from "../context/AuthContext";
import { getDobBounds, validateDateOfBirth } from "../utils/dob";

export function RegisterPage() {
  const { user, isLoading, register } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const [password, setPassword] = useState("");
  const [dobError, setDobError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<ApiClientError | string | null>(null);

  const { minDob, maxDob } = getDobBounds();

  if (!isLoading && user) {
    return (
      <Navigate to={user.role === "admin" ? "/admin" : "/dashboard"} replace />
    );
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setDobError(null);

    const trimmedName = fullName.trim();
    const trimmedEmail = email.trim();

    if (!trimmedName || trimmedName.length > 120) {
      setError("Full name must be between 1 and 120 characters.");
      return;
    }
    if (!trimmedEmail) {
      setError("Email address is required.");
      return;
    }

    const dobValidationError = validateDateOfBirth(dateOfBirth);
    if (dobValidationError) {
      setDobError(dobValidationError);
      setError(dobValidationError);
      return;
    }

    if (password.length < 8 || password.length > 128) {
      setError("Password must be between 8 and 128 characters.");
      return;
    }
    if (!/[A-Za-z]/.test(password) || !/[0-9]/.test(password)) {
      setError("Password must contain at least one letter and one digit.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await register({
        full_name: trimmedName,
        email: trimmedEmail,
        date_of_birth: dateOfBirth,
        password,
      });
      navigate("/login", {
        replace: true,
        state: {
          registeredMessage: `Account created for ${created.email}. Please sign in.`,
          prefillEmail: created.email,
        },
      });
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.status === 422) {
          const dobDetail = err.details.find(
            (detail) => detail.field === "date_of_birth",
          );
          if (dobDetail) {
            setDobError(dobDetail.reason);
          }
        }
        setError(err);
      } else {
        setError("Registration failed. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 dark:bg-slate-950">
      <header className="flex justify-end px-4 pt-4 sm:px-6">
        <ThemeToggle />
      </header>
      <div className="flex flex-1 items-center justify-center px-4 py-8">
        <div className="w-full max-w-md space-y-6">
          <div className="text-center">
            <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-lg bg-slate-900 text-sm font-bold text-white dark:bg-slate-100 dark:text-slate-900">
              AB
            </div>
            <h1 className="mt-4 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
              Create Customer Account
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Open your Apex Bank profile to start banking
            </p>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              <ErrorBanner error={error} onDismiss={() => setError(null)} />

              <div>
                <label
                  htmlFor="reg-name"
                  className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  Full Name
                </label>
                <input
                  id="reg-name"
                  type="text"
                  autoComplete="name"
                  required
                  maxLength={120}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alice Morgan"
                  className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                />
              </div>

              <div>
                <label
                  htmlFor="reg-email"
                  className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  Email Address
                </label>
                <input
                  id="reg-email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="alice@example.com"
                  className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                />
              </div>

              <div>
                <label
                  htmlFor="reg-dob"
                  className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  Date of Birth
                </label>
                <input
                  id="reg-dob"
                  name="date_of_birth"
                  type="date"
                  autoComplete="bday"
                  required
                  min={minDob}
                  max={maxDob}
                  value={dateOfBirth}
                  onChange={(e) => {
                    setDateOfBirth(e.target.value);
                    if (dobError) {
                      setDobError(null);
                    }
                  }}
                  aria-invalid={Boolean(dobError)}
                  aria-describedby={
                    dobError ? "reg-dob-error reg-dob-help" : "reg-dob-help"
                  }
                  className={`mt-1 block w-full rounded-md border bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:outline-none focus:ring-1 dark:bg-slate-950 dark:text-slate-100 ${
                    dobError
                      ? "border-rose-500 focus:border-rose-600 focus:ring-rose-600 dark:border-rose-500 dark:focus:border-rose-400 dark:focus:ring-rose-400"
                      : "border-slate-300 focus:border-slate-900 focus:ring-slate-900 dark:border-slate-700 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                  }`}
                />
                {dobError && (
                  <p
                    id="reg-dob-error"
                    role="alert"
                    className="mt-1 text-xs font-medium text-rose-600 dark:text-rose-400"
                  >
                    {dobError}
                  </p>
                )}
                <p
                  id="reg-dob-help"
                  className="mt-1 text-xs text-slate-500 dark:text-slate-400"
                >
                  You must be at least 18 years old to register.
                </p>
              </div>

              <div>
                <label
                  htmlFor="reg-password"
                  className="block text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  Password
                </label>
                <input
                  id="reg-password"
                  type="password"
                  autoComplete="new-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                  className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 shadow-sm focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300"
                />
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  8–128 characters, must include at least one letter (A–Z) and
                  one digit (0–9).
                </p>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
              >
                {submitting ? "Creating account..." : "Create Account"}
              </button>
            </form>

            <p className="mt-5 border-t border-slate-200 pt-4 text-center text-sm text-slate-600 dark:border-slate-800 dark:text-slate-400">
              Already have an account?{" "}
              <Link
                to="/login"
                className="font-medium text-slate-900 underline underline-offset-2 hover:text-slate-700 dark:text-slate-100 dark:hover:text-slate-300"
              >
                Sign in
              </Link>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
