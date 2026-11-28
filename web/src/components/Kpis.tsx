import { Tooltip } from '@carbon/react';
import { WarningFilled, Information, WarningAltFilled } from '@carbon/icons-react';
import type { Snapshot } from '@/lib/contract';
import { kpiTiles } from '@/lib/selectors';

function Definition({ label, text }: { label: string; text: string }) {
  return (
    <Tooltip label={text} align="bottom-left" enterDelayMs={100}>
      <button type="button" className="kpi__info" aria-label={`What does ${label} mean?`}>
        <Information size={16} />
      </button>
    </Tooltip>
  );
}

function Tile({
  title,
  definition,
  children,
}: {
  title: string;
  definition: string;
  children: React.ReactNode;
}) {
  return (
    <section className="kpi" aria-label={title}>
      <header className="kpi__head">
        <h2 className="kpi__title">{title}</h2>
        <Definition label={title} text={definition} />
      </header>
      {children}
    </section>
  );
}

export default function Kpis({ snapshot }: { snapshot: Snapshot | null }) {
  if (!snapshot) {
    return (
      <div className="kpis" aria-busy="true">
        {['On-time', 'At-risk orders', 'Riders', 'Overloaded'].map((t) => (
          <div key={t} className="kpi kpi--skeleton">
            <span className="kpi__title">{t}</span>
            <span className="kpi__value">--</span>
          </div>
        ))}
      </div>
    );
  }
  const t = kpiTiles(snapshot);

  return (
    <div className="kpis">
      <Tile
        title="On-time"
        definition="Share of delivered orders that arrived within their promise."
      >
        <p className="kpi__value">{t.onTime.value}</p>
        <p className="kpi__sub">{t.onTime.comparison ?? `${snapshot.kpis.delivered} orders delivered`}</p>
      </Tile>

      <Tile
        title="At-risk orders"
        definition="Open orders whose predicted arrival falls after their promise."
      >
        <p className="kpi__value">
          {t.atRisk.value}
          {t.atRisk.tone === 'warning' && <WarningFilled size={20} className="kpi__flag kpi__flag--late" aria-label="Needs attention" />}
        </p>
        <p className="kpi__sub">{t.atRisk.detail}</p>
      </Tile>

      <Tile
        title="Riders"
        definition="Riders on shift. Active are carrying orders, idle are waiting at the hub, stuck have stopped moving."
      >
        <p className="kpi__value">{t.riders.value}</p>
        <p className="kpi__sub kpi__parts">
          {t.riders.parts.map((p) => (
            <span key={p.label} className={p.label === 'Stuck' && p.value > 0 ? 'kpi__part kpi__part--bad' : 'kpi__part'}>
              {p.label === 'Stuck' && p.value > 0 && <WarningFilled size={12} aria-hidden="true" />}
              <strong>{p.value}</strong> {p.label.toLowerCase()}
            </span>
          ))}
        </p>
      </Tile>

      <Tile
        title="Overloaded"
        definition="Riders carrying more weight or volume than their vehicle capacity."
      >
        <p className="kpi__value">
          {t.overloaded.value}
          {t.overloaded.tone === 'warning' && (
            <WarningAltFilled size={20} className="kpi__flag kpi__flag--tight" aria-label="Needs attention" />
          )}
        </p>
        <p className="kpi__sub">{t.overloaded.detail}</p>
      </Tile>
    </div>
  );
}
