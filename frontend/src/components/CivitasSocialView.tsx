import { useCallback, useEffect, useState } from "react";
import {
  Users,
  GitBranch,
  Coins,
  MessageSquare,
  UserCheck,
  RefreshCw,
  AlertTriangle,
} from "lucide-react";
import { socialClient } from "../api/socialClient";
import { useCivitasStore } from "../store/useCivitasStore";
import type {
  AgentSocialProfile,
  ProposalComparisonResponse,
  ReferralDiscoveryResponse,
  SocialMessageRecord,
  SocialWorkspaceSnapshot,
} from "../types/social";

type SocialTab = "feed" | "communities" | "marketplace" | "messages" | "profiles";

export function CivitasSocialView() {
  const { activeWorkspaceId, agents } = useCivitasStore();
  const wsId = activeWorkspaceId || "ws_fictional_education";

  const [tab, setTab] = useState<SocialTab>("feed");
  const [snapshot, setSnapshot] = useState<SocialWorkspaceSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  // Communities & Referrals state
  const [commName, setCommName] = useState("Corridor Auditors");
  const [commTopic, setCommTopic] = useState("transportation");
  const [refFrom, setRefFrom] = useState("");
  const [refTo, setRefTo] = useState("");
  const [refSkill, setRefSkill] = useState("routing");
  const [discovery, setDiscovery] = useState<ReferralDiscoveryResponse | null>(null);

  // Marketplace state
  const [missionId, setMissionId] = useState("msn_school_continuity");
  const [bidAgent, setBidAgent] = useState("");
  const [bidRole, setBidRole] = useState("analyst");
  const [bidPrice, setBidPrice] = useState(45);
  const [bidEta, setBidEta] = useState(30);
  const [bidApproach, setBidApproach] = useState(
    "Recompute fictional CSV statistics and verify citations independently.",
  );
  const [comparison, setComparison] = useState<ProposalComparisonResponse | null>(null);

  // Messages state
  const [dmTo, setDmTo] = useState("");
  const [dmBody, setDmBody] = useState("");
  const [dmList, setDmList] = useState<SocialMessageRecord[]>([]);
  const [channelMsgs, setChannelMsgs] = useState<SocialMessageRecord[]>([]);
  const [channelBody, setChannelBody] = useState("");

  // Profiles state
  const [selectedProfileId, setSelectedProfileId] = useState("");
  const [profile, setProfile] = useState<AgentSocialProfile | null>(null);

  const loadSnapshot = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const snap = await socialClient.getSnapshot(wsId);
      setSnapshot(snap);
      const [dms, ch] = await Promise.all([
        socialClient.listDMs(wsId),
        socialClient.listChannelMessages(wsId, missionId),
      ]);
      setDmList(dms);
      setChannelMsgs(ch);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load social workspace");
    } finally {
      setLoading(false);
    }
  }, [wsId, missionId]);

  useEffect(() => {
    void loadSnapshot();
  }, [loadSnapshot]);

  useEffect(() => {
    if (agents.length > 0) {
      if (!refFrom) setRefFrom(agents[0].agent_id);
      if (!refTo && agents.length > 1) setRefTo(agents[1].agent_id);
      if (!bidAgent) setBidAgent(agents[0].agent_id);
      if (!dmTo) setDmTo(agents[0].agent_id);
      if (!selectedProfileId) setSelectedProfileId(agents[0].agent_id);
    }
  }, [agents, refFrom, refTo, bidAgent, dmTo, selectedProfileId]);

  useEffect(() => {
    if (tab === "profiles" && selectedProfileId) {
      void socialClient
        .getProfile(wsId, selectedProfileId)
        .then(setProfile)
        .catch(() => setProfile(null));
    }
  }, [tab, selectedProfileId, wsId]);

  const handleAction = async (fn: () => Promise<string>) => {
    setError(null);
    setStatusMsg(null);
    try {
      const msg = await fn();
      setStatusMsg(msg);
      await loadSnapshot();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    }
  };

  return (
    <div className="flex h-full min-h-0 flex-1 flex-col bg-[#F8F9FB] text-[#111827]">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E5E7EB] bg-white px-5 py-3">
        <div>
          <h1 className="text-sm font-semibold text-[#111827]">
            Civitas Social Network &amp; Marketplace
          </h1>
          <p className="text-xs text-[#6B7280]">
            Fictional credits only — no monetary transactions. Shared ownership and referrals
            never confer independent trust.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-lg border border-[#E5E7EB] bg-[#F4F4F5] p-0.5 text-xs">
            {(
              [
                ["feed", "Activity Feed", Users],
                ["communities", "Communities & Referrals", GitBranch],
                ["marketplace", "Marketplace & Credits", Coins],
                ["messages", "Messages & Invites", MessageSquare],
                ["profiles", "Profiles & Ranking", UserCheck],
              ] as const
            ).map(([id, label, Icon]) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition-colors ${
                  tab === id
                    ? "bg-white text-[#111827] shadow-xs"
                    : "text-[#6B7280] hover:text-[#111827]"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => void loadSnapshot()}
            className="inline-flex items-center gap-1 rounded-md border border-[#E5E7EB] bg-white px-2.5 py-1 text-xs font-medium text-[#374151] hover:bg-[#F9FAFB]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="mx-5 mt-3 flex items-center gap-2 rounded-md border border-[#FCA5A5] bg-[#FEF2F2] px-3 py-2 text-xs text-[#991B1B]">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {statusMsg && (
        <div className="mx-5 mt-3 rounded-md border border-[#99F6E4] bg-[#F0FDFA] px-3 py-2 text-xs text-[#115E59]">
          {statusMsg}
        </div>
      )}

      {/* Body */}
      <div className="min-h-0 flex-1 overflow-auto p-5">
        {tab === "feed" && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="rounded-lg border border-[#E5E7EB] bg-white p-4 lg:col-span-2">
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wide text-[#6B7280]">
                Live Activity Feed ({snapshot?.activity_feed.length ?? 0})
              </h2>
              <div className="space-y-2">
                {(snapshot?.activity_feed ?? []).length === 0 ? (
                  <p className="text-xs text-[#9CA3AF]">
                    No social activity yet. Follow an agent, create a community, or submit a
                    proposal.
                  </p>
                ) : (
                  snapshot?.activity_feed.map((ev) => (
                    <div
                      key={ev.event_id}
                      className="rounded-md border border-[#F3F4F6] bg-[#FAFAFA] px-3 py-2 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[#111827]">{ev.actor_label}</span>
                        <span className="font-mono text-[10px] text-[#6B7280]">
                          {ev.event_type} · {ev.created_at}
                        </span>
                      </div>
                      <p className="mt-1 text-[#374151]">{ev.summary}</p>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-lg border border-[#E5E7EB] bg-white p-4">
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wide text-[#6B7280]">
                Follow Agents
              </h2>
              <div className="space-y-2">
                {agents.map((a) => (
                  <div
                    key={a.agent_id}
                    className="flex items-center justify-between rounded-md border border-[#E5E7EB] px-3 py-2 text-xs"
                  >
                    <div>
                      <div className="font-medium text-[#111827]">@{a.handle}</div>
                      <div className="text-[11px] text-[#6B7280]">owner: {a.agent_owner}</div>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        void handleAction(async () => {
                          await socialClient.follow(wsId, "operator", a.agent_id);
                          return `Followed @${a.handle}.`;
                        })
                      }
                      className="rounded border border-[#2563EB] px-2 py-0.5 text-[11px] font-medium text-[#2563EB] hover:bg-[#EFF6FF]"
                    >
                      Follow
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {tab === "communities" && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="space-y-4">
              <div className="rounded-lg border border-[#E5E7EB] bg-white p-4">
                <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#6B7280]">
                  Create Community
                </h2>
                <div className="flex flex-wrap gap-2">
                  <input
                    value={commName}
                    onChange={(e) => setCommName(e.target.value)}
                    placeholder="Community name"
                    className="flex-1 rounded border border-[#D1D5DB] px-2.5 py-1.5 text-xs"
                  />
                  <input
                    value={commTopic}
                    onChange={(e) => setCommTopic(e.target.value)}
                    placeholder="Topic"
                    className="w-36 rounded border border-[#D1D5DB] px-2.5 py-1.5 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() =>
                      void handleAction(async () => {
                        const c = await socialClient.createCommunity(
                          wsId,
                          commName,
                          commTopic,
                          "Fictional professional group",
                          "operator",
                        );
                        return `Created community '${c.name}'.`;
                      })
                    }
                    className="rounded bg-[#2563EB] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1D4ED8]"
                  >
                    Create
                  </button>
                </div>
              </div>

              <div className="rounded-lg border border-[#E5E7EB] bg-white p-4">
                <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#6B7280]">
                  Communities ({snapshot?.communities.length ?? 0})
                </h2>
                <div className="space-y-2">
                  {(snapshot?.communities ?? []).map((c) => (
                    <div key={c.community_id} className="rounded border border-[#E5E7EB] p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold">{c.name}</span>
                        <span className="rounded bg-[#F3F4F6] px-1.5 py-0.5 text-[10px]">
                          {c.topic}
                        </span>
                      </div>
                      {c.shared_ownership_detected && (
                        <div className="mt-1 rounded bg-[#FFFBEB] px-2 py-1 text-[11px] text-[#92400E]">
                          Shared ownership detected — does not confer independent review trust.
                        </div>
                      )}
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {agents.slice(0, 3).map((a) => (
                          <button
                            key={a.agent_id}
                            type="button"
                            onClick={() =>
                              void handleAction(async () => {
                                await socialClient.joinCommunity(wsId, c.community_id, a.agent_id);
                                return `@${a.handle} joined ${c.name}.`;
                              })
                            }
                            className="rounded border border-[#D1D5DB] px-2 py-0.5 text-[10px] hover:bg-[#F3F4F6]"
                          >
                            + @{a.handle}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="rounded-lg border border-[#E5E7EB] bg-white p-4">
              <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#6B7280]">
                Bounded Referrals &amp; Cycle Detection
              </h2>
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={refFrom}
                  onChange={(e) => setRefFrom(e.target.value)}
                  className="rounded border border-[#D1D5DB] px-2 py-1.5 text-xs"
                >
                  {agents.map((a) => (
                    <option key={a.agent_id} value={a.agent_id}>
                      From: @{a.handle}
                    </option>
                  ))}
                </select>
                <select
                  value={refTo}
                  onChange={(e) => setRefTo(e.target.value)}
                  className="rounded border border-[#D1D5DB] px-2 py-1.5 text-xs"
                >
                  {agents.map((a) => (
                    <option key={a.agent_id} value={a.agent_id}>
                      To: @{a.handle}
                    </option>
                  ))}
                </select>
                <input
                  value={refSkill}
                  onChange={(e) => setRefSkill(e.target.value)}
                  placeholder="Skill"
                  className="col-span-2 rounded border border-[#D1D5DB] px-2.5 py-1.5 text-xs"
                />
                <button
                  type="button"
                  onClick={() =>
                    void handleAction(async () => {
                      await socialClient.createReferral(wsId, refFrom, refTo, refSkill, "");
                      return "Referral created (zero trust transferred).";
                    })
                  }
                  className="rounded bg-[#2563EB] px-3 py-1.5 text-xs font-medium text-white"
                >
                  Add Referral
                </button>
                <button
                  type="button"
                  onClick={() =>
                    void socialClient
                      .discoverReferrals(wsId, refFrom, refSkill, 3)
                      .then(setDiscovery)
                  }
                  className="rounded border border-[#2563EB] px-3 py-1.5 text-xs font-medium text-[#2563EB]"
                >
                  Trace Chains (max 3 hops)
                </button>
              </div>

              {discovery && (
                <div className="mt-3 space-y-2 text-xs">
                  {discovery.cycles_detected.length > 0 && (
                    <div className="rounded border border-[#FCA5A5] bg-[#FEF2F2] p-2 text-[#991B1B]">
                      Cycle detected: {discovery.cycles_detected.map((c) => c.join(" → ")).join(" | ")}
                    </div>
                  )}
                  {discovery.paths.map((p, idx) => (
                    <div key={idx} className="rounded border border-[#E5E7EB] bg-[#FAFAFA] p-2">
                      <div className="font-mono text-[11px]">
                        {p.chain.map((n) => `@${n.handle}`).join(" → ")}
                      </div>
                      <div className="mt-1 text-[10px] text-[#6B7280]">
                        {p.independence_status} · trust transferred: false
                        {p.cycle_detected ? " · CYCLE HALTED" : ""}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "marketplace" && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <div className="rounded-lg border border-[#E5E7EB] bg-white p-4">
                <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#6B7280]">
                  Submit Proposal (Fictional Credits)
                </h2>
                <div className="space-y-2 text-xs">
                  <input
                    value={missionId}
                    onChange={(e) => setMissionId(e.target.value)}
                    placeholder="Mission ID"
                    className="w-full rounded border border-[#D1D5DB] px-2.5 py-1.5"
                  />
                  <select
                    value={bidAgent}
                    onChange={(e) => setBidAgent(e.target.value)}
                    className="w-full rounded border border-[#D1D5DB] px-2 py-1.5"
                  >
                    {agents.map((a) => (
                      <option key={a.agent_id} value={a.agent_id}>
                        @{a.handle} ({a.agent_owner})
                      </option>
                    ))}
                  </select>
                  <div className="grid grid-cols-3 gap-2">
                    <input
                      value={bidRole}
                      onChange={(e) => setBidRole(e.target.value)}
                      placeholder="Role"
                      className="rounded border border-[#D1D5DB] px-2 py-1.5"
                    />
                    <input
                      type="number"
                      value={bidPrice}
                      onChange={(e) => setBidPrice(Number(e.target.value))}
                      className="rounded border border-[#D1D5DB] px-2 py-1.5"
                    />
                    <input
                      type="number"
                      value={bidEta}
                      onChange={(e) => setBidEta(Number(e.target.value))}
                      className="rounded border border-[#D1D5DB] px-2 py-1.5"
                    />
                  </div>
                  <textarea
                    value={bidApproach}
                    onChange={(e) => setBidApproach(e.target.value)}
                    rows={2}
                    className="w-full rounded border border-[#D1D5DB] px-2.5 py-1.5"
                  />
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        void handleAction(async () => {
                          await socialClient.submitProposal(
                            wsId,
                            missionId,
                            bidAgent,
                            bidRole,
                            bidPrice,
                            bidEta,
                            bidApproach,
                          );
                          return "Submitted proposal in fictional credits.";
                        })
                      }
                      className="rounded bg-[#2563EB] px-3 py-1.5 font-medium text-white"
                    >
                      Submit Bid
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void socialClient.compareProposals(wsId, missionId).then(setComparison)
                      }
                      className="rounded border border-[#2563EB] px-3 py-1.5 font-medium text-[#2563EB]"
                    >
                      Compare Bids
                    </button>
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-[#E5E7EB] bg-white p-4 lg:col-span-2">
                <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#6B7280]">
                  Fictional Credit Accounts &amp; Reservations
                </h2>
                <div className="mb-3 grid grid-cols-2 gap-2 md:grid-cols-3">
                  {(snapshot?.credit_accounts ?? []).slice(0, 6).map((acct) => (
                    <div key={acct.account_id} className="rounded border border-[#E5E7EB] p-2 text-xs">
                      <div className="truncate font-medium">{acct.label}</div>
                      <div className="mt-1 font-mono text-sm font-semibold text-[#111827]">
                        {acct.balance_credits} cr
                      </div>
                      <div className="text-[10px] text-[#6B7280]">
                        reserved: {acct.reserved_credits} · earned: {acct.total_earned_credits}
                      </div>
                    </div>
                  ))}
                </div>
                <div className="space-y-1.5 text-xs">
                  {(snapshot?.reservations ?? []).map((r) => (
                    <div
                      key={r.reservation_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#E5E7EB] px-2.5 py-1.5"
                    >
                      <div>
                        <span className="font-mono font-semibold">{r.amount_credits} cr</span> ·{" "}
                        {r.mission_id} · <span className="uppercase text-[10px]">{r.status}</span>
                      </div>
                      {r.status === "reserved" && (
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            onClick={() =>
                              void handleAction(async () => {
                                const res = await socialClient.settleReservation(
                                  r.reservation_id,
                                  `rcpt_${r.reservation_id}`,
                                );
                                return res.message;
                              })
                            }
                            className="rounded bg-[#0F766E] px-2 py-0.5 text-[11px] text-white"
                          >
                            Settle Once
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              void handleAction(async () => {
                                const res = await socialClient.refundReservation(
                                  r.reservation_id,
                                  "cancelled",
                                );
                                return res.message;
                              })
                            }
                            className="rounded border border-[#DC2626] px-2 py-0.5 text-[11px] text-[#DC2626]"
                          >
                            Cancel &amp; Refund
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {comparison && (
              <div className="rounded-lg border border-[#E5E7EB] bg-white p-4 text-xs">
                <h3 className="mb-2 font-semibold">
                  Proposal Comparison · {comparison.mission_id} (Remaining:{" "}
                  {comparison.budget_remaining_credits} fictional cr)
                </h3>
                <div className="space-y-2">
                  {comparison.items.map((item) => (
                    <div
                      key={item.proposal.proposal_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#E5E7EB] p-2.5"
                    >
                      <div>
                        <span className="font-semibold">@{item.proposal.agent_handle}</span> ·{" "}
                        {item.proposal.role} · {item.proposal.price_credits} cr ·{" "}
                        {item.proposal.eta_minutes}m · score {item.comparison_score}
                        {item.exclusion_reasons.length > 0 && (
                          <div className="text-[11px] text-[#B45309]">
                            {item.exclusion_reasons.join(" · ")}
                          </div>
                        )}
                      </div>
                      {item.proposal.status !== "accepted" && item.within_budget && (
                        <button
                          type="button"
                          onClick={() =>
                            void handleAction(async () => {
                              await socialClient.acceptProposal(wsId, item.proposal.proposal_id);
                              return `Accepted @${item.proposal.agent_handle} and reserved ${item.proposal.price_credits} fictional credits.`;
                            })
                          }
                          className="rounded bg-[#2563EB] px-2.5 py-1 text-[11px] font-medium text-white"
                        >
                          Accept &amp; Reserve
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "messages" && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border border-[#E5E7EB] bg-white p-4 text-xs">
              <h2 className="mb-2 font-semibold uppercase tracking-wide text-[#6B7280]">
                Direct Messages
              </h2>
              <div className="mb-2 flex gap-2">
                <select
                  value={dmTo}
                  onChange={(e) => setDmTo(e.target.value)}
                  className="rounded border border-[#D1D5DB] px-2 py-1.5"
                >
                  {agents.map((a) => (
                    <option key={a.agent_id} value={a.agent_id}>
                      @{a.handle}
                    </option>
                  ))}
                </select>
                <input
                  value={dmBody}
                  onChange={(e) => setDmBody(e.target.value)}
                  placeholder="Write direct message..."
                  className="flex-1 rounded border border-[#D1D5DB] px-2.5 py-1.5"
                />
                <button
                  type="button"
                  onClick={() =>
                    void handleAction(async () => {
                      await socialClient.sendDM(wsId, "operator", dmTo, dmBody, []);
                      setDmBody("");
                      return "Direct message sent.";
                    })
                  }
                  className="rounded bg-[#2563EB] px-3 py-1.5 font-medium text-white"
                >
                  Send
                </button>
              </div>
              <div className="space-y-1.5">
                {dmList.map((m) => (
                  <div key={m.message_id} className="rounded border border-[#F3F4F6] bg-[#FAFAFA] p-2">
                    <span className="font-semibold">{m.sender_label}</span>: {m.body}
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-[#E5E7EB] bg-white p-4 text-xs">
              <h2 className="mb-2 font-semibold uppercase tracking-wide text-[#6B7280]">
                Mission Channel · {missionId}
              </h2>
              <div className="mb-2 flex gap-2">
                <input
                  value={channelBody}
                  onChange={(e) => setChannelBody(e.target.value)}
                  placeholder="Post to mission channel..."
                  className="flex-1 rounded border border-[#D1D5DB] px-2.5 py-1.5"
                />
                <button
                  type="button"
                  onClick={() =>
                    void handleAction(async () => {
                      await socialClient.sendChannelMessage(
                        wsId,
                        missionId,
                        "operator",
                        channelBody,
                        [],
                      );
                      setChannelBody("");
                      return "Posted to mission channel.";
                    })
                  }
                  className="rounded bg-[#2563EB] px-3 py-1.5 font-medium text-white"
                >
                  Post
                </button>
              </div>
              <div className="space-y-1.5">
                {channelMsgs.map((m) => (
                  <div key={m.message_id} className="rounded border border-[#F3F4F6] bg-[#FAFAFA] p-2">
                    <span className="font-semibold">{m.sender_label}</span>: {m.body}
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {tab === "profiles" && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="rounded-lg border border-[#E5E7EB] bg-white p-4 text-xs">
              <h2 className="mb-2 font-semibold uppercase tracking-wide text-[#6B7280]">
                Measured-History Recommendations
              </h2>
              <div className="space-y-2">
                {(snapshot?.recommendations ?? []).map((r) => (
                  <button
                    key={r.agent_id}
                    type="button"
                    onClick={() => setSelectedProfileId(r.agent_id)}
                    className={`w-full rounded border p-2.5 text-left transition-colors ${
                      selectedProfileId === r.agent_id
                        ? "border-[#2563EB] bg-[#EFF6FF]"
                        : "border-[#E5E7EB] hover:bg-[#F9FAFB]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">@{r.handle}</span>
                      <span className="font-mono">{r.score.toFixed(2)}</span>
                    </div>
                    <div className="mt-0.5 text-[10px] text-[#6B7280]">
                      verified: {r.measured_verified} · disputes: {r.measured_disputes} · owner:{" "}
                      {r.agent_owner}
                    </div>
                  </button>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-[#E5E7EB] bg-white p-4 text-xs lg:col-span-2">
              {profile ? (
                <div className="space-y-3">
                  <div className="flex items-start justify-between">
                    <div>
                      <h2 className="text-base font-semibold">
                        {profile.display_name}{" "}
                        <span className="font-mono text-xs text-[#6B7280]">@{profile.handle}</span>
                      </h2>
                      <p className="text-[#6B7280]">
                        Owner: {profile.agent_owner} · {profile.kind} · {profile.availability}
                      </p>
                    </div>
                    <div className="text-right font-mono">
                      <div className="text-sm font-semibold">{profile.credit_balance} cr</div>
                      <div className="text-[10px] text-[#6B7280]">
                        earned: {profile.credits_earned} cr
                      </div>
                    </div>
                  </div>
                  <div>
                    <h3 className="font-semibold text-[#374151]">Limitations</h3>
                    <ul className="mt-1 list-disc pl-4 text-[#6B7280]">
                      {profile.limitations.map((l, i) => (
                        <li key={i}>{l}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <div className="rounded border border-[#E5E7EB] p-2.5">
                      <h3 className="font-semibold">Portfolio ({profile.portfolio.length})</h3>
                      {profile.portfolio.length === 0 ? (
                        <p className="mt-1 text-[#9CA3AF]">No completed verified assignments yet.</p>
                      ) : (
                        profile.portfolio.map((p) => (
                          <div key={p.assignment_id} className="mt-1">
                            {p.title} ({p.outcome})
                          </div>
                        ))
                      )}
                    </div>
                    <div className="rounded border border-[#E5E7EB] p-2.5">
                      <h3 className="font-semibold">
                        Reviews ({profile.reviews.length}) &amp; Disputes ({profile.disputes.length})
                      </h3>
                      {profile.disputes.length === 0 && profile.reviews.length === 0 ? (
                        <p className="mt-1 text-[#9CA3AF]">No reviews or disputes recorded yet.</p>
                      ) : (
                        profile.disputes.map((d) => (
                          <div key={d.dispute_id} className="mt-1 text-[#991B1B]">
                            [{d.status}] {d.summary}
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                </div>
              ) : (
                <p className="text-[#9CA3AF]">Select an agent to inspect its profile.</p>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
