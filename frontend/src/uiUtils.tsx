import type { LucideIcon } from 'lucide-react';

export type ApiFn = (path: string, init?: RequestInit) => Promise<Response>;

const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');

export function apiUrl(path: string): string {
  return API_BASE + (path.startsWith('/') ? path : '/' + path);
}

export function DataBadge({ label, variant }: { label: string; variant?: string }) {
  const cls = (variant || label).toLowerCase().replace(/\s+/g, '_');
  const display = label.replace(/_/g, ' ');
  return <span className={`sw-badge ${cls}`}>{display}</span>;
}

export function fmtCurrency(value: number | null | undefined, currency = 'INR'): string {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return '—';
  try {
    return new Intl.NumberFormat(currency === 'INR' ? 'en-IN' : 'en-US', {
      style: 'currency',
      currency,
      maximumFractionDigits: Math.abs(value) >= 100 ? 0 : 2,
    }).format(value);
  } catch {
    return `${currency} ${value}`;
  }
}

export function fmtDate(raw: string | null | undefined): string {
  if (!raw) return 'Not supplied';
  const d = new Date(raw.length === 10 ? raw + 'T00:00:00' : raw);
  if (Number.isNaN(d.getTime())) return raw;
  return d.toLocaleDateString('en-IN', { year: 'numeric', month: 'short', day: 'numeric' });
}

export function EmptyPanel({
  icon: Icon,
  title,
  text,
  action,
}: {
  icon: LucideIcon;
  title: string;
  text: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="sw-empty">
      <Icon size={22} color="#707882" />
      <b>{title}</b>
      <p>{text}</p>
      {action}
    </div>
  );
}
