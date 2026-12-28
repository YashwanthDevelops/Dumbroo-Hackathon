import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

export function AnswerText({text}: {text:string}) {
  return <div className="ob-prose">
    <Markdown remarkPlugins={[remarkGfm]} skipHtml components={{
      img: ({alt}) => <span>{alt}</span>,
      a: ({href,children}) => <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
    }}>{text}</Markdown>
  </div>;
}

export function answerBody(text: string) {
  return text.replace(/^Mission completed \(plan v\d+, scope: [^\n]+\n/gm, "").trim();
}

import type { MissionControlState } from "../types/missionControl";

export function FinalAnswer({ state, text }: {state: MissionControlState; text: string}) {
  const submitted = state.assignments.filter(task =>
    task.submission_verified && ["completed", "reviewed", "accepted"].includes(task.status)
    && task.output_data?.model_work?.answer?.trim());
  const synthesis = submitted.find(task => task.kind === "synthesize") ??
    submitted.find(task => task.scope_tag === "review:general" && task.review_verdict === "approved");
  if (synthesis) return <AnswerText text={synthesis.output_data!.model_work!.answer}/>;
  const contributions = submitted.filter(task => !["coordinate","verify"].includes(task.kind));
  const answers = contributions.length ? contributions : submitted;
  if (answers.length) return <div className="space-y-5">
    {answers.map(task => <section key={task.assignment_id}>
      {answers.length > 1 && <h3 className="mb-2 font-semibold">{task.title}</h3>}
      <AnswerText text={task.output_data!.model_work!.answer}/>
    </section>)}
  </div>;
  const artifact = state.artifacts[0];
  if (artifact?.acceptance_status === "verified" && artifact.findings.length) {
    return <dl className="space-y-3">{artifact.findings.map(f =>
      <div key={f.finding_id}>
        <dt className="text-sm text-[var(--ob-sub)]">{f.label}</dt>
        <dd className="break-words text-base font-medium">{typeof f.value === "object" ? JSON.stringify(f.value) : String(f.value)} {f.unit}</dd>
      </div>)}</dl>;
  }
  return <AnswerText text={answerBody(text)}/>;
}
