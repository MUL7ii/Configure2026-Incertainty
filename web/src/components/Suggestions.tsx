'use client';

import { useState } from 'react';
import { Button } from '@carbon/react';
import type { Snapshot } from '@/lib/contract';
import { noSuggestionNote, splitSuggestions, suggestionBenefit, suggestionSummary } from '@/lib/selectors';
import type { WhyTarget } from './WhyPanel';

interface Props {
  snapshot: Snapshot;
  onAccept: (id: string) => void;
  onDismiss: (id: string) => void;
  onWhy: (target: WhyTarget) => void;
}

export default function Suggestions({ snapshot, onAccept, onDismiss, onWhy }: Props) {
  const { suggestions } = snapshot;
  const [expanded, setExpanded] = useState(false);
  const { visible, hidden } = splitSuggestions(suggestions, expanded);

  return (
    <section className="suggestions" aria-labelledby="suggestions-title">
      <div className="rail__head">
        <h2 id="suggestions-title" className="rail__title">
          Suggestions
        </h2>
        {suggestions.length > 0 && <span className="rail__count">{suggestions.length}</span>}
      </div>

      {suggestions.length === 0 ? (
        <p className="rail__calm">{noSuggestionNote(snapshot)}</p>
      ) : (
        <ul className="suggestions__list">
          {visible.map((s) => (
            <li key={s.suggestion_id} className="suggestion">
              <p className="suggestion__summary">{suggestionSummary(s)}</p>
              <p className="suggestion__saves">
                <strong>{suggestionBenefit(s)}</strong>
                {s.moves.length > 1 && s.saves_s >= 60 ? ` across ${s.moves.length} orders` : ''}
              </p>
              <div className="suggestion__actions">
                <Button size="sm" kind="primary" onClick={() => onAccept(s.suggestion_id)}>
                  Accept
                </Button>
                <Button size="sm" kind="ghost" onClick={() => onDismiss(s.suggestion_id)}>
                  Dismiss
                </Button>
                <button
                  type="button"
                  className="cds--link why-link"
                  onClick={() => onWhy({ kind: 'suggestion', id: s.suggestion_id })}
                >
                  Why?
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {(hidden > 0 || expanded) && suggestions.length > 3 && (
        <button type="button" className="cds--link rail__more" aria-expanded={expanded} onClick={() => setExpanded((v) => !v)}>
          {expanded ? 'Show fewer' : `+${hidden} more`}
        </button>
      )}
    </section>
  );
}
