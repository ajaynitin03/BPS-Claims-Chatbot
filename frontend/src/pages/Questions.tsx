import { useState } from "react";
import { api, useAction, useApi } from "../api";
import { ErrorNote, PageHead, State, when } from "../components/ui";

/** For supervisors: the questions employees asked that no approved KC could answer, most asked first. */
export default function Questions() {
  return (
    <>
      <PageHead title="Questions" subtitle="What employees asked that the Knowledge Center could not answer. The most asked show which article to write or fix first." />
      <Gaps />
    </>
  );
}

export function Gaps() {
  const [all, setAll] = useState(false);
  const { data, error, loading, reload } = useApi(`/chat/gaps${all ? "?handled=true" : ""}`);
  const action = useAction();
  async function mark(key: string, handled: boolean) {
    const r = await action.run(key, () => api("/chat/gaps/handled", { method: "POST", json: { key, handled } }));
    if (r) reload();
  }
  return (
    <section className="panel flush">
      <header className="pad">
        <h2>Questions the KCs could not answer</h2>
        <label className="check small"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Include handled</label>
      </header>
      <p className="small muted pad" style={{ margin: "0 24px 12px" }}>Each row is a question employees asked that no approved KC covered. The ones asked most often show which article to write or fix first.</p>
      <ErrorNote error={action.error} />
      <State loading={loading} error={error} empty={data && !data.gaps.length} emptyText="No unanswered questions. The KCs have covered everything asked so far.">
        {data && data.gaps.length > 0 && (
          <div className="table-wrap" tabIndex={0}><table>
            <thead><tr><th>Question</th><th>Asked</th><th>By</th><th>Last asked</th><th /></tr></thead>
            <tbody>{data.gaps.map((g: any) => (
              <tr key={g.key}>
                <td>{g.question}</td><td className="mono">{g.asked}×</td><td className="mono">{g.people} {g.people === 1 ? "person" : "people"}</td>
                <td className="small nowrap">{when(g.last_asked)}</td>
                <td className="right">{g.handled ? <button className="tiny" onClick={() => mark(g.key, false)}>Reopen</button> : <button className="tiny" disabled={action.busy === g.key} onClick={() => mark(g.key, true)}>Mark handled</button>}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </State>
    </section>
  );
}
