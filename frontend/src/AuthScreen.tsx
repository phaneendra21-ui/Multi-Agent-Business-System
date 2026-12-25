import { FormEvent, useEffect, useState } from 'react';
import { ArrowRight, Compass, Eye, EyeOff, LoaderCircle, Lock, ShieldCheck } from 'lucide-react';

export type AuthUser = {
  id: number;
  email: string;
  display_name: string;
  role: string;
  preferences?: {
    default_analysis_mode: 'demo' | 'gemini';
  };
  created_at: string;
};

export type SessionInfo = {
  authenticated: boolean;
  needs_setup: boolean;
  allow_registration: boolean;
  user: AuthUser | null;
  csrf_token: string | null;
  reason?: string | null;
};

export default function AuthScreen({
  session,
  api,
  onAuthenticated,
}: {
  session: SessionInfo;
  api: (path: string, init?: RequestInit) => Promise<Response>;
  onAuthenticated: (user: AuthUser, csrfToken: string) => void;
}) {
  const canRegister = session.needs_setup || session.allow_registration;
  const [mode, setMode] = useState<'login' | 'register'>(session.needs_setup ? 'register' : 'login');
  const [displayName, setDisplayName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (session.needs_setup) setMode('register');
    else if (!canRegister && mode === 'register') setMode('login');
  }, [session.needs_setup, canRegister]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    const trimmedEmail = email.trim();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(trimmedEmail)) {
      setError('Enter a valid email address.');
      return;
    }
    if (mode === 'register') {
      if (displayName.trim().length < 2) {
        setError('Display name must be at least 2 characters.');
        return;
      }
      if (password.length < 8) {
        setError('Password must be at least 8 characters.');
        return;
      }
      if (password !== confirmPassword) {
        setError('Password and confirm password do not match.');
        return;
      }
    } else if (!password) {
      setError('Enter your password.');
      return;
    }

    setBusy(true);
    setError('');
    try {
      const path = mode === 'register' ? '/api/auth/register' : '/api/auth/login';
      const payload =
        mode === 'register'
          ? {
              display_name: displayName.trim(),
              email: trimmedEmail,
              password,
              confirm_password: confirmPassword,
            }
          : { email: trimmedEmail, password };
      const res = await api(path, { method: 'POST', body: JSON.stringify(payload) });
      const data = await res.json();
      setPassword('');
      setConfirmPassword('');
      onAuthenticated(data.user, data.csrf_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-shell">
      <div className="auth-card">
        <aside className="auth-brand">
          <div className="brand">
            <div className="brandmark">
              <Compass size={21} />
            </div>
            <div>
              <strong>Stratwise</strong>
              <span>DECISION INTELLIGENCE</span>
            </div>
          </div>
          <div className="auth-brand-copy">
            <div className="eyebrow">
              <ShieldCheck size={14} /> PRIVATE WORKSPACE
            </div>
            <h1>Decision intelligence for real venture choices.</h1>
            <p>
              Evaluate market opportunity, competition, unit economics, risks and strategic alternatives in a protected
              Stratwise workspace.
            </p>
          </div>
          <div className="auth-security-note">
            <Lock size={14} />
            <span>Sessions use server-validated HttpOnly cookies and CSRF protection.</span>
          </div>
        </aside>

        <section className="auth-form-panel">
          <div className="eyebrow muted">
            {session.needs_setup ? 'FIRST-RUN ACCOUNT SETUP' : mode === 'register' ? 'NEW ACCOUNT' : 'WORKSPACE ACCESS'}
          </div>
          <h2>
            {session.needs_setup
              ? 'Create your local owner account'
              : mode === 'register'
                ? 'Create a Stratwise account'
                : 'Sign in to Stratwise'}
          </h2>
          <p className="auth-subtitle">
            {session.needs_setup
              ? 'No user accounts exist yet. Create the first local account to protect this workspace.'
              : mode === 'register'
                ? 'Set up your credentials to access saved analyses and reports.'
                : 'Enter your email and password to open your Stratwise workspace.'}
          </p>

          {session.reason === 'expired' && (
            <div className="auth-notice" role="status">
              Your session has expired. Please sign in again.
            </div>
          )}

          {canRegister && !session.needs_setup && (
            <div className="intake-switch auth-switch" role="tablist" aria-label="Authentication mode">
              <button
                type="button"
                role="tab"
                aria-selected={mode === 'login'}
                className={mode === 'login' ? 'active' : ''}
                onClick={() => {
                  setMode('login');
                  setError('');
                }}
              >
                Sign in
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === 'register'}
                className={mode === 'register' ? 'active' : ''}
                onClick={() => {
                  setMode('register');
                  setError('');
                }}
              >
                Create account
              </button>
            </div>
          )}

          <form className="auth-form" noValidate onSubmit={submit}>
            {mode === 'register' && (
              <label>
                Display name
                <input
                  type="text"
                  autoComplete="name"
                  required
                  minLength={2}
                  maxLength={120}
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="e.g. Aarav Mehta"
                />
              </label>
            )}
            <label>
              Email address
              <input
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
              />
            </label>
            <label>
              Password
              <div className="password-field">
                <input
                  type={showPassword ? 'text' : 'password'}
                  autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
                  required
                  minLength={mode === 'register' ? 8 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === 'register' ? 'At least 8 characters' : 'Enter password'}
                />
                <button
                  type="button"
                  className="password-toggle"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  onClick={() => setShowPassword((v) => !v)}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            {mode === 'register' && (
              <label>
                Confirm password
                <div className="password-field">
                  <input
                    type={showConfirm ? 'text' : 'password'}
                    autoComplete="new-password"
                    required
                    minLength={8}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter password"
                  />
                  <button
                    type="button"
                    className="password-toggle"
                    aria-label={showConfirm ? 'Hide confirm password' : 'Show confirm password'}
                    onClick={() => setShowConfirm((v) => !v)}
                  >
                    {showConfirm ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </label>
            )}
            {error && (
              <p className="field-error" role="alert">
                {error}
              </p>
            )}
            <button type="submit" className="primary auth-submit" disabled={busy}>
              {busy ? (
                <>
                  <LoaderCircle size={16} className="spin" />{' '}
                  {mode === 'register' ? 'Creating account…' : 'Signing in…'}
                </>
              ) : (
                <>
                  {session.needs_setup
                    ? 'Create owner account'
                    : mode === 'register'
                      ? 'Create account'
                      : 'Sign in'}{' '}
                  <ArrowRight size={16} />
                </>
              )}
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
