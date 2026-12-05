import { ArrowLeft } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { extractApiError } from "../api/client";
import type { LanguageCode } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { PublicNavbar } from "../components/PublicNavbar";
import { AlertBanner, Button, GlassPanel, Input, Select } from "../components/ui";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const fromPath = (location.state as { from?: string } | null)?.from ?? "/dashboard";

  const [phoneNumber, setPhoneNumber] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!phoneNumber.trim() || !password) {
      setError("Please enter both your phone number and password.");
      return;
    }
    setIsSubmitting(true);
    try {
      await login({ phone_number: phoneNumber.trim(), password });
      navigate(fromPath, { replace: true });
    } catch (err) {
      setError(extractApiError(err).detail);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-[#f5f5f5] relative flex flex-col justify-center px-4 pt-24 pb-12">
      <PublicNavbar />
      <div className="pointer-events-none fixed inset-0 kn-dot-grid opacity-45" aria-hidden="true" />
      <div className="pointer-events-none fixed inset-x-0 top-0 h-80 kn-ambient-glow" aria-hidden="true" />

      <div className="relative z-10 mx-auto w-full max-w-md space-y-6">
        <div>
          <Link
            to="/"
            aria-label="Back to home"
            className="inline-flex items-center gap-2 rounded-xl px-2.5 py-1.5 -ml-2.5 text-sm text-[#c9b8a0] hover:text-[#e8d5b7] hover:bg-white/[0.04] transition-colors duration-200"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>Back to home</span>
          </Link>
        </div>

        <div className="text-center space-y-2">
          <Link to="/" className="font-editorial text-xl font-medium text-[#f5f5f5]">
            Krishi<span className="text-[#c9b8a0]">Netra</span>
          </Link>
          <h1 className="font-editorial text-3xl font-medium text-[#f5f5f5]">
            Sign in to your <em className="italic font-normal text-[#e8d5b7]">farm account</em>
          </h1>
          <p className="text-sm text-[#a1a1aa]">
            Access disease reporting, weather updates, and field intelligence.
          </p>
        </div>

        <GlassPanel gold>
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            {error && <AlertBanner tone="error" message={error} />}
            <Input
              id="login-phone"
              label="Phone number"
              type="tel"
              placeholder="+91 98765 43210"
              autoComplete="tel"
              value={phoneNumber}
              onChange={(e) => setPhoneNumber(e.target.value)}
              required
            />
            <Input
              id="login-password"
              label="Password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            <Button type="submit" className="w-full" disabled={isSubmitting}>
              {isSubmitting ? "Signing in..." : "Sign in"}
            </Button>
          </form>
        </GlassPanel>

        <p className="text-center text-sm text-[#a1a1aa]">
          New to KrishiNetra?{" "}
          <Link to="/register" className="font-medium text-[#e8d5b7] hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const [displayName, setDisplayName] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [password, setPassword] = useState("");
  const [language, setLanguage] = useState<LanguageCode>("en");
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSuccessMessage(null);

    if (!displayName.trim()) {
      setError("Display name is required.");
      return;
    }
    if (!phoneNumber.trim()) {
      setError("Phone number is required.");
      return;
    }
    if (password.length < 12) {
      setError("Password must be at least 12 characters long.");
      return;
    }

    setIsSubmitting(true);
    try {
      const msg = await register({
        display_name: displayName.trim(),
        phone_number: phoneNumber.trim(),
        password,
        preferred_language: language,
      });
      setSuccessMessage(
        `${msg} If this phone number is eligible, your account is ready—please sign in below.`,
      );
      setPassword("");
    } catch (err) {
      setError(extractApiError(err).detail);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-[#f5f5f5] relative flex flex-col justify-center px-4 pt-24 pb-12">
      <PublicNavbar />
      <div className="pointer-events-none fixed inset-0 kn-dot-grid opacity-45" aria-hidden="true" />
      <div className="pointer-events-none fixed inset-x-0 top-0 h-80 kn-ambient-glow" aria-hidden="true" />

      <div className="relative z-10 mx-auto w-full max-w-md space-y-6">
        <div>
          <Link
            to="/"
            aria-label="Back to home"
            className="inline-flex items-center gap-2 rounded-xl px-2.5 py-1.5 -ml-2.5 text-sm text-[#c9b8a0] hover:text-[#e8d5b7] hover:bg-white/[0.04] transition-colors duration-200"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>Back to home</span>
          </Link>
        </div>

        <div className="text-center space-y-2">
          <Link to="/" className="font-editorial text-xl font-medium text-[#f5f5f5]">
            Krishi<span className="text-[#c9b8a0]">Netra</span>
          </Link>
          <h1 className="font-editorial text-3xl font-medium text-[#f5f5f5]">
            Create your <em className="italic font-normal text-[#e8d5b7]">farmer account</em>
          </h1>
          <p className="text-sm text-[#a1a1aa]">
            Register with your mobile number and a strong passphrase.
          </p>
        </div>

        <GlassPanel gold>
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            {error && <AlertBanner tone="error" message={error} />}
            {successMessage && (
              <AlertBanner tone="success" title="Request processed" message={successMessage} />
            )}

            <Input
              id="reg-name"
              label="Full name"
              type="text"
              placeholder="Ramesh Gowda"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              required
            />
            <Input
              id="reg-phone"
              label="Phone number"
              type="tel"
              placeholder="+91 98765 43210"
              hint="Include country code if outside India, or 10-digit Indian mobile number."
              value={phoneNumber}
              onChange={(e) => setPhoneNumber(e.target.value)}
              required
            />
            <Input
              id="reg-password"
              label="Password"
              type="password"
              hint="Minimum 12 characters."
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            <Select
              id="reg-language"
              label="Preferred language"
              value={language}
              onChange={(e) => setLanguage(e.target.value as LanguageCode)}
            >
              <option value="en">English</option>
              <option value="kn">Kannada (ಕನ್ನಡ)</option>
            </Select>

            <Button type="submit" className="w-full" disabled={isSubmitting}>
              {isSubmitting ? "Creating account..." : "Register"}
            </Button>
          </form>
        </GlassPanel>

        <p className="text-center text-sm text-[#a1a1aa]">
          Already registered?{" "}
          <Link to="/login" className="font-medium text-[#e8d5b7] hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
