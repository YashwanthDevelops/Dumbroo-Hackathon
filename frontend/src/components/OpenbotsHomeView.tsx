import { MissionLimits } from "./MissionLimits";
import { ModelPicker, useModelPicker } from "./ModelPicker";
import { isHostedOrigin, isLoopbackUrl, normalizeOllamaUrl } from "../api/localOllama";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowUp, ListChecks,
  FileText,
  Paperclip,
  Plus,
  SlidersHorizontal,
  X,
  AlertCircle,
  Check,
  Sparkles,
} from "lucide-react";
import { civitasApi } from "../api/civitasClient";
import { useCivitasStore } from "../store/useCivitasStore";
import {
  useOpenbotsStore,
} from "../store/useOpenbotsStore";
import type { MissionDetail } from "../types/civitas";
import { BotSprite } from "./BotSprite";

interface DraftAttachment {
  id: string;
  filename: string;
  content_type: string;
  content: string;
  isSample?: boolean;
}



interface OpenbotsHomeViewProps {
  onMissionLaunched: (detail: MissionDetail) => void;
}

const specialties: Record<string,string> = {
  scout: "Finds primary sources and original datasets.",
  skeptic: "Looks for counterexamples and gaps in the evidence.",
  verifier: "Checks citations against the claims they support.",
  quant: "Checks the numbers and recalculates results.",
  context: "Explains where a finding applies and where it breaks down.",
  archivist: "Traces evidence to its source and checks its age.",
  synthesizer: "Combines the team's findings into a clear answer.",
  arbiter: "Reviews disagreements and flags unresolved questions.",
};

