/**
 * Денежные значения по контракту — строки с фиксированной точностью ("2500.0000").
 * Для арифметики переводим в целые «десятитысячные рубля», чтобы не терять точность float.
 */
const SCALE = 10_000;

export function moneyToUnits(value: string): number {
  const [intPart = '0', fracPart = ''] = value.trim().split('.');
  const negative = intPart.startsWith('-');
  const frac = (fracPart + '0000').slice(0, 4);
  const units = Math.abs(Number.parseInt(intPart, 10)) * SCALE + Number.parseInt(frac, 10);
  return negative ? -units : units;
}

export function unitsToMoney(units: number): string {
  const sign = units < 0 ? '-' : '';
  const abs = Math.abs(Math.round(units));
  const int = Math.floor(abs / SCALE);
  const frac = String(abs % SCALE).padStart(4, '0');
  return `${sign}${int}.${frac}`;
}

const rubFormatter = new Intl.NumberFormat('ru-RU', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** "95.7500" → "95,75 ₽" */
export function formatRub(value: string, opts: { withSign?: boolean } = {}): string {
  const units = moneyToUnits(value);
  const text = rubFormatter.format(units / SCALE);
  return opts.withSign === false ? text : `${text} ₽`;
}

/** Компактная запись без копеек для лимитов: "2500.0000" → "2 500 ₽" */
export function formatRubShort(value: string): string {
  const units = moneyToUnits(value);
  return `${new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 }).format(units / SCALE)} ₽`;
}

/** Доля остатка 0..1 */
export function remainingRatio(remaining: string, limit: string): number {
  const l = moneyToUnits(limit);
  if (l <= 0) return 0;
  return Math.min(1, Math.max(0, moneyToUnits(remaining) / l));
}

export type QuotaTone = 'success' | 'warning' | 'danger';

/** Шкала из design-system.md §3.3: > 20 % — success, ≤ 20 % — warning, 0 — danger. */
export function quotaTone(ratio: number): QuotaTone {
  if (ratio <= 0) return 'danger';
  if (ratio <= 0.2) return 'warning';
  return 'success';
}
