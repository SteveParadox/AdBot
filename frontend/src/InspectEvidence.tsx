import { useState } from "react";
import { api } from "./api";
import { displayText } from "./agentDisplay";
import type { Inventory } from "./InventoryDelivery";

type Inspection = {
  scope: "recorded_evidence";
  status: "supported" | "contradicted" | "conflict" | "insufficient";
  evaluator_digest: string;
  steps: number[];
  as_of: number;
};

const labels = {
  supported: "The recorded evidence supports this statement.",
  contradicted: "The recorded evidence contradicts this statement.",
  conflict: "The observations disagree.",
  insufficient: "The recorded evidence does not settle this question.",
};

export function InspectEvidence({ id, token, digest, records }: {
  id: string; token: string; digest: string; records: Inventory["records"];
}) {
  const [selected, select] = useState(0);
  const [question, edit] = useState("");
  const [answer, show] = useState<Inspection | string>();
  const [pending, submit] = useState(false);

  if (!records.length) return null;
  return <details>
    <summary>Check recorded evidence</summary>
    <p>This check uses the observations saved with a delivered item. It cannot revisit the site or change the result.</p>
    <form onSubmit={async event => {
      event.preventDefault();
      if (pending || !question.trim() || !records[selected]) return;
      show(undefined);
      submit(true);
      try {
        const reply = await api<Inspection>("/agent/tasks/" + encodeURIComponent(id) + "/check-evidence", token, "POST", {
          evaluator_digest: digest, subject: records[selected].name, question: question.trim(),
        });
        if (reply.scope !== "recorded_evidence" || reply.evaluator_digest !== digest
          || !Object.hasOwn(labels, reply.status) || !Number.isFinite(reply.as_of)
          || !Array.isArray(reply.steps) || reply.steps.some(step => !Number.isSafeInteger(step) || step < 1))
          throw new Error("Missing evidence");
        show(reply);
      } catch {
        show("Unable to verify this question. Check the selected record and ask one yes or no question.");
      } finally {
        submit(false);
      }
    }}>
      <label>Delivered item
        <select value={selected} disabled={pending} onChange={event => {
          select(Number(event.currentTarget.value)); show(undefined);
        }}>
          {records.map((r,i) => <option key={i} value={i}>{displayText(r.name)}</option>)}
        </select>
      </label>
      <label>Yes or no question
        <input type="text" maxLength={500} minLength={4} required disabled={pending} autoComplete="off"
          value={question} onChange={event => { edit(event.currentTarget.value); show(undefined); }} />
      </label>
      <button type="submit" disabled={pending || !question.trim()}>{pending ? "Checking…" : "Check evidence"}</button>
    </form>
    <p role="status">{typeof answer === "string" ? answer : answer && <>
      {labels[answer.status]}{" "}Latest observation {new Date(answer.as_of * 1000).toLocaleString()}
      {!!answer.steps.length && " · Source steps " + answer.steps.join(", ")}
    </>}</p>
  </details>;
}
