import { useMemo, useState } from "react";
import {
  Check,
  FlaskConical,
  Palette,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  Users,
  X,
} from "lucide-react";
import { civitasApi } from "../api/civitasClient";
import { useCivitasStore } from "../store/useCivitasStore";
import {
  useOpenbotsStore,
  type BotAppearanceConfig,
} from "../store/useOpenbotsStore";
import {
  BotSprite,
  SPRITE_COLORS,
  spriteVariantForKey,
  type BotAnimState,
} from "./BotSprite";

const ALL_ANIM_STATES: BotAnimState[] = [
  "idle",
  "thinking",
  "working",
  "speaking",
  "complete",
  "sleep",
  "failed",
  "spawn",
];

const ACCESSORIES: BotAppearanceConfig["accessory"][] = [
  "none",
  "antenna",
  "visor",
  "crown",
];

type InspectorTab = "overview" | "appearance" | "test";

export function OpenbotsTeamView() {
  const { activeWorkspaceId, agents, catalog, createAgent } = useCivitasStore();
  const {
    groups,
    botAppearances,
    setBotAppearance,
    createGroup,
    toggleGroupMember,
  } = useOpenbotsStore();

  const [query, setQuery] = useState("");
  const [selectedBotId, setSelectedBotId] = useState<string | null>(
    agents[0]?.agent_id ?? null,
  );
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("overview");

  const [newBotOpen, setNewBotOpen] = useState(false);
  const [botSpec, setBotSpec] = useState("");
  const [botName, setBotName] = useState("");
  const [botOwner, setBotOwner] = useState("Operations");
  const [creatingBot, setCreatingBot] = useState(false);
  const [createBotErr, setCreateBotErr] = useState<string | null>(null);

  const [newGroupOpen, setNewGroupOpen] = useState(false);
  const [groupName, setGroupName] = useState("");
  const [groupSubtitle, setGroupSubtitle] = useState("");

  const selectedBot = useMemo(
    () =>
      agents.find((a) => a.agent_id === selectedBotId) ?? agents[0] ?? null,
    [agents, selectedBotId],
  );

  const botKey = selectedBot?.handle || selectedBot?.display_name || "bot";
  const defaultIdx = spriteVariantForKey(botKey);
  const currentSaved = botAppearances[botKey] ?? {
    shape: defaultIdx,
    color: SPRITE_COLORS[defaultIdx],
    eyes: defaultIdx,
    accessory: "none" as const,
  };

  const [draftAppearance, setDraftAppearance] =
    useState<BotAppearanceConfig | null>(null);
  const [previewState, setPreviewState] = useState<BotAnimState>("idle");
  const [savedNotice, setSavedNotice] = useState(false);

  const activeAppearance = draftAppearance ?? currentSaved;

  const [testTool, setTestTool] = useState("read_csv");
  const [testRunning, setTestRunning] = useState(false);
  const [testResult, setTestResult] = useState<{
    accepted: boolean;
    reason: string;
    tool: string;
  } | null>(null);

  const q = query.trim().toLowerCase();
  const filteredAgents = useMemo(
    () =>
      agents.filter(
        (a) =>
          !q ||
          a.display_name.toLowerCase().includes(q) ||
          a.handle.toLowerCase().includes(q) ||
          a.agent_owner.toLowerCase().includes(q) ||
          a.declared_skills.some((s) => s.toLowerCase().includes(q)),
      ),
    [agents, q],
  );

  const handleSelectBot = (agentId: string) => {
    setSelectedBotId(agentId);
    setDraftAppearance(null);
    setSavedNotice(false);
    setTestResult(null);
  };

  const handleSaveAppearance = () => {
    if (!selectedBot) return;
    setBotAppearance(botKey, activeAppearance);
    // Also save under display_name so any surface keyed by display_name matches
    if (selectedBot.display_name && selectedBot.display_name !== botKey) {
      setBotAppearance(selectedBot.display_name, activeAppearance);
    }
    setDraftAppearance(null);
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 2000);
  };

  const handleCreateBot = async () => {
    if (creatingBot) return;
    if (!botName.trim() && !botSpec.trim()) {
      setCreateBotErr("Provide a bot name or natural-language description.");
      return;
    }
    setCreatingBot(true);
    setCreateBotErr(null);
    try {
      const created = await createAgent({
        workspace_id: activeWorkspaceId,
        agent_owner: botOwner.trim() || "Operations",
        display_name: botName.trim() || undefined,
        natural_language_spec: botSpec.trim() || undefined,
      });
      setSelectedBotId(created.agent_id);
      setNewBotOpen(false);
      setBotName("");
      setBotSpec("");
    } catch (err) {
      setCreateBotErr(err instanceof Error ? err.message : String(err));
    } finally {
      setCreatingBot(false);
    }
  };

  const handleRunConfigTest = async () => {
    if (!selectedBot || testRunning) return;
    setTestRunning(true);
    setTestResult(null);
    try {
      const signed = await civitasApi.signSubmission({
        workspace_id: activeWorkspaceId,
        agent_id: selectedBot.agent_id,
        actor_owner: selectedBot.agent_owner,
        claimed_handle: selectedBot.handle,
        required_tool: testTool,
        payload: { config_test: true, tool: testTool },
      });
      const verified = await civitasApi.verifySubmission({
        envelope: signed,
        expected_agent_id: selectedBot.agent_id,
        expected_handle: selectedBot.handle,
        required_tool: testTool,
        record_nonce: false,
      });
      setTestResult({
        accepted: verified.accepted,
        reason: verified.reason,
        tool: testTool,
      });
    } catch (err) {
      setTestResult({
        accepted: false,
        reason: err instanceof Error ? err.message : String(err),
        tool: testTool,
      });
    } finally {
      setTestRunning(false);
    }
  };

  const availableTools = catalog?.tools.map((t) => t.id) ?? [
    "read_csv",
    "compute_stats",
    "route_lookup",
    "flood_override",
  ];

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden bg-[var(--ob-paper)] text-[var(--ob-ink)] md:flex-row">
      {/* Left: Team Roster & Groups */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden border-r border-[var(--ob-line)]">
        <div className="flex flex-wrap items-center gap-2 border-b border-[var(--ob-line)] bg-[var(--ob-rail)] px-4 py-3">
          <div className="flex h-8 min-w-[180px] flex-1 items-center gap-2 rounded-[6px] border border-[var(--ob-edge)] bg-[var(--ob-well)] px-2.5">
            <Search className="h-3.5 w-3.5 text-[var(--ob-mut)]" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search bots, owners, or skills"
              aria-label="Search team bots"
              className="min-w-0 flex-1 bg-transparent text-[12.5px] text-[var(--ob-ink)] placeholder:text-[var(--ob-mut)] focus:outline-none"
            />
          </div>
          <button
            type="button"
            onClick={() => setNewBotOpen(true)}
            className="inline-flex h-8 items-center gap-1.5 rounded-[7px] bg-[var(--ob-ink)] px-3 text-[12px] font-medium text-[var(--ob-paper)] hover:opacity-90"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>New bot</span>
          </button>
          <button
            type="button"
            onClick={() => setNewGroupOpen(true)}
            className="inline-flex h-8 items-center gap-1.5 rounded-[7px] border border-[var(--ob-edge)] bg-[var(--ob-block)] px-3 text-[12px] text-[var(--ob-sub)] hover:bg-[var(--ob-hover)]"
          >
            <Users className="h-3.5 w-3.5" />
            <span>New group</span>
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          {/* Groups section */}
          <div className="mb-5">
            <h2 className="mb-2 text-[11.5px] font-medium uppercase tracking-wide text-[var(--ob-mut)]">
              Groups ({groups.length})
            </h2>
            <div className="grid gap-2 sm:grid-cols-2">
              {groups.map((g) => (
                <div
                  key={g.id}
                  className="rounded-[9px] border border-[var(--ob-line)] bg-[var(--ob-rail)] p-3"
                >
                  <div className="text-[13px] font-medium text-[var(--ob-ink)]">
                    {g.name}
                  </div>
                  <div className="mt-0.5 text-[11.5px] text-[var(--ob-mut)]">
                    {g.subtitle}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {g.memberHandles.map((h) => (
                      <span
                        key={h}
                        className="rounded bg-[var(--ob-hover)] px-1.5 py-0.5 text-[10.5px] text-[var(--ob-sub)]"
                      >
                        {h}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Bots section */}
          <h2 className="mb-2 text-[11.5px] font-medium uppercase tracking-wide text-[var(--ob-mut)]">
            Bots ({filteredAgents.length})
          </h2>
          <div className="space-y-0.5">
            {filteredAgents.map((bot) => {
              const selected = selectedBot?.agent_id === bot.agent_id;
              const unavailable = bot.availability !== "available";
              return (
                <button
                  key={bot.agent_id}
                  type="button"
                  onClick={() => handleSelectBot(bot.agent_id)}
                  className={`flex w-full items-center gap-2.5 rounded-[12px] border px-3 py-2 text-left transition-colors ${
                    selected
                      ? "border-[var(--ob-accent)] bg-[var(--ob-soft)]"
                      : "border-transparent hover:bg-[var(--ob-hover)]"
                  }`}
                >
                  <BotSprite
                    seed={bot.handle || bot.display_name}
                    size={38}
                    state={unavailable ? "sleep" : "idle"}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <strong className="truncate text-[13px] font-medium text-[var(--ob-ink)]">
                        {bot.display_name}
                      </strong>
                      <span className="text-[11px] text-[var(--ob-mut)]">
                        {bot.handle}
                      </span>
                    </div>
                    <div className="truncate text-[11.5px] text-[var(--ob-mut)]">
                      ·{" "}
                      {bot.declared_skills.slice(0, 2).map(skill => skill.replaceAll("-", " ")).join(", ") || "General"}
                    </div>
                  </div>
                  <span
                    className={`text-[11px] font-medium ${
                      unavailable ? "text-[var(--ob-warn)]" : "text-[var(--ob-ok)]"
                    }`}
                  >
                    {bot.availability}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Right: Bot Inspector, Customizer & Config Test */}
      {selectedBot && (
        <aside
          aria-label="Bot details and customization"
          className="flex min-h-0 w-full flex-col bg-[var(--ob-rail)] md:w-[370px] md:flex-none"
        >
          <div className="flex items-center gap-3 border-b border-[var(--ob-line)] px-4 py-3">
            <BotSprite
              seed={botKey}
              size={32}
              appearance={activeAppearance}
              state={inspectorTab === "appearance" ? previewState : "idle"}
            />
            <div className="min-w-0 flex-1">
              <div className="truncate text-[14px] font-semibold text-[var(--ob-ink)]">
                {selectedBot.display_name}
              </div>
              <div className="text-[11.5px] text-[var(--ob-mut)]">
                {selectedBot.handle} · {selectedBot.agent_owner}
              </div>
            </div>
          </div>

          <nav className="flex h-10 flex-none items-center gap-4 border-b border-[var(--ob-line)] px-4">
            {(
              [
                ["overview", "Overview"],
                ["appearance", "Appearance"],
                ["test", "Config test"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setInspectorTab(id)}
                className={`h-full text-[12px] ${
                  inspectorTab === id
                    ? "border-b-2 border-[var(--ob-ink)] font-medium text-[var(--ob-ink)]"
                    : "text-[var(--ob-mut)] hover:text-[var(--ob-ink)]"
                }`}
              >
                {label}
              </button>
            ))}
          </nav>

          <div className="min-h-0 flex-1 overflow-y-auto p-4 text-[12.5px]">
            {inspectorTab === "overview" && (
              <div className="space-y-4">
                {selectedBot.availability !== "available" && (
                  <div className="rounded-[8px] border border-[var(--ob-warn)]/40 bg-[var(--ob-warn)]/10 p-2.5 text-[11.5px] text-[var(--ob-ink)]">
                    Skipped during automatic recruitment because status is{" "}
                    <strong>{selectedBot.availability}</strong>. Mentions express
                    a preference and cannot bypass eligibility policy.
                  </div>
                )}

                <div className="divide-y divide-[var(--ob-line)] rounded-[9px] border border-[var(--ob-edge)] bg-[var(--ob-block)] px-3">
                  <div className="flex justify-between py-2">
                    <span className="text-[var(--ob-mut)]">Owner</span>
                    <span>{selectedBot.agent_owner}</span>
                  </div>
                  <div className="flex justify-between py-2">
                    <span className="text-[var(--ob-mut)]">Standing</span>
                    <span className="text-[var(--ob-ok)]">
                      {selectedBot.historical_performance.verified_tasks} verified ·{" "}
                      {selectedBot.historical_performance.rejected_tasks} rejected
                    </span>
                  </div>
                  <div className="flex justify-between py-2">
                    <span className="text-[var(--ob-mut)]">Approved tools</span>
                    <span className="max-w-[190px] truncate text-right text-[var(--ob-sub)]">
                      {selectedBot.approved_tools.join(", ") || "None"}
                    </span>
                  </div>
                </div>

                <div>
                  <div className="mb-1.5 text-[11px] font-medium text-[var(--ob-mut)]">
                    Group membership
                  </div>
                  <div className="space-y-1">
                    {groups.map((g) => {
                      const handle = selectedBot.handle.startsWith("@")
                        ? selectedBot.handle
                        : `@${selectedBot.handle}`;
                      const member = g.memberHandles.includes(handle);
                      return (
                        <label
                          key={g.id}
                          className="flex cursor-pointer items-center justify-between rounded-[7px] border border-[var(--ob-line)] bg-[var(--ob-block)] px-3 py-2 text-[12px]"
                        >
                          <span>{g.name}</span>
                          <input
                            type="checkbox"
                            checked={member}
                            onChange={() => toggleGroupMember(g.id, handle)}
                            className="h-4 w-4 accent-[var(--ob-accent)]"
                          />
                        </label>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            {inspectorTab === "appearance" && (
              <div className="space-y-4">
                {/* Large preview + 8 state selector */}
                <div className="flex flex-col items-center rounded-[10px] border border-[var(--ob-edge)] bg-[var(--ob-canvas)] py-5">
                  <BotSprite
                    seed={botKey}
                    size={56}
                    appearance={activeAppearance}
                    state={previewState}
                  />
                  <div className="mt-3 flex flex-wrap justify-center gap-1 px-2">
                    {ALL_ANIM_STATES.map((st) => (
                      <button
                        key={st}
                        type="button"
                        onClick={() => setPreviewState(st)}
                        className={`rounded px-2 py-0.5 text-[10.5px] capitalize ${
                          previewState === st
                            ? "bg-[var(--ob-soft)] text-[var(--ob-accent)]"
                            : "text-[var(--ob-mut)] hover:bg-[var(--ob-hover)]"
                        }`}
                      >
                        {st}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Shape */}
                <div>
                  <div className="mb-1.5 text-[11px] text-[var(--ob-mut)]">
                    Shape
                  </div>
                  <div className="grid grid-cols-4 gap-2">
                    {([0, 1, 2, 3] as const).map((shape) => (
                      <button
                        key={shape}
                        type="button"
                        aria-label={`Shape ${shape + 1}`}
                        onClick={() =>
                          setDraftAppearance({ ...activeAppearance, shape })
                        }
                        className={`flex justify-center rounded-[7px] border py-2 ${
                          activeAppearance.shape === shape
                            ? "border-[var(--ob-accent)] bg-[var(--ob-soft)]"
                            : "border-[var(--ob-edge)] bg-[var(--ob-block)]"
                        }`}
                      >
                        <BotSprite
                          seed={botKey}
                          size={22}
                          appearance={{ ...activeAppearance, shape }}
                        />
                      </button>
                    ))}
                  </div>
                </div>

                {/* Color */}
                <div>
                  <div className="mb-1.5 text-[11px] text-[var(--ob-mut)]">
                    Color
                  </div>
                  <div className="flex gap-2">
                    {SPRITE_COLORS.map((color) => (
                      <button
                        key={color}
                        type="button"
                        aria-label={`Color ${color}`}
                        onClick={() =>
                          setDraftAppearance({ ...activeAppearance, color })
                        }
                        style={{ backgroundColor: color }}
                        className={`h-6 w-6 rounded-full border-2 ${
                          activeAppearance.color === color
                            ? "border-white scale-110"
                            : "border-transparent"
                        }`}
                      />
                    ))}
                  </div>
                </div>

                {/* Eyes */}
                <div>
                  <div className="mb-1.5 text-[11px] text-[var(--ob-mut)]">
                    Eyes
                  </div>
                  <div className="grid grid-cols-4 gap-2">
                    {([0, 1, 2, 3] as const).map((eyes) => (
                      <button
                        key={eyes}
                        type="button"
                        onClick={() =>
                          setDraftAppearance({ ...activeAppearance, eyes })
                        }
                        className={`rounded-[6px] border py-1 text-[11.5px] ${
                          activeAppearance.eyes === eyes
                            ? "border-[var(--ob-accent)] bg-[var(--ob-soft)] text-[var(--ob-accent)]"
                            : "border-[var(--ob-edge)] bg-[var(--ob-block)] text-[var(--ob-sub)]"
                        }`}
                      >
                        Style {eyes + 1}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Accessory */}
                <div>
                  <div className="mb-1.5 text-[11px] text-[var(--ob-mut)]">
                    Accessory
                  </div>
                  <div className="grid grid-cols-4 gap-2">
                    {ACCESSORIES.map((acc) => (
                      <button
                        key={acc}
                        type="button"
                        onClick={() =>
                          setDraftAppearance({
                            ...activeAppearance,
                            accessory: acc,
                          })
                        }
                        className={`rounded-[6px] border py-1 text-[11.5px] capitalize ${
                          activeAppearance.accessory === acc
                            ? "border-[var(--ob-accent)] bg-[var(--ob-soft)] text-[var(--ob-accent)]"
                            : "border-[var(--ob-edge)] bg-[var(--ob-block)] text-[var(--ob-sub)]"
                        }`}
                      >
                        {acc}
                      </button>
                    ))}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={handleSaveAppearance}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-[7px] bg-[var(--ob-ink)] py-2 text-[12px] font-medium text-[var(--ob-paper)] hover:opacity-90"
                >
                  {savedNotice ? (
                    <>
                      <Check className="h-3.5 w-3.5" />
                      <span>Saved across workspace</span>
                    </>
                  ) : (
                    <>
                      <Palette className="h-3.5 w-3.5" />
                      <span>Save appearance</span>
                    </>
                  )}
                </button>
              </div>
            )}

            {inspectorTab === "test" && (
              <div className="space-y-3">
                <div className="rounded-[8px] border border-[var(--ob-accent)]/40 bg-[var(--ob-soft)] px-3 py-2 text-[11.5px] text-[var(--ob-accent)]">
                  Configuration test only — isolated from accepted mission work.
                </div>
                <label className="block text-[11.5px] text-[var(--ob-mut)]">
                  Tool permission to verify
                  <select
                    aria-label="Tool to test"
                    value={testTool}
                    onChange={(e) => setTestTool(e.target.value)}
                    className="mt-1 w-full rounded-[6px] border border-[var(--ob-edge)] bg-[var(--ob-block)] px-2.5 py-1.5 text-[12px] text-[var(--ob-ink)]"
                  >
                    {availableTools.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  disabled={testRunning}
                  onClick={() => void handleRunConfigTest()}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-[7px] bg-[var(--ob-ink)] py-2 text-[12px] font-medium text-[var(--ob-paper)] disabled:opacity-50"
                >
                  <FlaskConical className="h-3.5 w-3.5" />
                  <span>{testRunning ? "Testing…" : "Run permission test"}</span>
                </button>

                {testResult && (
                  <div
                    role="status"
                    className={`rounded-[9px] border p-3 text-[12px] ${
                      testResult.accepted
                        ? "border-[var(--ob-ok)]/50 bg-[var(--ob-ok)]/10 text-[var(--ob-ink)]"
                        : "border-[var(--ob-danger)]/50 bg-[var(--ob-danger)]/10 text-[var(--ob-ink)]"
                    }`}
                  >
                    <div className="flex items-center gap-1.5 font-medium">
                      {testResult.accepted ? (
                        <ShieldCheck className="h-4 w-4 text-[var(--ob-ok)]" />
                      ) : (
                        <ShieldAlert className="h-4 w-4 text-[var(--ob-danger)]" />
                      )}
                      <span>
                        {testResult.accepted
                          ? `Authorized for ${testResult.tool}`
                          : `Blocked for ${testResult.tool}`}
                      </span>
                    </div>
                    <p className="mt-1 text-[11.5px] text-[var(--ob-sub)]">
                      {testResult.reason}
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        </aside>
      )}

      {/* Create Bot Modal */}
      {newBotOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Create new bot"
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 pt-20"
          onClick={() => setNewBotOpen(false)}
        >
          <div
            className="ob-popup w-[min(460px,94%)] rounded-[14px] border border-[var(--ob-edge)] bg-[var(--ob-rail)] p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between">
              <strong className="text-[14px] text-[var(--ob-ink)]">
                Create new bot
              </strong>
              <button
                type="button"
                aria-label="Close"
                onClick={() => setNewBotOpen(false)}
                className="rounded p-1 text-[var(--ob-mut)] hover:bg-[var(--ob-hover)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {createBotErr && (
              <div className="mb-3 rounded bg-[var(--ob-danger)]/15 px-2.5 py-1.5 text-[12px] text-[var(--ob-danger)]">
                {createBotErr}
              </div>
            )}
            <div className="space-y-3">
              <label className="block text-[11.5px] text-[var(--ob-mut)]">
                Natural-language description
                <textarea
                  value={botSpec}
                  onChange={(e) => setBotSpec(e.target.value)}
                  rows={2}
                  placeholder="Create a policy reader that checks municipal flood memos..."
                  className="mt-1 w-full rounded-[7px] border border-[var(--ob-edge)] bg-[var(--ob-well)] px-2.5 py-1.5 text-[12.5px] text-[var(--ob-ink)]"
                />
              </label>
              <div className="grid grid-cols-2 gap-2">
                <label className="text-[11.5px] text-[var(--ob-mut)]">
                  Display name
                  <input
                    value={botName}
                    onChange={(e) => setBotName(e.target.value)}
                    placeholder="Kit"
                    className="mt-1 w-full rounded-[7px] border border-[var(--ob-edge)] bg-[var(--ob-well)] px-2.5 py-1.5 text-[12.5px] text-[var(--ob-ink)]"
                  />
                </label>
                <label className="text-[11.5px] text-[var(--ob-mut)]">
                  Owner
                  <input
                    value={botOwner}
                    onChange={(e) => setBotOwner(e.target.value)}
                    className="mt-1 w-full rounded-[7px] border border-[var(--ob-edge)] bg-[var(--ob-well)] px-2.5 py-1.5 text-[12.5px] text-[var(--ob-ink)]"
                  />
                </label>
              </div>
              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setNewBotOpen(false)}
                  className="rounded-[7px] border border-[var(--ob-edge)] px-3 py-1.5 text-[12px] text-[var(--ob-sub)]"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={creatingBot}
                  onClick={() => void handleCreateBot()}
                  className="rounded-[7px] bg-[var(--ob-ink)] px-3 py-1.5 text-[12px] font-medium text-[var(--ob-paper)] disabled:opacity-50"
                >
                  {creatingBot ? "Creating…" : "Create bot"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Create Group Modal */}
      {newGroupOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Create new group"
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 pt-20"
          onClick={() => setNewGroupOpen(false)}
        >
          <div
            className="ob-popup w-[min(420px,94%)] rounded-[14px] border border-[var(--ob-edge)] bg-[var(--ob-rail)] p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between">
              <strong className="text-[14px] text-[var(--ob-ink)]">
                Create new group
              </strong>
              <button
                type="button"
                aria-label="Close"
                onClick={() => setNewGroupOpen(false)}
                className="rounded p-1 text-[var(--ob-mut)] hover:bg-[var(--ob-hover)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3">
              <label className="block text-[11.5px] text-[var(--ob-mut)]">
                Group name
                <input
                  value={groupName}
                  onChange={(e) => setGroupName(e.target.value)}
                  placeholder="Transit Audit"
                  className="mt-1 w-full rounded-[7px] border border-[var(--ob-edge)] bg-[var(--ob-well)] px-2.5 py-1.5 text-[12.5px] text-[var(--ob-ink)]"
                />
              </label>
              <label className="block text-[11.5px] text-[var(--ob-mut)]">
                Description
                <input
                  value={groupSubtitle}
                  onChange={(e) => setGroupSubtitle(e.target.value)}
                  placeholder="Route and authorization reviewers"
                  className="mt-1 w-full rounded-[7px] border border-[var(--ob-edge)] bg-[var(--ob-well)] px-2.5 py-1.5 text-[12.5px] text-[var(--ob-ink)]"
                />
              </label>
              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setNewGroupOpen(false)}
                  className="rounded-[7px] border border-[var(--ob-edge)] px-3 py-1.5 text-[12px] text-[var(--ob-sub)]"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={!groupName.trim()}
                  onClick={() => {
                    createGroup(groupName, groupSubtitle, []);
                    setGroupName("");
                    setGroupSubtitle("");
                    setNewGroupOpen(false);
                  }}
                  className="rounded-[7px] bg-[var(--ob-ink)] px-3 py-1.5 text-[12px] font-medium text-[var(--ob-paper)] disabled:opacity-40"
                >
                  Create group
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
