import type { Rider } from '@/lib/contract';
import { loadPercent } from '@/lib/selectors';

function Bar({ used, cap, unit, name }: { used: number; cap: number; unit: string; name: string }) {
  const pct = loadPercent(used, cap);
  const over = used > cap;
  const text = `${Math.round(used * 10) / 10}/${cap} ${unit}`;
  return (
    <div
      className={`load__item${over ? ' load__item--over' : ''}`}
      role="meter"
      aria-label={`${name} load`}
      aria-valuemin={0}
      aria-valuemax={cap}
      aria-valuenow={used}
      aria-valuetext={`${text}, ${pct}% of capacity`}
    >
      <span className="load__track">
        <span className="load__fill" style={{ width: `${Math.min(pct, 100)}%` }} />
      </span>
      <span className="load__text">{text}</span>
    </div>
  );
}

export default function LoadBars({ rider }: { rider: Rider }) {
  return (
    <div className="load">
      <Bar used={rider.load_kg} cap={rider.cap_kg} unit="kg" name="Weight" />
      <Bar used={rider.load_l} cap={rider.cap_l} unit="L" name="Volume" />
    </div>
  );
}