export function OpenbotsHomeView({ onMissionLaunched }: OpenbotsHomeViewProps) {
  const { activeWorkspaceId, agents } = useCivitasStore();
  const {
    preferences,
    selectedBotId,
    groups,
    selectedGroupId,
    loadMissions,
    setActiveMissionDetail,
    launchLive,
  } = useOpenbotsStore();

  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [hint,setHint] = useState<{name:string; detail:string; x:number} | null>(null);
  const [draft, setDraft] = useState("");
  const [attachments, setAttachments] = useState<DraftAttachment[]>([]);
  const [previewAttachment, setPreviewAttachment] =
    useState<DraftAttachment | null>(null);
  const [attachMenuOpen, setAttachMenuOpen] = useState(false);

  const picker = useModelPicker();
  const provider = picker.model.provider;
  const useModel = provider !== "keyless";
  const [previewPlan, setPreviewPlan] = useState(preferences.defaultPreviewPlan);
  const [limitsOpen, setLimitsOpen] = useState(false);

  const [scope, setScope] = useState("");
  const [deadline, setDeadline] = useState("08:30");
  const [budgetLimit, setBudgetLimit] = useState(40);
  const [maxAgents, setMaxAgents] = useState(5);

  const [mentionQuery, setMentionQuery] = useState<string | null>(null);
  const [mentionIndex, setMentionIndex] = useState(0);

  const [isSending, setIsSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [draftMission, setDraftMission] = useState<MissionDetail | null>(null);
  const [planObjective, setPlanObjective] = useState("");

  useEffect(() => {
    textareaRef.current?.focus();
  }, [selectedBotId, selectedGroupId]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    const maxHeight = 280;
    const next = Math.min(el.scrollHeight, maxHeight);
    el.style.height = `${Math.max(52, next)}px`;
    el.style.overflowY = el.scrollHeight > maxHeight ? "auto" : "hidden";
  }, [draft]);

  const selectedBot = useMemo(
    () => agents.find((a) => a.agent_id === selectedBotId) ?? null,
    [agents, selectedBotId],
  );
  const selectedGroup = useMemo(
    () => groups.find((g) => g.id === selectedGroupId) ?? null,
    [groups,selectedGroupId],
  );



  const mentionCandidates = useMemo(() => {
    if (mentionQuery === null) return [];
    const q = mentionQuery.toLowerCase();
    const botItems = agents.map((a) => ({
      id: a.agent_id,
      handle: a.handle.startsWith("@") ? a.handle : `@${a.handle}`,
      label: a.display_name,
      kind: "Bot" as const,
      seed: a.handle || a.display_name,
    }));
    const groupItems = groups.map((g) => ({
      id: g.id,
      handle: `@${g.name.toLowerCase().replace(/\s+/g, "_")}`,
      label: g.name,
      kind: "Group" as const,
      seed: g.id,
    }));
    return [...botItems, ...groupItems]
      .filter(
        (item) =>
          !q ||
          item.label.toLowerCase().includes(q) ||
          item.handle.toLowerCase().includes(q),
      )
      .slice(0, 6);
  }, [agents, groups, mentionQuery]);

  const handleDraftChange = (value: string) => {
    setDraft(value);
    if (sendError) setSendError(null);
    // Detect active @mention token at end of text
    const match = value.match(/(?:^|\s)@([a-zA-Z0-9_-]*)$/);
    if (match) {
      setMentionQuery(match[1]);
      setMentionIndex(0);
    } else {
      setMentionQuery(null);
    }
  };

  const insertMention = (handle: string) => {
    const next = draft.replace(/(^|\s)@[a-zA-Z0-9_-]*$/, `$1${handle} `);
    setDraft(next);
    setMentionQuery(null);
    textareaRef.current?.focus();
  };

  const handleFileUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const added: DraftAttachment[] = [];
    for (const file of Array.from(files)) {
      const text = await file.text();
      added.push({
        id: `att-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        filename: file.name,
        content_type: file.type || "text/plain",
        content: text,
        isSample: false,
      });
    }
    setAttachments((prev) => [...prev, ...added]);
    setAttachMenuOpen(false);
    textareaRef.current?.focus();
  };

  const removeAttachment = (id: string) => {
    setAttachments((prev) => prev.filter((a) => a.id !== id));
    if (previewAttachment?.id === id) setPreviewAttachment(null);
  };

  const handleSend = async () => {
    if (isSending || draftMission) return;
    const trimmed = draft.trim();
    if (!trimmed) {
      setSendError(
        "Enter a goal or question before sending, or pick a quick example above.",
      );
      textareaRef.current?.focus();
      return;
    }

    if (picker.loading || picker.unavailable) {
      setSendError(picker.loading ? "Models are still loading." : "Choose an available model to continue.");
      return;
    }

    const savedOllamaUrl = normalizeOllamaUrl(preferences.localOllamaUrl);
    const resolvedOllamaUrl =
      picker.model.ollamaUrl || (!isLoopbackUrl(savedOllamaUrl) ? savedOllamaUrl : null);

    let effectiveProvider: string | null = useModel ? provider : null;
    let effectiveModel: string | null = useModel ? picker.model.name : null;
    let effectiveOllamaUrl: string | null =
      useModel && provider === "ollama" ? resolvedOllamaUrl : null;

    if (useModel && provider === "ollama" && !effectiveOllamaUrl && isHostedOrigin()) {
      const geminiFallback = picker.models.find((m) => m.provider === "gemini");
      if (geminiFallback) {
        effectiveProvider = "gemini";
        effectiveModel = geminiFallback.name;
        effectiveOllamaUrl = null;
      } else {
        picker.openLocalModelSettings();
        setSendError(
          `Paste a tunnel URL (e.g. https://...lhr.life or trycloudflare.com) in Settings → Local Models to run "${picker.model.name}" from the hosted site.`,
        );
        return;
      }
    }

    setIsSending(true);
    setSendError(null);

    const resolvedExecutionMode: "keyless" | "model" =
      useModel ? "model" : "keyless";

    const requireApproval = previewPlan || /\b(?:for my approval|wait for (?:my )?approval|ask (?:me )?for approval|before (?:you )?(?:start|run|execute).*approval)\b/i.test(trimmed);
    const objectiveWithContext = selectedBot
      ? trimmed.includes(selectedBot.handle)
        ? trimmed
        : `@${selectedBot.handle.replace(/^@/, "")} ${trimmed}`
      : trimmed;

    try {
      const detail = await civitasApi.createMission({
        workspace_id: activeWorkspaceId,
        objective: objectiveWithContext,
        input_mode: "chat",
        execution_mode: resolvedExecutionMode,
        provider: effectiveProvider,
        model: effectiveModel,
        ollama_url: effectiveOllamaUrl,
        constraints: {
          time_scope: scope.trim() || null,
          deadline: deadline.trim() || null,
          budget_limit: budgetLimit,
          max_participants: maxAgents,
        },
        attachments: attachments.map((a) => ({
          filename: a.filename,
          content_type: a.content_type,
          content: a.content,
        })),
        auto_launch: !requireApproval && !useModel,
      });

      await loadMissions(activeWorkspaceId);

      if (requireApproval && detail.mission.status !== "needs_clarification" && !detail.mission.requires_mode_switch_confirmation) {
        setDraftMission(detail);
        setPlanObjective(detail.mission.objective);
        setIsSending(false);
      } else {
        setDraft("");
        setAttachments([]);
        setActiveMissionDetail(detail);
        setIsSending(false);
        onMissionLaunched(detail);
        if (useModel && detail.mission.status === "draft") void launchLive(detail);
      }
    } catch (err) {
      // Preserve draft and attachments on failure!
      setSendError(
        err instanceof Error
          ? err.message
          : "Could not start mission. Your draft has been preserved.",
      );
      setIsSending(false);
    }
  };

  const handleConfirmPlanLaunch = async () => {
    if (!draftMission || isSending) return;
    setIsSending(true);
    setSendError(null);
    try {
      const updated = await civitasApi.updateMissionPlan(draftMission.mission.mission_id, {
        objective: planObjective.trim() || draftMission.mission.objective,
        constraints: {
          time_scope: scope.trim() || null,
          deadline: deadline.trim() || null,
          budget_limit: budgetLimit,
          max_participants: maxAgents,
        },
      });
      const live = updated.mission.interpretation_mode === "model_backed";
      const launched = live ? updated : await civitasApi.launchMission(updated.mission.mission_id);
      await loadMissions(activeWorkspaceId);
      setDraft("");
      setAttachments([]);
      setDraftMission(null);
      setActiveMissionDetail(launched);
      setIsSending(false);
      onMissionLaunched(launched);
      if (live) void launchLive(launched);
    } catch (err) {
      setSendError(
        err instanceof Error ? err.message : "Failed to launch planned mission.",
      );
      setIsSending(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.nativeEvent.isComposing || e.keyCode === 229) return;

    if (mentionQuery !== null && mentionCandidates.length > 0) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setMentionIndex((i) => (i + 1) % mentionCandidates.length);
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setMentionIndex(
          (i) => (i - 1 + mentionCandidates.length) % mentionCandidates.length,
        );
        return;
      }
      if (e.key === "Enter" || e.key === "Tab") {
        e.preventDefault();
        insertMention(mentionCandidates[mentionIndex].handle);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        setMentionQuery(null);
        return;
      }
    }

    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void handleSend();
    }
  };

  const limits = <MissionLimits scope={scope} deadline={deadline} budget={budgetLimit} team={maxAgents}
    setScope={setScope} setDeadline={setDeadline} setBudget={setBudgetLimit} setTeam={setMaxAgents}
    close={()=>setLimitsOpen(false)}/>;

  return (
    <section
      aria-label="Openbots home"
      className="flex min-h-0 flex-1 flex-col overflow-y-auto bg-[var(--ob-rail)] px-4 py-6 sm:px-8"
    >
      <div className="mx-auto my-auto flex w-full max-w-[760px] flex-col gap-7">
        {/* Welcome / Context block */}
        <div
          key={selectedBotId ?? selectedGroupId ?? "new-chat"}
          className="ob-welcome-anim"
        >
          {selectedBot ? (
            <div className="direct-chat-intro">
              <BotSprite seed={selectedBot.handle} size={82} blink/>
              <h1>{selectedBot.display_name}</h1>
              <p>{specialties[selectedBot.handle.replace(/^@/,"").toLowerCase()] || selectedBot.instructions}</p>
              {selectedBot.availability !== "available" && <small>Currently {selectedBot.availability}</small>}
            </div>
          ) : selectedGroup ? (
            <div>
              <div className="text-[12px] text-[var(--ob-mut)]">
                Group <span className="px-1.5 text-[var(--ob-edge)]">/</span>{" "}
                Dynamic orchestration
              </div>
              <h1 className="mb-2 mt-1.5 text-[25px] font-semibold leading-tight tracking-[-0.75px] text-[var(--ob-ink)]">
                {selectedGroup.name}
              </h1>
              <p className="max-w-[560px] text-[13.5px] leading-[1.6] text-[var(--ob-sub)]">
                {selectedGroup.subtitle}. Describe any objective below to generate a plan for your approval.
              </p>
            </div>
          ) : (
            <div className="text-center">
              <div className="ob-team-portrait" data-busy={isSending}>
                {agents.slice(0,8).map((agent, i) => {
                  const handle = "@" + agent.handle.replace(/^@/, "");
                  const detail = specialties[handle.slice(1).toLowerCase()] || agent.declared_skills.map(skill=>skill.replaceAll("-"," ")).join(", ") || agent.instructions;
                  const reveal = (button:HTMLButtonElement) => setHint({name:agent.display_name,detail,x:button.offsetLeft+button.offsetWidth/2});
                  return <button key={handle} aria-label={"Mention " + handle} aria-description={detail}
                    onMouseEnter={event=>reveal(event.currentTarget)} onMouseLeave={()=>setHint(null)}
                    onFocus={event=>reveal(event.currentTarget)} onBlur={()=>setHint(null)}
                    onKeyDown={event=>{if(event.key==="Escape")setHint(null);}}
                    style={{translate: "0 " + (Math.abs(3.5-i)*3) + "px"}}
                    onClick={() => {
                      if (!draft.split(/\s+/).includes(handle)) handleDraftChange((draft.trim() + " " + handle).trim() + " ");
                      textareaRef.current?.focus();
                    }}>
                    <BotSprite seed={agent.handle} size={68} blink />
                  </button>;
                })}
                {hint && <div key={hint.name} role="tooltip" className="bot-hint" style={{left:`clamp(50% - max(0px, 50% - 123px), ${hint.x}px, 100% - min(50%, 123px))`}}>
                  <strong>{hint.name}</strong><span>{hint.detail}</span>
                </div>}
              </div>
              <h1 className="m-0 text-[clamp(27px,3.1vw,36px)] font-medium leading-tight tracking-[-1.2px] text-[var(--ob-ink)]">
                What are you working on?
              </h1>

            </div>
          )}
        </div>

        {/* Composer */}
        <div className="flex flex-col">

          {/* Inline Error / Clarification Banner */}
          {sendError && (
            <div
              role="alert"
              className="mb-2.5 flex items-start gap-2 rounded-[10px] border border-[var(--ob-danger)]/40 bg-[var(--ob-danger)]/10 px-3 py-2 text-[12px] text-[var(--ob-ink)]"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 flex-none text-[var(--ob-danger)]" />
              <span className="flex-1">{sendError}</span>
              <button
                type="button"
                aria-label="Dismiss error"
                onClick={() => setSendError(null)}
                className="text-[var(--ob-mut)] hover:text-[var(--ob-ink)]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {/* Optional Preview Plan card */}
          {draftMission && (
            <div className="ob-popup mb-3 rounded-[12px] border border-[var(--ob-accent)]/50 bg-[var(--ob-block)] p-3.5">
              <div className="mb-2 flex items-center justify-between">
                <div className="flex items-center gap-2 text-[12.5px] font-semibold text-[var(--ob-ink)]">
                  <Sparkles className="h-3.5 w-3.5 text-[var(--ob-accent)]" />
                  <span>Review your plan</span>
                </div>
                <button
                  type="button"
                  onClick={() => setDraftMission(null)}
                  className="text-[11px] text-[var(--ob-mut)] hover:text-[var(--ob-ink)]"
                >
                  Cancel
                </button>
              </div>
              <label className="block text-[11px] text-[var(--ob-mut)]">
                Objective
                <textarea
                  value={planObjective}
                  onChange={(e) => setPlanObjective(e.target.value)}
                  rows={2}
                  className="mt-1 w-full rounded-[6px] border border-[var(--ob-edge)] bg-[var(--ob-well)] px-2.5 py-1.5 text-[12.5px] text-[var(--ob-ink)] focus:border-[var(--ob-accent)] focus:outline-none"
                />
              </label>
              <ol className="my-4 divide-y divide-[var(--ob-line)]">
                {draftMission.assignments.map((task,index) =>
                  <li key={task.assignment_id} className="flex items-center gap-3 py-3">
                    {task.assigned_handle ? <BotSprite seed={task.assigned_handle} size={32}/> : <span className="w-8 text-center text-[var(--ob-mut)]">{index+1}</span>}
                    <div className="min-w-0">
                      <strong className="text-sm font-medium">{task.title}</strong>
                      <p className="text-xs text-[var(--ob-sub)]">{task.assigned_handle || "Assigned at launch"}{task.required_tools.length ? " / " + task.required_tools.map(tool => tool.replaceAll("_"," ")).join(", ") : ""}</p>
                    </div>
                  </li>)}
              </ol>
              <button type="button" className="plan-limits-link" aria-expanded={limitsOpen} onClick={()=>setLimitsOpen(!limitsOpen)}>
                <SlidersHorizontal size={15}/>{maxAgents} bots max / {budgetLimit} credits{deadline && " / "+deadline}
              </button>
              {limitsOpen && limits}
              <div className="mt-3 flex items-center justify-end gap-2">
                <button
                  type="button"
                  disabled={isSending}
                  onClick={() => void handleConfirmPlanLaunch()}
                  className="inline-flex items-center gap-1.5 rounded-[7px] bg-[var(--ob-ink)] px-3 py-1.5 text-[12px] font-medium text-[var(--ob-paper)] hover:opacity-90 disabled:opacity-50"
                >
                  <Check className="h-3.5 w-3.5" />
                  <span>{isSending ? "Launching…" : "Confirm & launch"}</span>
                </button>
              </div>
            </div>
          )}

          {/* Main Composer Box */}
          <div className="mission-composer relative rounded-[24px] border border-[var(--ob-edge)] bg-[var(--ob-block)] px-4 pb-3 pt-4 transition-colors focus-within:border-[var(--ob-mut)]">
            {/* @mention popover */}
            {mentionQuery !== null && mentionCandidates.length > 0 && (
              <div
                role="listbox"
                aria-label="Mention a bot or group"
                className="ob-popup absolute bottom-full left-2.5 z-20 mb-2 w-64 rounded-[10px] border border-[var(--ob-edge)] bg-[var(--ob-block)] p-1 shadow-xl"
              >
                <div className="px-2 py-1 text-[10.5px] font-medium text-[var(--ob-mut)]">
                  Mention bot or group
                </div>
                {mentionCandidates.map((item, idx) => (
                  <button
                    key={item.id}
                    type="button"
                    role="option"
                    aria-selected={idx === mentionIndex}
                    onClick={() => insertMention(item.handle)}
                    className={`flex w-full items-center gap-2 rounded-[6px] px-2 py-1.5 text-left text-[12px] ${
                      idx === mentionIndex
                        ? "bg-[var(--ob-hover)] text-[var(--ob-ink)]"
                        : "text-[var(--ob-sub)] hover:bg-[var(--ob-hover)]"
                    }`}
                  >
                    <BotSprite seed={item.seed} size={18} />
                    <span className="min-w-0 flex-1 truncate font-medium">
                      {item.label}
                    </span>
                    <span className="text-[10.5px] text-[var(--ob-mut)]">
                      {item.handle}
                    </span>
                  </button>
                ))}
              </div>
            )}

            {/* Attachment chips */}
            {attachments.length > 0 && (
              <div className="mb-2 flex flex-wrap gap-1.5">
                {attachments.map((att) => (
                  <div
                    key={att.id}
                    className="inline-flex items-center gap-1.5 rounded-[6px] border border-[var(--ob-edge)] bg-[var(--ob-rail)] px-2 py-1 text-[11px] text-[var(--ob-sub)]"
                  >
                    <button
                      type="button"
                      onClick={() => setPreviewAttachment(att)}
                      className="inline-flex items-center gap-1.5 hover:text-[var(--ob-ink)]"
                      title="Preview attachment"
                    >
                      <FileText className="h-3 w-3 text-[var(--ob-ok)]" />
                      <span className="max-w-[160px] truncate">{att.filename}</span>
                      {att.isSample && (
                        <span className="rounded bg-[var(--ob-soft)] px-1 text-[9.5px] text-[var(--ob-accent)]">
                          Fictional sample
                        </span>
                      )}
                    </button>
                    <button
                      type="button"
                      aria-label={`Remove ${att.filename}`}
                      onClick={() => removeAttachment(att.id)}
                      className="text-[var(--ob-mut)] hover:text-[var(--ob-ink)]"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}

            {/* Multiline textarea */}
            <textarea
              ref={textareaRef}
              value={draft}
              onChange={(e) => handleDraftChange(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={
                selectedBot
                  ? `Message ${selectedBot.display_name}…`
                  : "Message your team"
              }
              aria-label="Mission message composer"
              rows={1}
              className="block max-h-[280px] min-h-[52px] w-full resize-none border-0 bg-transparent px-1 py-1 text-[16px] leading-[1.5] text-[var(--ob-ink)] placeholder:text-[var(--ob-mut)] focus:outline-none"
            />

            {limitsOpen && !draftMission && limits}

            {/* Composer footer controls */}
            <div className="composer-actions">
              {/* Attach menu */}
              <div className="relative">
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  className="hidden"
                  onChange={(e) => void handleFileUpload(e.target.files)}
                />
                <button
                  type="button"
                  title="Attach evidence"
                  aria-label="Attach evidence"
                  aria-expanded={attachMenuOpen}
                  onClick={() => setAttachMenuOpen((v) => !v)}
                  className="inline-flex h-7 w-7 items-center justify-center rounded-[7px] text-[var(--ob-mut)] hover:bg-[var(--ob-hover)] hover:text-[var(--ob-ink)] focus-visible:outline-2 focus-visible:outline-[var(--ob-accent)]"
                >
                  <Plus className="h-4 w-4" />
                </button>
                {attachMenuOpen && (
                  <>
                    <div
                      className="fixed inset-0 z-20"
                      onClick={() => setAttachMenuOpen(false)}
                      aria-hidden="true"
                    />
                    <div className="ob-popup absolute bottom-full left-0 z-30 mb-2 w-64 rounded-[10px] border border-[var(--ob-edge)] bg-[var(--ob-block)] p-1.5 shadow-xl">
                      <button
                        type="button"
                        onClick={() => fileInputRef.current?.click()}
                        className="flex w-full items-center gap-2 rounded-[6px] px-2.5 py-2 text-left text-[12px] text-[var(--ob-ink)] hover:bg-[var(--ob-hover)]"
                      >
                        <Paperclip className="h-3.5 w-3.5 text-[var(--ob-mut)]" />
                        <span>Upload local file…</span>
                      </button>
                      <button type="button" className="w-full rounded-lg p-2 text-left text-xs hover:bg-[var(--ob-hover)]"
                        disabled={attachments.some(item => item.id === "sample-september")}
                        onClick={() => {
                          setAttachments(items => [...items, {
                            id: "sample-september", filename: "fictional_attendance_sep.csv",
                            content_type: "text/csv", isSample: true,
                            content: "school,month,attendance_pct\nOakridge,September,94\nCedar,September,81",
                          }]);
                          setAttachMenuOpen(false);
                        }}>fictional_attendance_sep.csv</button>
                    </div>
                  </>
                )}
              </div>

              {draftMission ? <span className="px-2 text-sm text-[var(--ob-sub)]">{draftMission.mission.interpretation_model || "Local tools"}</span> : <ModelPicker picker={picker}/>}
              <div className="flex-1"/>
              <button type="button" aria-pressed={previewPlan} aria-label="Review plan before launch"
                title={previewPlan ? "Review before launch" : "Launch immediately"} onClick={() => setPreviewPlan(v=>!v)}>
                <ListChecks size={19}/>
              </button>
              <button type="button" aria-label="Mission limits" title="Mission limits" aria-expanded={limitsOpen}
                onClick={()=>setLimitsOpen(v=>!v)}><SlidersHorizontal size={17}/></button>
              <button type="button" aria-label="Send" className="composer-send" disabled={isSending || picker.loading || picker.unavailable || !!draftMission}
                onClick={()=>void handleSend()}>
                {isSending ? <span className="generating"><i/><i/><i/></span> : <ArrowUp size={21}/>}
              </button>
            </div>
          </div>
          {isSending && <div role="status" className="generating-label">Preparing your mission</div>}
        </div>
      </div>

      {/* Attachment preview modal */}
      {previewAttachment && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`Preview ${previewAttachment.filename}`}
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 pt-20"
          onClick={() => setPreviewAttachment(null)}
        >
          <div
            className="ob-popup w-[min(520px,94%)] rounded-[14px] border border-[var(--ob-edge)] bg-[var(--ob-rail)] p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-[var(--ob-ok)]" />
                <strong className="text-[13.5px] text-[var(--ob-ink)]">
                  {previewAttachment.filename}
                </strong>
                {previewAttachment.isSample && (
                  <span className="rounded bg-[var(--ob-soft)] px-1.5 py-0.5 text-[10px] text-[var(--ob-accent)]">
                    Fictional sample
                  </span>
                )}
              </div>
              <button
                type="button"
                aria-label="Close preview"
                onClick={() => setPreviewAttachment(null)}
                className="rounded-md p-1 text-[var(--ob-mut)] hover:bg-[var(--ob-hover)] hover:text-[var(--ob-ink)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <pre className="max-h-72 overflow-auto rounded-[8px] border border-[var(--ob-line)] bg-[var(--ob-well)] p-3 font-mono text-[11.5px] leading-relaxed text-[var(--ob-sub)]">
              {previewAttachment.content}
            </pre>
          </div>
        </div>
      )}
    </section>
  );
}
