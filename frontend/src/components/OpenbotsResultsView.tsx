import { AnswerText, FinalAnswer, answerBody } from "./AnswerText";
import { useMemo, useState } from "react";
import {
  ArrowUpDown,
  ArrowLeft, ChevronLeft, ChevronRight,
  Download,
  ExternalLink,
  History,
  Printer,
  RefreshCw,
} from "lucide-react";
import { missionControlApi } from "../api/missionControlClient";
import type { MissionControlState } from "../types/missionControl";
import { BotSprite } from "./BotSprite";

interface OpenbotsResultsViewProps {
  state: MissionControlState;
  onInspectBot: (agentLabel: string) => void;
  onReturnToCanvas: () => void;
  onRefresh: () => void;
}

type PreviewFormat = "markdown" | "json" | "csv";

export function OpenbotsResultsView({
  state,
  onInspectBot,
  onReturnToCanvas,
  onRefresh,
}: OpenbotsResultsViewProps) {
  const [sortAsc, setSortAsc] = useState(true);
  const [previewFmt, setPreviewFmt] = useState<PreviewFormat>("markdown");
  const [snapshotError,setSnapshotError] = useState("");
  const [snapshotting, setSnapshotting] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyIdx, setHistoryIdx] = useState(
    Math.max(0, state.timeline.length - 1),
  );

  const isStopped = Boolean(state.stopped_at || state.mission.status === "stopped");
  const isFailed = state.mission.status === "failed";
  const latestArtifact = state.artifacts[0] ?? null;

  const reviewedAssignments = useMemo(
    () =>
      state.assignments.filter(
        (a) => a.status === "completed" || a.status === "reviewed",
      ),
    [state.assignments],
  );

  const unresolvedAssignments = useMemo(
    () =>
      state.assignments.filter(
        (a) => a.status !== "completed" && a.status !== "reviewed",
      ),
    [state.assignments],
  );

  const sortedFindings = useMemo(() => {
    const list = latestArtifact?.findings ?? [];
    return [...list].sort((a, b) =>
      sortAsc
        ? a.label.localeCompare(b.label)
        : b.label.localeCompare(a.label),
    );
  }, [latestArtifact, sortAsc]);

  const handleSnapshot = async () => {
    if (snapshotting) return;
    setSnapshotting(true);
    setSnapshotError("");
    try {
      await missionControlApi.snapshotArtifact(state.mission.mission_id);
      onRefresh();
    } catch (error) {
      setSnapshotError(error instanceof Error ? error.message : "Unable to save the report.");
    } finally {
      setSnapshotting(false);
    }
  };

  const timeline = state.timeline;
  const currentEvent = timeline[Math.min(historyIdx, Math.max(0, timeline.length - 1))];

  const {mission} = state;
  const complete = mission.status === "completed";
  const time = (value:string) => new Date(value).toLocaleString(undefined,{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"});
  const display = (value:unknown) => value == null ? "Unavailable" : typeof value === "object" ? JSON.stringify(value) : String(value);
  const verified = reviewedAssignments.filter(a=>a.submission_verified).length;
  const status = isStopped ? "Stopped" : isFailed ? "Failed" : mission.status.replaceAll("_"," ");
  const showAnswer = !!mission.final_synthesis && complete;
  const findingTable = <div className="brief-findings">
    <div><button onClick={()=>setSortAsc(v=>!v)}>Finding <ArrowUpDown size={13}/></button><span>Value</span><span>Source</span></div>
    {sortedFindings.map(f=><div key={f.finding_id}>
      <span>{f.label}</span><strong>{display(f.value)} {f.unit}</strong><span>{f.source_ref}</span>
    </div>)}
  </div>;

  return <div className="brief-scroll">
    <article className="mission-brief">
      <nav aria-label="Report actions">
        <button onClick={onReturnToCanvas} aria-label="Return to live canvas"><ArrowLeft size={16}/>Canvas</button>
        <button aria-pressed={historyOpen} onClick={()=>{setHistoryOpen(!historyOpen);setHistoryIdx(Math.max(0,timeline.length-1));}}>
          <History size={16}/>Decision history
        </button>
        <button onClick={()=>window.print()} title="Print report" aria-label="Print report"><Printer size={16}/></button>
      </nav>
      {historyOpen && <section className="brief-history" aria-label="Decision history">
        <div><button aria-label="Previous event" disabled={historyIdx<=0} onClick={()=>setHistoryIdx(i=>i-1)}><ChevronLeft size={17}/></button>
          <input aria-label="Decision history scrubber" type="range" min={0} max={Math.max(0,timeline.length-1)}
            value={historyIdx} onChange={e=>setHistoryIdx(Number(e.target.value))}/>
          <button aria-label="Next event" disabled={historyIdx>=timeline.length-1} onClick={()=>setHistoryIdx(i=>i+1)}><ChevronRight size={17}/></button>
        </div>
        {currentEvent ? <><small>{time(currentEvent.created_at)} · {currentEvent.actor}</small><p>{currentEvent.summary}</p></> : <p>No events recorded.</p>}
      </section>}
      <header className="brief-head">
        <div><span>{status}</span><span>{time(mission.updated_at)}</span></div>
        <h1>{mission.title}</h1>
        {mission.objective.trim() !== mission.title.trim() && <p>{mission.objective}</p>}
      </header>
      <div className="brief-layout">
        <main>
          {showAnswer && <section aria-label="Final output">
            <h2>Summary</h2>
            <FinalAnswer state={state} text={mission.final_synthesis!}/>
          </section>}
          {!complete && <section role="status">
            <h2>{isStopped ? "Work stopped" : isFailed ? "Run interrupted" : "Work in progress"}</h2>
            <p>{isStopped ? "This report covers work recorded before the stop." : isFailed ?
              "Review the unfinished assignments before using these results." :
              state.pending_proposals.length ? "A specialist needs your approval on the canvas." : "The team has not submitted a final answer yet."}</p>
          </section>}
          {unresolvedAssignments.length>0 && <section>
            <h2>Open questions</h2>
            {unresolvedAssignments.map(task=><div className="brief-open" key={task.assignment_id}>
              <div><strong>{task.title}</strong><span>{task.status.replaceAll("_"," ")}</span></div>
              {(task.refusal_reason || task.review_notes) && <p>{task.refusal_reason || task.review_notes}</p>}
            </div>)}
          </section>}
          {sortedFindings.length>0 && <section><h2>Evidence</h2>{findingTable}</section>}
          {reviewedAssignments.length>0 && <section>
            <h2>Contributions</h2>
            {reviewedAssignments.map(task=><button className="brief-contributor" key={task.assignment_id}
              disabled={!task.assigned_handle} onClick={()=>task.assigned_handle && onInspectBot(task.assigned_handle)}>
              <BotSprite seed={task.assigned_handle || task.kind} size={32}/>
              <span><strong>{task.title}</strong><small>{task.assigned_handle || "Unassigned"} · {task.review_verdict?.replaceAll("_"," ") || (task.submission_verified ? "Submission verified" : "Awaiting verification")}</small></span>
              {task.assigned_handle && <ExternalLink size={15}/>}
            </button>)}
          </section>}
        </main>
        <aside>
          <h2>Run details</h2>
          <dl>
            <div><dt>Model</dt><dd>{mission.interpretation_model || state.source_mode_label}</dd></div>
            <div><dt>Elapsed</dt><dd>{(state.elapsed_ms/1000).toLocaleString(undefined,{maximumFractionDigits:1})} s</dd></div>
            <div><dt>Completed</dt><dd>{reviewedAssignments.length} of {state.assignments.length}</dd></div>
            <div><dt>Verified</dt><dd>{verified} of {reviewedAssignments.length}</dd></div>
            <div><dt>Credits used</dt><dd>{mission.budget_used} of {mission.constraints.budget_limit}</dd></div>
            <div><dt>Plan</dt><dd>v{mission.plan_version}</dd></div>
          </dl>
          {latestArtifact ? <>
            <h2>Export</h2>
            <div className="brief-export">
              <div className="brief-format-group" role="group" aria-label="Report format">
                {(["markdown", "csv", "json"] as const).map((fmt) => (
                  <button
                    key={fmt}
                    type="button"
                    aria-pressed={previewFmt === fmt}
                    onClick={() => setPreviewFmt(fmt)}
                  >
                    {fmt === "markdown" ? "MD" : fmt.toUpperCase()}
                  </button>
                ))}
              </div>
              <a download href={missionControlApi.downloadArtifactUrl(mission.mission_id,latestArtifact.artifact_id,previewFmt)}
                aria-label={"Download "+previewFmt} title={"Download "+previewFmt}><Download size={16}/><span>Download</span></a>
            </div>
            <small>Version {latestArtifact.version} · {latestArtifact.acceptance_status}</small>
          </> : !isStopped && <button type="button" className="brief-snapshot-btn" disabled={snapshotting} onClick={()=>void handleSnapshot()}><RefreshCw size={15}/>{snapshotting?"Saving...":"Save snapshot"}</button>}
          {snapshotError && <p role="alert">{snapshotError}</p>}
        </aside>
      </div>
      {latestArtifact && <details className="brief-document">
        <summary>View {previewFmt==="markdown" ? "full report" : previewFmt.toUpperCase()+" preview"}</summary>
        {previewFmt==="markdown" ? <AnswerText text={answerBody(latestArtifact.content) || mission.final_synthesis || "No report text available."}/> :
          previewFmt==="csv" ? sortedFindings.length?findingTable:<p>No structured findings.</p> :
          <pre>{JSON.stringify(latestArtifact,null,2)}</pre>}
      </details>}
    </article>
  </div>;
}
