import { FormEvent, useEffect, useState } from 'react';
import { Check, Eye, EyeOff, KeyRound, LoaderCircle, Settings, Shield, User as UserIcon, X } from 'lucide-react';
import type { AuthUser } from './AuthScreen';

export type AccountTab = 'profile' | 'settings' | 'password';

type ProfileData = AuthUser & {
  active_sessions: number;
  current_session_expires_at: string;
};

export default function AccountModal({
  tab,
  user,
  geminiConfigured,
  canRevertLegacy = false,
  api,
  onTabChange,
  onUserUpdated,
  onLegacyChanged,
  onClose,
}: {
  tab: AccountTab;
  user: AuthUser;
  geminiConfigured: boolean;
  canRevertLegacy?: boolean;
  api: (path: string, init?: RequestInit) => Promise<Response>;
  onTabChange: (tab: AccountTab) => void;
  onUserUpdated: (user: AuthUser) => void;
  onLegacyChanged?: () => void;
  onClose: () => void;
}) {
  const [profile, setProfile] = useState<ProfileData | null>(null);
  const [loading, setLoading] = useState(true);
  const [displayName, setDisplayName] = useState(user.display_name);
  const [defaultMode, setDefaultMode] = useState<'demo' | 'gemini'>(
    user.preferences?.default_analysis_mode === 'gemini' && geminiConfigured ? 'gemini' : 'demo',
  );
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    api('/api/account/profile')
      .then((r) => r.json())
      .then((data: ProfileData) => {
        if (!active) return;
        setProfile(data);
        setDisplayName(data.display_name);
        setDefaultMode(data.preferences?.default_analysis_mode === 'gemini' && geminiConfigured ? 'gemini' : 'demo');
        onUserUpdated(data);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Could not load profile');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  function switchTab(next: AccountTab) {
    setError('');
    setSuccess('');
    onTabChange(next);
  }

  async function saveProfile(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    const trimmed = displayName.trim();
    if (trimmed.length < 2) {
      setError('Display name must be at least 2 characters.');
      return;
    }
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const updated: ProfileData = await api('/api/account/profile', {
        method: 'PATCH',
        body: JSON.stringify({ display_name: trimmed }),
      }).then((r) => r.json());
      setProfile(updated);
      setDisplayName(updated.display_name);
      onUserUpdated(updated);
      setSuccess('Profile updated.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update profile');
    } finally {
      setBusy(false);
    }
  }

  async function saveSettings(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const updated: ProfileData = await api('/api/account/settings', {
        method: 'PATCH',
        body: JSON.stringify({ default_analysis_mode: defaultMode }),
      }).then((r) => r.json());
      setProfile(updated);
      onUserUpdated(updated);
      setSuccess('Account settings saved.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save settings');
    } finally {
      setBusy(false);
    }
  }

  async function revokeOthers() {
    if (busy) return;
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const res = await api('/api/account/sessions/revoke-others', { method: 'POST' }).then((r) => r.json());
      setProfile((prev) => (prev ? { ...prev, active_sessions: res.active_sessions } : prev));
      setSuccess(
        res.revoked_other_sessions > 0
          ? `Signed out ${res.revoked_other_sessions} other session(s).`
          : 'No other active sessions were found.',
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not revoke other sessions');
    } finally {
      setBusy(false);
    }
  }

  async function revertLegacyClaim() {
    if (busy) return;
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const res = await api('/api/account/legacy-records/unclaim', { method: 'POST' }).then((r) => r.json());
      setSuccess(
        `Reverted legacy claim (${res.reverted.analyses} analyses, ${res.reverted.businesses} businesses returned to unclaimed status).`,
      );
      onLegacyChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not revert legacy claim');
    } finally {
      setBusy(false);
    }
  }

  async function submitPassword(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!currentPassword) {
      setError('Enter your current password.');
      return;
    }
    if (newPassword.length < 8) {
      setError('New password must be at least 8 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.');
      return;
    }
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const res = await api('/api/account/password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          confirm_password: confirmPassword,
        }),
      }).then((r) => r.json());
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setProfile((prev) => (prev ? { ...prev, active_sessions: 1 } : prev));
      setSuccess(
        res.revoked_other_sessions > 0
          ? `Password updated. ${res.revoked_other_sessions} other session(s) signed out.`
          : 'Password updated.',
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update password');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && !busy && onClose()}>
      <section className="modal account-dialog" role="dialog" aria-modal="true" aria-label="Account management">
        <div className="modal-head">
          <div>
            <div className="eyebrow muted">ACCOUNT</div>
            <h2>{profile?.display_name || user.display_name}</h2>
            <small className="subtle-note">{user.email}</small>
          </div>
          <button type="button" className="icon-button" aria-label="Close" disabled={busy} onClick={onClose}>
            <X size={18} />
          </button>
        </div>

        <div className="intake-switch" role="tablist" aria-label="Account sections">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'profile'}
            className={tab === 'profile' ? 'active' : ''}
            onClick={() => switchTab('profile')}
          >
            <UserIcon size={13} /> My Profile
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'settings'}
            className={tab === 'settings' ? 'active' : ''}
            onClick={() => switchTab('settings')}
          >
            <Settings size={13} /> Account Settings
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'password'}
            className={tab === 'password' ? 'active' : ''}
            onClick={() => switchTab('password')}
          >
            <KeyRound size={13} /> Change Password
          </button>
        </div>

        {loading && <p className="subtle-note">Loading account details…</p>}
        {error && (
          <p className="field-error" role="alert">
            {error}
          </p>
        )}
        {success && (
          <p className="account-success" role="status">
            <Check size={14} /> {success}
          </p>
        )}

        {tab === 'profile' && (
          <form className="account-form" noValidate onSubmit={saveProfile}>
            <label>
              Display name
              <input
                type="text"
                required
                minLength={2}
                maxLength={120}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
              />
            </label>
            <div className="account-meta-grid">
              <div>
                <small>Email</small>
                <b>{user.email}</b>
              </div>
              <div>
                <small>Workspace role</small>
                <b>{user.role}</b>
              </div>
              <div>
                <small>Member since</small>
                <b>{new Date(user.created_at).toLocaleDateString()}</b>
              </div>
            </div>
            <div className="modal-actions">
              <button
                type="button"
                className="outline"
                disabled={busy}
                onClick={() => {
                  setDisplayName(profile?.display_name || user.display_name);
                  setError('');
                  setSuccess('');
                  onClose();
                }}
              >
                Cancel
              </button>
              <button type="submit" className="primary" disabled={busy || loading}>
                {busy ? <LoaderCircle size={15} className="spin" /> : null} Save profile
              </button>
            </div>
          </form>
        )}

        {tab === 'settings' && (
          <form className="account-form" onSubmit={saveSettings}>
            <label>
              Default analysis mode
              <select
                value={defaultMode}
                onChange={(e) => setDefaultMode(e.target.value as 'demo' | 'gemini')}
              >
                <option value="demo">Demo mode (offline deterministic)</option>
                <option value="gemini" disabled={!geminiConfigured}>
                  Gemini mode{!geminiConfigured ? ' (server key required)' : ''}
                </option>
              </select>
            </label>
            <div className="account-session-box">
              <div>
                <Shield size={15} />
                <div>
                  <b>Active sessions: {profile?.active_sessions ?? '—'}</b>
                  <small>
                    Current session expires{' '}
                    {profile?.current_session_expires_at
                      ? new Date(profile.current_session_expires_at).toLocaleString()
                      : 'on schedule'}
                    .
                  </small>
                </div>
              </div>
              <button
                type="button"
                className="outline"
                disabled={busy || (profile?.active_sessions ?? 1) <= 1}
                onClick={revokeOthers}
              >
                Sign out other sessions
              </button>
            </div>
            {user.role === 'owner' && canRevertLegacy && (
              <div className="account-session-box">
                <div>
                  <Shield size={15} />
                  <div>
                    <b>Legacy record ownership</b>
                    <small>Pre-authentication records were claimed to your owner account.</small>
                  </div>
                </div>
                <button type="button" className="outline" disabled={busy} onClick={revertLegacyClaim}>
                  Revert last claim
                </button>
              </div>
            )}
            <p className="subtle-note">
              Unsupported in this build: currency is fixed to INR; email address changes and email notifications are
              unavailable without an email provider.
            </p>
            <div className="modal-actions">
              <button type="button" className="outline" disabled={busy} onClick={onClose}>
                Cancel
              </button>
              <button type="submit" className="primary" disabled={busy || loading}>
                {busy ? <LoaderCircle size={15} className="spin" /> : null} Save settings
              </button>
            </div>
          </form>
        )}

        {tab === 'password' && (
          <form className="account-form" noValidate onSubmit={submitPassword}>
            <label>
              Current password
              <div className="password-field">
                <input
                  type={showCurrent ? 'text' : 'password'}
                  autoComplete="current-password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                />
                <button
                  type="button"
                  className="password-toggle"
                  aria-label={showCurrent ? 'Hide current password' : 'Show current password'}
                  onClick={() => setShowCurrent((v) => !v)}
                >
                  {showCurrent ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            <label>
              New password
              <div className="password-field">
                <input
                  type={showNew ? 'text' : 'password'}
                  autoComplete="new-password"
                  required
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="At least 8 characters"
                />
                <button
                  type="button"
                  className="password-toggle"
                  aria-label={showNew ? 'Hide new password' : 'Show new password'}
                  onClick={() => setShowNew((v) => !v)}
                >
                  {showNew ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            <label>
              Confirm new password
              <div className="password-field">
                <input
                  type={showConfirm ? 'text' : 'password'}
                  autoComplete="new-password"
                  required
                  minLength={8}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />
                <button
                  type="button"
                  className="password-toggle"
                  aria-label={showConfirm ? 'Hide confirm new password' : 'Show confirm new password'}
                  onClick={() => setShowConfirm((v) => !v)}
                >
                  {showConfirm ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            <div className="modal-actions">
              <button
                type="button"
                className="outline"
                disabled={busy}
                onClick={() => {
                  setCurrentPassword('');
                  setNewPassword('');
                  setConfirmPassword('');
                  onClose();
                }}
              >
                Cancel
              </button>
              <button type="submit" className="primary" disabled={busy}>
                {busy ? <LoaderCircle size={15} className="spin" /> : null} Update password
              </button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}
