import { CheckmarkFilled, WarningAltFilled, WarningFilled } from '@carbon/icons-react';
import type { OrderRisk } from '@/lib/selectors';

const LABEL: Record<OrderRisk, string> = {
  ok: 'On time',
  tight: 'Tight, under 3 minutes to spare',
  late: 'At risk, predicted after its promise',
  unknown: 'No estimate yet',
};

export function riskLabel(risk: OrderRisk): string {
  return LABEL[risk];
}

export function RiskIcon({ risk, size = 16 }: { risk: OrderRisk; size?: number }) {
  const label = LABEL[risk];
  if (risk === 'late') return <WarningFilled size={size} className="risk-icon risk-icon--late" aria-label={label} />;
  if (risk === 'tight') return <WarningAltFilled size={size} className="risk-icon risk-icon--tight" aria-label={label} />;
  if (risk === 'ok') return <CheckmarkFilled size={size} className="risk-icon risk-icon--ok" aria-label={label} />;
  return null;
}
