import { clsx, type ClassValue } from 'clsx';

export function cn(...inputs: ClassValue[]): string {
  return clsx(inputs);
}

const timeFmt = new Intl.DateTimeFormat('ru-RU', { hour: '2-digit', minute: '2-digit' });
const dateFmt = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'short' });

/** Относительная подпись для списка истории: «14:05», «вчера», «28 нояб.» */
export function formatRelative(isoString: string, now = new Date()): string {
  const d = new Date(isoString);
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const t = d.getTime();
  if (t >= startOfToday) return timeFmt.format(d);
  if (t >= startOfToday - 86_400_000) return 'вчера';
  return dateFmt.format(d);
}

export function formatTime(isoString: string): string {
  return timeFmt.format(new Date(isoString));
}

export function isoNow(): string {
  return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
}
