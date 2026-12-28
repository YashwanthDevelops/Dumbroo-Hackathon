import { CheckCircle2, Clock3, Cpu, Fingerprint, ShieldCheck, Wrench } from "lucide-react";
import type { AssignmentRecord } from "../types/civitas";
import type { MissionGraphNode } from "../types/missionControl";
import { BotSprite } from "./BotSprite";
import { AnswerText } from "./AnswerText";

export function RunDetails({node,task,assignments,stream}:{
  node:MissionGraphNode;task:AssignmentRecord|null;assignments:AssignmentRecord[];stream?:string;
}) {
  const receipt = task?.output_data?.model_work;
  const selected = task?.candidate_evaluations.find(c=>c.selected);
  const handle = task?.assigned_handle || selected?.handle;
  const tools = task?.required_tools ?? node.tools;
  const status = node.revoked ? "Revoked" : (task?.status ?? node.status).replaceAll("_"," ");
  const inputs = assignments.filter(a=>task?.depends_on.includes(a.task_key) || task?.depends_on.includes(a.assignment_id));
  const text = receipt?.answer || stream || task?.output_summary;
  const authorized = task?.submission_verified && !node.revoked;
  return <div className="run-details" key={node.id}>
    <div className="run-identity">
      <BotSprite seed={handle || node.label} size={58} state={status==="running"?"working":"idle"}/>
      <div><h2>{selected?.display_name || handle || node.label}</h2>
        <p>{handle ? "@"+handle.replace(/^@/,"") : node.node_type} · {status}</p>
      </div>
    </div>
    <section>
      <h3>Assignment</h3>
      <strong>{task?.title || node.label}</strong>
      <p>{task?.description || node.subtitle}</p>
      {inputs.length>0 && <p>Depends on {inputs.map(a=>a.title).join(", ")}</p>}
    </section>
    <section className="run-metrics">
      <div><CheckCircle2/>Status <b>{status}</b></div>
      {receipt && <>
        <div><Cpu/>Model <b>{receipt.model}</b></div>
        <div><Clock3/>Generation <b>{(receipt.latency_ms/1000).toFixed(2)} s</b></div>
        {receipt.prompt_tokens!=null && receipt.completion_tokens!=null &&
          <div><span/>Tokens <b>{receipt.prompt_tokens} in · {receipt.completion_tokens} out</b></div>}
      </>}
      {task && <>
        <div><Fingerprint/>Submission <b>{authorized ? "Verified" : node.revoked ? "Revoked" : "Unverified"}</b></div>
        <div><ShieldCheck/>Review <b>{task.review_verdict?.replaceAll("_"," ") || "No verdict"}</b></div>
      </>}
    </section>
    {text && <section><h3>{stream && !receipt ? "Live output" : "Output"}</h3><AnswerText text={text}/></section>}
    {task?.review_notes && <section><h3>Review notes</h3><p>{task.review_notes}</p></section>}
    {tools.length>0 && <section><h3>Tools</h3><div className="tool-tags">{tools.map(t=><span key={t}><Wrench size={13}/>{t.replaceAll("_"," ")}</span>)}</div>
      {receipt?.tool_summary && <p>{receipt.tool_summary}</p>}
    </section>}
    {task && task.candidate_evaluations.length>0 && <details>
      <summary>Why this bot?</summary>
      {task.candidate_evaluations.map(c=><div className="candidate" key={c.agent_id}>
        <strong>{c.display_name}{c.selected ? " · Selected":""}</strong>
        <p>{(c.exclusion_reasons.length?c.exclusion_reasons:c.reasons).join(" · ")}</p>
      </div>)}
    </details>}
    {task?.output_data && <details><summary>Execution data</summary>
      <pre>{JSON.stringify(task.output_data,null,2)}</pre></details>}
  </div>;
}
