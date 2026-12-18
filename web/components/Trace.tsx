import type { Turn } from '@/hooks/useAgent';
import { badge, truncate } from '@/lib/text';

export function Trace({ turns }: { turns: Turn[] }) {
  if (turns.length === 0) {
    return <p className="empty">Send a message and the tools the agent calls show up here: the arguments it chose, and what each tool returned.</p>;
  }
  return (
    <div className="trace">
      {turns.map(turn => (
        <div className="turn" key={turn.n}>
          <div className="turn-q">
            Turn {turn.n} · {turn.model} · <b>“{truncate(turn.user)}”</b>
          </div>
          {turn.steps.length === 0 ? (
            <div className="no-tool">No tool needed: the planner answered or asked for missing details.</div>
          ) : (
            turn.steps.map((s, i) => {
              const b = badge(s.result);
              return (
                <details className="step-card" key={i} open={i === turn.steps.length - 1}>
                  <summary>
                    <span className="tool">{s.tool}</span>
                    <span className={`badge ${b.kind}`}>{b.label}</span>
                  </summary>
                  <pre>{`args   ${JSON.stringify(s.args, null, 1)}\nresult ${JSON.stringify(s.result, null, 1)}`}</pre>
                </details>
              );
            })
          )}
        </div>
      ))}
    </div>
  );
}
