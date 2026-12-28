import { PanelDivider } from "./PanelDivider";
import { RunDetails } from "./RunDetails";
import { AnswerText, answerBody, FinalAnswer } from "./AnswerText";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Columns2, Workflow, MessageCircle, FileText, ArrowUp,
  Pause,
  Play,
  RefreshCw,

  ShieldOff,
  Square,
  UserX,
  X,
} from "lucide-react";
import { civitasApi } from "../api/civitasClient";
import { missionControlApi } from "../api/missionControlClient";
import { useCivitasStore } from "../store/useCivitasStore";
import { useOpenbotsStore } from "../store/useOpenbotsStore";
import type { MissionControlState } from "../types/missionControl";
import { BotSprite } from "./BotSprite";
import {
  OpenbotsLiveCanvas,
  type CanvasViewport,
} from "./OpenbotsLiveCanvas";
import { OpenbotsResultsView } from "./OpenbotsResultsView";

type WorkspaceLayout = "split" | "canvas" | "chat" | "results";
type RightTab = "chat" | "inspector" | "logs";

export function OpenbotsMissionWorkspace() {
  const { refreshAgents } = useCivitasStore();
  const { activeMissionId, activeMissionDetail, missions, launchError } = useOpenbotsStore();
  const missionId = activeMissionId ?? missions[0]?.mission_id ?? null;

  const [state, setState] = useState<MissionControlState | null>(null);
  const [loading, setLoading] = useState(false);
  const [connStatus, setConnStatus] = useState<"live" | "stale" | "error">("live");
  const [error, setError] = useState<string | null>(null);

  const [layout, setLayout] = useState<WorkspaceLayout>(() => window.innerWidth < 768 ? "chat" : "split");

  const [rightTab, setRightTab] = useState<RightTab>("chat");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [viewport, setViewport] = useState<CanvasViewport>({ x: 0, y: 0, scale: 1 });
  const [followActive, setFollowActive] = useState(true);
  const [followUpDraft, setFollowUpDraft] = useState("");
  const [sendingFollowUp, setSendingFollowUp] = useState(false);
  const followUpRef = useRef<HTMLTextAreaElement | null>(null);
  const clarificationRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    for (const [el, minH, maxH] of [
      [followUpRef.current, 32, 220],
      [clarificationRef.current, 64, 200],
    ] as const) {
      if (!el) continue;
      el.style.height = "auto";
      const next = Math.min(el.scrollHeight, maxH);
      el.style.height = `${Math.max(minH, next)}px`;
      el.style.overflowY = el.scrollHeight > maxH ? "auto" : "hidden";
    }
  }, [followUpDraft, layout, rightTab]);

  const [pendingAction, setPendingAction] = useState<string | null>(null);
  const [stopConfirmOpen, setStopConfirmOpen] = useState(false);
  const [proposalNotice, setProposalNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!proposalNotice) return;
    const timer = window.setTimeout(()=>setProposalNotice(null), 3200);
    return () => window.clearTimeout(timer);
  }, [proposalNotice]);

  const handleDecideProposal = async (
    proposalId: string,
    decision: "approve" | "reject",
  ) => {
    if (!missionId || pendingAction) return;
    setPendingAction(`proposal-${proposalId}`);
    setError(null);
    try {
      await civitasApi.decideProposal(missionId, proposalId, {
        decision,
        idempotency_key: `${proposalId}-${decision}`,
      });
      await Promise.all([loadState(missionId), refreshAgents()]);
      setProposalNotice(
        decision === "approve"
          ? "Specialist approved."
          : "Request declined.",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setPendingAction(null);
    }
  };

  const handlePromoteSpecialist = async (agentId: string) => {
    if (!missionId || pendingAction) return;
    setPendingAction(`promote-${agentId}`);
    setError(null);
    try {
      await civitasApi.promoteSpecialist(
        missionId,
        agentId,
        "Explicitly promoted from mission workspace",
      );
      await Promise.all([loadState(missionId), refreshAgents()]);
      setProposalNotice("Added to your team.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setPendingAction(null);
    }
  };

  const readVersion = useRef(0);
  const loadState = useCallback(async (id: string) => {
    const version = ++readVersion.current;
    setLoading(true);
    setError(null);
    try {
      const next = await missionControlApi.getState(id);
      if (readVersion.current !== version) return;
      setState(next);
      setConnStatus("live");
      setLoading(false);
    } catch (err) {
      if (readVersion.current !== version) return;
      setConnStatus("error");
      setError(err instanceof Error ? err.message : String(err));
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!missionId) return;
    setState(null);
    setSelectedNodeId(null);
    setFollowUpDraft("");
    setClarificationError(null);
    void loadState(missionId);
  }, [missionId, loadState]);

  const [answers, setAnswers] = useState<Record<string, { handle: string; text: string; done: boolean }>>({});
  const [reconnecting, setReconnecting] = useState(false);
  const current = state?.mission.mission_id === missionId ? state.mission :
    activeMissionDetail?.mission.mission_id === missionId ? activeMissionDetail.mission : null;
  const streaming = current?.interpretation_provider === "ollama" &&
    current.interpretation_mode === "model_backed" && ["draft", "running"].includes(current.status);
  useEffect(() => {
    setAnswers({});
    setReconnecting(false);
    if (!missionId || !streaming) return;
    const stream = new EventSource(`/api/civitas/missions/${missionId}/tokens`);
    stream.onopen = () => setReconnecting(false);
    stream.onerror = () => setReconnecting(true);
    stream.onmessage = event => {
      const frame = JSON.parse(event.data) as {assignment: string; handle: string; text: string; done: boolean};
      setAnswers(previous => ({
        ...previous,
        [frame.assignment]: {
          handle: frame.handle,
          text: frame.done ? previous[frame.assignment]?.text ?? "" : frame.text,
          done: frame.done,
        },
      }));
    };
    return () => stream.close();
  }, [missionId, streaming]);

  const chat = (state?.messages ?? []).filter(message =>
    message.role === "user" || (message.role !== "system" && message.kind !== "clarification" &&
      ["chat", "clarification", "follow_up", "explanation", "result"].includes(message.kind) &&
      message.content.trim().length > 0)
  );
  // Both feeds are sequenced independently and can share a timestamp.
  const inbox = state?.inbox_messages ?? [];
  const conversation: (typeof chat[number] | typeof inbox[number])[] = [];
  let next = 0;
  for (const message of chat) {
    while (next < inbox.length) {
      const delta = Date.parse(inbox[next].created_at) - Date.parse(message.created_at);
      if (delta > 0 || (delta === 0 && message.kind !== "result")) break;
      conversation.push(inbox[next++]);
    }
    conversation.push(message);
  }
  conversation.push(...inbox.slice(next));
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (rightTab === "chat") bottom.current?.scrollIntoView({block:"nearest"});
  }, [conversation.length, rightTab, missionId]);
  const visibleAnswers = { ...answers };
  for (const task of state?.assignments ?? []) {
    const work = task.output_data?.model_work;
    if (task.status === "failed" || task.status === "invalidated") {
      delete visibleAnswers[task.assignment_id];
    } else if (work && task.submission_verified) {
      visibleAnswers[task.assignment_id] = {
        handle: task.assigned_handle ?? task.kind, text: work.answer, done: true,
      };
    }
  }

  // Live SSE subscription with clean reconnect (no duplicate nodes)
  const lastSeqRef = useRef(0);
  useEffect(() => {
    if (state) {
      lastSeqRef.current = state.last_event_seq;
    }
  }, [state]);

  useEffect(() => {
    if (!missionId || !state || state.mission.mission_id !== missionId) return;
    if (state.mission.interpretation_mode === "model_backed" && ["draft", "running"].includes(state.mission.status)) {
      // Schedule after each response so slow reads cannot overlap or reorder.
      let cancelled = false;
      let timer: number;
      const refresh = async () => {
        await loadState(missionId);
        if (!cancelled) timer = window.setTimeout(refresh, 550);
      };
      timer = window.setTimeout(refresh, 400);
      return () => { cancelled = true; window.clearTimeout(timer); };
    }
    if (
      state &&
      ["completed", "stopped", "failed", "paused"].includes(state.mission.status)
    ) {
      setConnStatus("live");
      return;
    }
    let es: EventSource | null = null;
    try {
      es = new EventSource(missionControlApi.streamUrl(missionId, lastSeqRef.current));
      es.onopen = () => { void loadState(missionId); };
      es.onmessage = () => {
        void loadState(missionId);
      };
      es.onerror = () => {
        // EventSource retries transient disconnects automatically.
        setConnStatus(es?.readyState === EventSource.CLOSED ? "error" : "stale");
      };
    } catch {
      setConnStatus("stale");
    }
    return () => {
      es?.close();
    };
  }, [missionId, loadState, state?.mission.status, state?.mission.mission_id, state?.mission.interpretation_mode]);

  const selectedNode = useMemo(
    () => state?.graph.nodes.find((n) => n.id === selectedNodeId) ?? null,
    [state, selectedNodeId],
  );

  const selectedAssignment = useMemo(() => {
    if (!state || !selectedNode) return null;
    return (
      state.assignments.find(
        (a) =>
          selectedNode.assignment_id ? a.assignment_id === selectedNode.assignment_id
            : a.assigned_agent_id === selectedNode.agent_id && Boolean(selectedNode.agent_id),
      ) ?? null
    );
  }, [state, selectedNode]);

  const specialist = state?.all_proposals.find(p =>
    p.status === "approved" && p.created_agent_id &&
    p.created_agent_id === (selectedAssignment?.assigned_agent_id ?? selectedNode?.agent_id)
  );
  const promoted = specialist?.created_agent_id && state?.promoted_agent_ids?.includes(specialist.created_agent_id);
  const failed = state?.mission.status === "failed";
  const isStopped = Boolean(state?.stopped_at || state?.mission.status === "stopped");
  const isPaused = Boolean(state?.paused);

  const runIntervention = async (
    type: "pause" | "resume" | "stop" | "revoke_agent" | "replace_agent",
    targetId?: string | null,
    reason?: string,
  ) => {
    if (!missionId || pendingAction) return;
    setPendingAction(type);
    setError(null);
    try {
      const updated = await missionControlApi.applyIntervention(missionId, {
        intervention_type: type,
        target_id: targetId ?? null,
        reason: reason ?? `Operator requested ${type}`,
      });
      readVersion.current++;
      setLoading(false);
      setState(updated);
      setStopConfirmOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setPendingAction(null);
    }
  };

  const [clarificationError,setClarificationError] = useState<string|null>(null);
  const needsClarification = current?.status === "needs_clarification";
  const question = current?.clarification_prompt?.trim() ||
    state?.messages.slice().reverse().find(message=>message.kind==="clarification")?.content ||
    "What would you like the team to do, and what should the result look like?";

  const handleSendFollowUp = async () => {
    if (!missionId || sendingFollowUp || !followUpDraft.trim()) return;
    const outgoing = followUpDraft.trim();
    if (!needsClarification) setFollowUpDraft("");
    setClarificationError(null);
    setSendingFollowUp(true);
    setError(null);
    try {
      const updated = await missionControlApi.postFollowUp(
        missionId,
        outgoing,
      );
      if (updated.mission.mission_id !== missionId) return;
      ++readVersion.current;
      setLoading(false);
      setState(updated);
      if (needsClarification && updated.mission.status !== "needs_clarification") {
        setFollowUpDraft("");
        setRightTab("chat");
        setSelectedNodeId(null);
        setFollowActive(true);
        void useOpenbotsStore.getState().loadMissions(updated.mission.workspace_id);
      }
    } catch (err) {
      setFollowUpDraft(outgoing);
      if (needsClarification) {
        setClarificationError(err instanceof Error ? err.message : "Could not send the reply. Please try again.");
        return;
      }
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSendingFollowUp(false);
    }
  };

  const clarification = needsClarification && (
    <form className="clarification-request" data-approval onPointerDown={e=>e.stopPropagation()}
      onSubmit={e=>{e.preventDefault();void handleSendFollowUp();}} aria-label="Clarification required">
      <h2>Before the team starts</h2>
      <label htmlFor="clarification-answer">{question.replace(/^Before launching agents, please clarify:\s*/i,"")}</label>
      <textarea ref={clarificationRef} id="clarification-answer" rows={2} maxLength={2000} placeholder="Add the missing details" required
        disabled={sendingFollowUp} value={followUpDraft} onChange={e=>setFollowUpDraft(e.target.value)}
        onKeyDown={e=>{if(e.key==="Enter" && !e.shiftKey && !e.nativeEvent.isComposing){e.preventDefault();void handleSendFollowUp();}}}/>
      {clarificationError && <p role="alert">{clarificationError}</p>}
      <button type="submit" disabled={!followUpDraft.trim() || sendingFollowUp}>
        {sendingFollowUp ? "Updating plan..." : "Update and run"}<ArrowUp size={16}/>
      </button>
    </form>
  );
  const proposals = state?.pending_proposals ?? [];
  const approval = !isStopped && !failed && proposals.length > 0 ? (
    <div className="approval-queue" data-approval onPointerDown={event=>event.stopPropagation()}>
      {proposals.map(prop=>
        <details key={prop.proposal_id} data-proposal-card="true">
          <summary><BotSprite seed={prop.handle || prop.display_name} size={32} blink/>
            <span><strong>Approval needed</strong><small>{prop.display_name}</small></span>
            <b>Review</b>
          </summary>
          <p>{prop.gap_description}</p>
          <p>{prop.ttl_minutes} min &middot; {prop.max_tasks} tasks &middot; {prop.estimated_cost} credits</p>
          <p>Tools: {prop.authorized_tools.join(", ") || "None"}</p>
          <div className="approval-actions">
            <button disabled={!!pendingAction} onClick={()=>void handleDecideProposal(prop.proposal_id,"reject")}>Decline</button>
            <button disabled={!!pendingAction} onClick={()=>void handleDecideProposal(prop.proposal_id,"approve")}>
              {pendingAction==="proposal-"+prop.proposal_id ? "Saving..." : "Approve specialist"}
            </button>
          </div>
        </details>)}
    </div>
  ) : null;

  if (!missionId) {
    return (
      <div className="flex flex-1 items-center justify-center bg-[var(--ob-canvas)] p-6 text-[13px] text-[var(--ob-mut)]">
        Select or launch a mission from Home to inspect live bots on the canvas.
      </div>
    );
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-[var(--ob-paper)] text-[var(--ob-ink)]">
      {proposalNotice && <div role="status" className="specialist-notice">{proposalNotice}</div>}
      <div className="mission-toolbar">
        <div role="group" aria-label="Workspace layout">
          {([["split","Split view",Columns2],["canvas","Canvas",Workflow],["chat","Conversation",MessageCircle]] as const).map(([mode,label,Icon])=>
            <button type="button" key={mode} aria-label={label} title={label} aria-pressed={layout===mode}
              onClick={()=>{setLayout(mode);setRightTab("chat");}}><Icon size={17}/></button>)}
        </div>
        <span className="mission-status" data-running={state?.mission.status==="running" && connStatus==="live"}>
          {connStatus!=="live" ? "Reconnecting" : state?.mission.status.replaceAll("_"," ") ?? "Connecting"}
        </span>
        {connStatus!=="live" && <button aria-label="Retry" onClick={()=>void loadState(missionId)}><RefreshCw size={16}/></button>}
        <div className="flex-1"/>
        {!isStopped && !failed && !needsClarification && state && state.mission.status !== "completed" && <>
          <button aria-label={isPaused?"Resume":"Pause"} title={isPaused?"Resume":"Pause"} disabled={!!pendingAction}
            onClick={()=>void runIntervention(isPaused?"resume":"pause")}>{isPaused?<Play size={16}/>:<Pause size={16}/>}</button>
          <button aria-label="Stop" title="Stop" disabled={!!pendingAction} onClick={()=>setStopConfirmOpen(true)}><Square size={15}/></button>
        </>}
        <button className="results-action" aria-label="Results" title="Results" aria-pressed={layout==="results"} disabled={!state}
          onClick={()=>setLayout("results")}><FileText size={16}/><span>Results</span></button>
      </div>

      {reconnecting && streaming && (
        <div role="status" className="px-4 py-2 text-xs text-[var(--ob-warn)]">Reconnecting to live output. Final results will still appear.</div>
      )}
      {launchError?.id === missionId && (
        <div role="alert" className="p-3 text-xs text-[var(--ob-danger)]">{launchError.message}</div>
      )}
      {failed && (
        <div role="alert" className="border-b border-[var(--ob-line)] px-4 py-2 text-xs text-[var(--ob-danger)]">
          {state.timeline.slice().reverse().find((event) => event.event_type === "assignment.error")?.summary
            ?? "Mission failed. Open the activity log for details."}
        </div>
      )}
      {state?.mission.requires_mode_switch_confirmation && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--ob-warn)]/40 bg-[var(--ob-warn)]/10 px-4 py-2 text-[12px] text-[var(--ob-ink)]"
        >
          <span>
            {state.mission.interpretation_error ||
              "Model interpretation timed out or failed."}
          </span>
          <button
            type="button"
            disabled={Boolean(pendingAction)}
            onClick={async () => {
              setPendingAction("switch-mode");
              try {
                await civitasApi.switchMissionMode(missionId, {
                  execution_mode: "keyless",
                  auto_launch: true,
                });
                await loadState(missionId);
              } catch (err) {
                setError(err instanceof Error ? err.message : String(err));
              } finally {
                setPendingAction(null);
              }
            }}
            className="rounded-[6px] bg-[var(--ob-ink)] px-2.5 py-1 text-[11.5px] font-medium text-[var(--ob-paper)] hover:opacity-90 disabled:opacity-50"
          >
            {pendingAction === "switch-mode"
              ? "Switching…"
              : "Run with local tools"}
          </button>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-center justify-between border-b border-[var(--ob-danger)]/40 bg-[var(--ob-danger)]/10 px-4 py-1.5 text-[12px] text-[var(--ob-ink)]"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => void loadState(missionId)}
            className="text-[11.5px] text-[var(--ob-accent)] underline"
          >
            Retry
          </button>
        </div>
      )}


      {(layout === "chat" || layout === "results") && clarification}
      {layout === "results" && state ? (
        <OpenbotsResultsView
          state={state}
          onInspectBot={(handle) => {
            const assignment = state.assignments.find(task => task.assigned_handle?.replace(/^@/,"") === handle.replace(/^@/,""));
            const match = state.graph.nodes.find(n => assignment && n.assignment_id === assignment.assignment_id);
            setSelectedNodeId(match?.id ?? null);
            setRightTab("inspector");
            setLayout(window.innerWidth < 768 ? "chat" : "split");
          }}
          onReturnToCanvas={() => setLayout(window.innerWidth < 768 ? "canvas" : "split")}
          onRefresh={() => void loadState(missionId)}
        />
      ) : (
      <div className="mission-split flex min-h-0 min-w-0 flex-1 flex-row overflow-hidden">
        {/* Left/Center Canvas */}
        {layout !== "chat" && (
          <div className="flex min-h-0 min-w-0 flex-1 flex-col">
            {loading && !state ? (
              <div className="flex flex-1 items-center justify-center bg-[var(--ob-canvas)] text-[12.5px] text-[var(--ob-mut)]">
                Loading live mission graph…
              </div>
            ) : (
              <OpenbotsLiveCanvas
                key={missionId}
                approval={clarification || approval}
                answers={answers}
                assignments={state?.assignments ?? []}
                model={state?.mission.interpretation_mode === "model_backed" ? state.mission.interpretation_model : null}
                nodes={state?.graph.nodes ?? []}
                edges={state?.graph.edges ?? []}
                selectedNodeId={selectedNodeId}
                onSelectNode={(id) => {
                  if (layout === "canvas") setLayout(window.innerWidth < 768 ? "chat" : "split");
                  setSelectedNodeId(id);
                  setRightTab("inspector");
                  
                }}
                viewport={viewport}
                onViewportChange={setViewport}
                followActive={followActive}
                onFollowChange={setFollowActive}
                paused={isPaused}
                stopped={isStopped}
              />
            )}
          </div>
        )}

        {layout === "split" && <PanelDivider/>}
        {(layout === "chat" || layout === "split") && (
          <aside
            id="mission-conversation" aria-label="Mission conversation and inspector"
            className={`flex min-h-0 flex-col border-l border-[var(--ob-line)] bg-[var(--ob-paper)] ${
              layout === "chat" ? "mx-auto w-full max-w-[720px] border-l-0" : "split-conversation min-w-0 flex-none"
            }`}
          >
            <div className="flex h-11 shrink-0 items-center justify-between border-b border-[var(--ob-line)] px-4">
              <strong className="text-[13px]">{{chat: "Conversation", inspector: "Details", logs: "Activity"}[rightTab]}</strong>
              <button className="rounded-lg px-2 py-1 text-xs text-[var(--ob-sub)] hover:bg-[var(--ob-hover)]"
                onClick={() => setRightTab(rightTab === "chat" ? "logs" : "chat")}>
                {rightTab === "chat" ? "Activity" : "Back to chat"}
              </button>
            </div>
            {/* Tab content */}
            <div key={rightTab} className="ob-panel min-h-0 flex-1 overflow-y-auto p-4">
              {rightTab === "chat" && (
                <div className="space-y-3">
                  {layout === "chat" && approval}
                  {conversation.map(msg => "inbox_id" in msg ?
                    <article key={msg.inbox_id} className="ob-message" data-exchange={msg.message_type}>
                      <header className="mb-2 flex flex-wrap items-center gap-2 text-sm font-semibold">
                        <BotSprite seed={msg.from_handle} size={24} />
                        {msg.from_handle === "coordinator" ? "Openbots" : "@"+msg.from_handle}
                        <span className="text-[var(--ob-sub)]">?</span>
                        {msg.to_handle === "coordinator" ? "Openbots" : "@"+msg.to_handle}
                      </header>
                      <div className="ml-8 text-xs text-[var(--ob-sub)]">
                        {msg.message_type.replaceAll("_", " ")}
                      </div>
                      <AnswerText text={msg.summary.replace(/^Handoff from @[^ ]+ \([^)]+\): /, "")}/>
                    </article> :
                    <article key={msg.message_id} className="ob-message" data-own={msg.role === "user"}>
                      {msg.role === "user" ? <p className="whitespace-pre-wrap">{msg.content}</p> : <>
                        <header className="mb-2 flex items-center gap-2 text-sm font-semibold">
                          <BotSprite seed={msg.sender_label} size={24} />
                          {msg.role === "coordinator" ? "Openbots" : msg.sender_label}
                        </header>
                        {state && msg.kind === "result" && state.mission.final_synthesis === msg.content
                          ? <FinalAnswer state={state} text={msg.content}/>
                          : <AnswerText text={msg.kind === "result" ? answerBody(msg.content) : msg.content}/>}
                      </>}
                    </article>)}
                  {(sendingFollowUp || state?.mission.status==="running") && <div className="response-pending" role="status">
                    <span className="generating"><i/><i/><i/></span>{sendingFollowUp ? "Sending" : "Working"}
                  </div>}
                  {state?.mission.status === "running" && <button className="text-sm text-[var(--ob-sub)]" onClick={() => setRightTab("logs")}>
                    View live activity
                  </button>}
                  <div ref={bottom} />
                </div>
              )}

              {rightTab === "inspector" && (
                <div>
                  {selectedNode ? (
                    <div className="space-y-3">
                      {selectedNode.node_type === "proposal" && layout === "chat" && approval}
                      {specialist?.created_agent_id && <div className="specialist-action">
                        <span>{promoted ? "Team member" : "Mission specialist"}</span>
                        {!promoted && <button disabled={Boolean(pendingAction)}
                          onClick={()=>void handlePromoteSpecialist(specialist.created_agent_id!)}>
                          {pendingAction ? "Saving..." : "Add to team"}
                        </button>}
                      </div>}
                      <RunDetails node={selectedNode} task={selectedAssignment} assignments={state?.assignments ?? []}
                        stream={selectedAssignment ? answers[selectedAssignment.assignment_id]?.text : undefined}/>
                      {selectedNode.agent_id && !isStopped && state?.mission.status !== "completed" && (
                        <div className="flex flex-wrap gap-2 pt-1">
                          <button
                            type="button"
                            disabled={Boolean(pendingAction) || selectedNode.revoked}
                            onClick={() =>
                              void runIntervention(
                                "revoke_agent",
                                selectedNode.agent_id,
                                `Revoked ${selectedNode.label} from inspector`,
                              )
                            }
                            className="inline-flex items-center gap-1.5 rounded-[6px] border border-[var(--ob-danger)]/50 px-2.5 py-1.5 text-[11.5px] text-[var(--ob-danger)] hover:bg-[var(--ob-danger)]/10 disabled:opacity-40"
                          >
                            <ShieldOff className="h-3.5 w-3.5" />
                            <span>Revoke</span>
                          </button>
                          <button
                            type="button"
                            disabled={Boolean(pendingAction)}
                            onClick={() =>
                              void runIntervention(
                                "replace_agent",
                                selectedNode.agent_id,
                                `Replaced ${selectedNode.label} from inspector`,
                              )
                            }
                            className="inline-flex items-center gap-1.5 rounded-[6px] border border-[var(--ob-edge)] px-2.5 py-1.5 text-[11.5px] text-[var(--ob-sub)] hover:bg-[var(--ob-hover)] disabled:opacity-40"
                          >
                            <UserX className="h-3.5 w-3.5" />
                            <span>Replace</span>
                          </button>
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="text-[12px] text-[var(--ob-mut)]">
                      Click or focus any bot node on the canvas to inspect its assignment,
                      tools, output, and review decision.
                    </p>
                  )}
                </div>
              )}

              {rightTab === "logs" && (
                <div className="space-y-2 text-[11.5px]">
                  {Object.entries(visibleAnswers).sort(([, a], [, b]) => Number(a.done) - Number(b.done)).map(([id, answer]) => {
                    const receipt = state?.assignments.find(task => task.assignment_id === id)?.output_data?.model_work;
                    return (
                    <button key={id} type="button" onClick={() => {
                      setSelectedNodeId("asgn_" + id);
                      setRightTab("inspector");
                    }} className="block w-full rounded-xl px-2 py-3 text-left hover:bg-[var(--ob-hover)]">
                      <div className="mb-2 flex items-center gap-2 text-xs text-[var(--ob-ink)]">
                        <BotSprite seed={answer.handle} size={26} state={answer.done ? "complete" : "working"} />
                        <strong className="truncate">{answer.handle}</strong>
                        <span className="ml-auto text-[11px] text-[var(--ob-accent)]">
                          {receipt ? `${receipt.completion_tokens ?? "?"} tokens / ${(receipt.latency_ms / 1000).toFixed(2)}s` :
                            answer.done ? "Generation ended" : answer.text ? "Streaming" : "Waiting for output"}
                        </span>
                      </div>
                      <div data-answer={id} data-generating={!answer.done} className="whitespace-pre-wrap break-words text-[12px] leading-relaxed text-[var(--ob-sub)]">
                        {answer.text}{!answer.done && <span aria-hidden="true" className="ml-0.5 inline-block h-3 w-1.5 animate-pulse bg-[var(--ob-accent)]" />}
                      </div>
                    </button>
                  ); })}
                  {(state?.timeline ?? []).map((ev) => (
                    <div
                      key={ev.event_id}
                      className="border-b border-[var(--ob-line)] pb-2"
                    >
                      <div className="flex items-center justify-between text-[10.5px] text-[var(--ob-mut)]">
                        <span>
                          #{ev.seq} · {ev.actor}
                        </span>
                        <span>{ev.event_type}</span>
                      </div>
                      <div className="mt-0.5 text-[var(--ob-sub)]">{ev.summary}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Follow-up composer (preserved across Split / Canvas / Chat) */}
            {!needsClarification && <div className="chat-composer">
              <div className="flex items-end gap-2 rounded-[20px] border border-[var(--ob-edge)] bg-[var(--ob-block)] px-3 py-2 focus-within:border-[var(--ob-accent)]">
                <textarea ref={followUpRef} rows={1} value={followUpDraft}
                  onChange={(e) => setFollowUpDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                      e.preventDefault();
                      void handleSendFollowUp();
                    }
                  }}
                  disabled={isStopped || sendingFollowUp}
                  placeholder={
                    isStopped || failed
                      ? "Mission stopped — start a new chat"
                      : "Send a follow-up to the team…"
                  }
                  aria-label="Mission follow-up composer"
                  className="min-w-0 flex-1 bg-transparent text-[12.5px] text-[var(--ob-ink)] placeholder:text-[var(--ob-mut)] focus:outline-none disabled:opacity-50"
                />
                <button
                  type="button"
                  disabled={isStopped || sendingFollowUp || !followUpDraft.trim()}
                  onClick={() => void handleSendFollowUp()}
                  aria-label="Send follow-up"
                  className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--ob-ink)] text-[var(--ob-paper)] disabled:opacity-40"
                >
                  <ArrowUp size={18}/>
                </button>
              </div>
            </div>}
          </aside>
        )}
      </div>
      )}

      {/* Stop scope confirmation modal */}
      {stopConfirmOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Confirm stop mission"
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 pt-24"
          onClick={() => setStopConfirmOpen(false)}
        >
          <div
            className="ob-popup w-[min(440px,94%)] rounded-[14px] border border-[var(--ob-edge)] bg-[var(--ob-rail)] p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-2 font-semibold text-[var(--ob-ink)]">
                <AlertTriangle className="h-4 w-4 text-[var(--ob-danger)]" />
                <span>Stop this mission?</span>
              </div>
              <button
                type="button"
                aria-label="Cancel stop"
                onClick={() => setStopConfirmOpen(false)}
                className="rounded p-1 text-[var(--ob-mut)] hover:bg-[var(--ob-hover)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="text-[12.5px] leading-relaxed text-[var(--ob-sub)]">
              Stopping is terminal for this mission. Active assignments will halt,
              reputation and credit settlement will freeze, and late replies will be
              blocked without new publication.
            </p>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setStopConfirmOpen(false)}
                className="rounded-[7px] border border-[var(--ob-edge)] px-3 py-1.5 text-[12px] text-[var(--ob-sub)] hover:bg-[var(--ob-hover)]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={pendingAction === "stop"}
                onClick={() => void runIntervention("stop", null, "Operator confirmed terminal stop")}
                className="rounded-[7px] bg-[var(--ob-danger)] px-3 py-1.5 text-[12px] font-semibold text-white hover:opacity-90 disabled:opacity-50"
              >
                {pendingAction === "stop" ? "Stopping…" : "Confirm Stop"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
