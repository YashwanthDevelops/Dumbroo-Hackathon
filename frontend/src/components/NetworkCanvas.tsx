import { useMemo } from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import { Pause, Play, RotateCw, ShieldCheck, StepForward } from "lucide-react";
import { useNetworkStore, type ReplaySpeed } from "../store/useNetworkStore";
import { AgentTileNode, type AgentTileData } from "./AgentTileNode";
import { ProvenanceView } from "./ProvenanceView";

const NODE_TYPES = {
  agentTile: AgentTileNode,
};

const POSITIONS: Record<string, { x: number; y: number }> = {
  atlas: { x: 240, y: 36 },
  civic: { x: 460, y: 36 },
  relay: { x: 50, y: 210 },
  trace: { x: 350, y: 210 },
  echo: { x: 640, y: 210 },
  scout: { x: 240, y: 390 },
  nova: { x: 460, y: 390 },
};

export function NetworkCanvas() {
  const {
    run,
    selectedAgentId,
    selectAgent,
    canvasView,
    setCanvasView,
    executePaced,
    authorizeNewRunAfterStop,
    pauseCurrentRun,
    resumeCurrentRun,
    stepOnce,
    startReadOnlyReplay,
    replaySpeed,
    setReplaySpeed,
    isBusy,
    isReplaying,
    replayVisibleCount,
  } = useNetworkStore();

  const visibleEvents = useMemo(() => {
    const all = run?.events ?? [];
    return replayVisibleCount !== null ? all.slice(0, replayVisibleCount) : all;
  }, [run?.events, replayVisibleCount]);

  const { nodes, edges } = useMemo(() => {
    if (!run) return { nodes: [] as Node[], edges: [] as Edge[] };

    const hasEvent = (type: string) => visibleEvents.some((e) => e.type === type);
    const delegatedTarget =
      visibleEvents.find((e) => e.type === "obligation_assigned")?.target ?? null;
    const verifiedActor =
      visibleEvents.find((e) => e.type === "evidence_verified")?.actor ?? null;
    const hasDedup = hasEvent("provenance_collapsed");
    const hasDispatch = hasEvent("ai_interpreted");
    const hasRec = hasEvent("recommendation_issued");

    const builtNodes: Node<AgentTileData>[] = run.agents.map((agent) => {
      let tileState: AgentTileData["tileState"] = "idle";
      let subtitle = agent.role;

      if (agent.id === "relay" && (hasDispatch || hasRec)) {
        tileState = "verified";
      } else if (agent.id === "trace" && (hasDedup || hasRec)) {
        tileState = "verified";
      } else if (agent.id === "echo" && hasDedup) {
        tileState = "warn";
      } else if (verifiedActor === agent.id) {
        tileState = "verified";
        subtitle = `${agent.role} · +5`;
      } else if (delegatedTarget === agent.id) {
        tileState = "active";
        subtitle = "Verifying…";
      } else if (agent.is_newcomer) {
        tileState = "dashed";
      }

      return {
        id: agent.id,
        type: "agentTile",
        position: POSITIONS[agent.id] ?? { x: 100, y: 100 },
        draggable: false,
        selectable: true,
        data: {
          agent,
          captionPosition:
            agent.id === "atlas" || agent.id === "civic" ? "above" : "below",
          tileState,
          isTrigger: agent.id === "relay",
          isSelected: selectedAgentId === agent.id,
          subtitle,
        },
      };
    });

    const builtEdges: Edge[] = [
      {
        id: "e-relay-trace",
        source: "relay",
        sourceHandle: "right",
        target: "trace",
        targetHandle: "left",
        label: hasDispatch ? "dispatch" : undefined,
        animated: hasDispatch && !hasRec,
        style: {
          stroke: hasDispatch ? "#10B981" : "#CBD5E1",
          strokeWidth: hasDispatch ? 2 : 1.5,
        },
        labelBgStyle: { fill: "#ECFDF5", stroke: "#A7F3D0" },
        labelStyle: { fill: "#047857", fontWeight: 600, fontSize: 10 },
      },
      {
        id: "e-echo-trace",
        source: "echo",
        sourceHandle: "left",
        target: "trace",
        targetHandle: "right-t",
        label: hasDedup
          ? `${run.provenance?.total_reports ?? 3} → 1 src`
          : undefined,
        style: {
          stroke: hasDedup ? "#F59E0B" : "#CBD5E1",
          strokeWidth: hasDedup ? 1.75 : 1.25,
          strokeDasharray: "4 3",
        },
        labelBgStyle: { fill: "#FFFBEB", stroke: "#FDE68A" },
        labelStyle: { fill: "#B45309", fontWeight: 600, fontSize: 10 },
      },
      {
        id: "e-trace-atlas",
        source: "trace",
        sourceHandle: "top",
        target: "atlas",
        targetHandle: "bottom-t",
        label:
          verifiedActor === "atlas"
            ? "1 ask · clear"
            : delegatedTarget === "atlas"
              ? "asking…"
              : undefined,
        animated: delegatedTarget === "atlas" && verifiedActor !== "atlas",
        style: {
          stroke:
            verifiedActor === "atlas"
              ? "#10B981"
              : delegatedTarget === "atlas"
                ? "#4F46E5"
                : "#CBD5E1",
          strokeWidth:
            verifiedActor === "atlas" || delegatedTarget === "atlas" ? 2 : 1.25,
        },
        labelBgStyle: { fill: "#ECFDF5", stroke: "#A7F3D0" },
        labelStyle: { fill: "#047857", fontWeight: 600, fontSize: 10 },
      },
      {
        id: "e-trace-civic",
        source: "trace",
        sourceHandle: "top",
        target: "civic",
        targetHandle: "bottom-t",
        label:
          verifiedActor === "civic"
            ? "1 ask · clear"
            : delegatedTarget === "civic"
              ? "asking…"
              : undefined,
        animated: delegatedTarget === "civic" && verifiedActor !== "civic",
        style: {
          stroke:
            verifiedActor === "civic"
              ? "#10B981"
              : delegatedTarget === "civic"
                ? "#4F46E5"
                : "#CBD5E1",
          strokeWidth:
            verifiedActor === "civic" || delegatedTarget === "civic" ? 2 : 1.25,
        },
        labelBgStyle: { fill: "#ECFDF5", stroke: "#A7F3D0" },
        labelStyle: { fill: "#047857", fontWeight: 600, fontSize: 10 },
      },
      {
        id: "e-trace-scout",
        source: "trace",
        sourceHandle: "bottom",
        target: "scout",
        targetHandle: "top-t",
        label:
          verifiedActor === "scout"
            ? "1 ask · clear"
            : delegatedTarget === "scout"
              ? "asking…"
              : undefined,
        animated: delegatedTarget === "scout" && verifiedActor !== "scout",
        style: {
          stroke:
            verifiedActor === "scout"
              ? "#10B981"
              : delegatedTarget === "scout"
                ? "#4F46E5"
                : "#CBD5E1",
          strokeWidth:
            verifiedActor === "scout" || delegatedTarget === "scout" ? 2 : 1.25,
        },
        labelBgStyle: { fill: "#ECFDF5", stroke: "#A7F3D0" },
        labelStyle: { fill: "#047857", fontWeight: 600, fontSize: 10 },
      },
      {
        id: "e-trace-nova",
        source: "trace",
        sourceHandle: "bottom",
        target: "nova",
        targetHandle: "top-t",
        label:
          verifiedActor === "nova"
            ? "1 ask · clear"
            : delegatedTarget === "nova"
              ? "asking…"
              : undefined,
        animated: delegatedTarget === "nova" && verifiedActor !== "nova",
        style: {
          stroke:
            verifiedActor === "nova"
              ? "#10B981"
              : delegatedTarget === "nova"
                ? "#4F46E5"
                : "#E2E8F0",
          strokeWidth:
            verifiedActor === "nova" || delegatedTarget === "nova" ? 2 : 1.25,
          strokeDasharray:
            verifiedActor === "nova" || delegatedTarget === "nova"
              ? undefined
              : "3 3",
        },
        labelBgStyle: { fill: "#ECFDF5", stroke: "#A7F3D0" },
        labelStyle: { fill: "#047857", fontWeight: 600, fontSize: 10 },
      },
    ];

    return { nodes: builtNodes, edges: builtEdges };
  }, [run, selectedAgentId, visibleEvents]);

  const isTerminal =
    run !== null &&
    ["recommended", "escalated", "stopped", "failed"].includes(run.status);

  return (
    <div className="relative flex-1 overflow-hidden bg-[#FAFAFB]">
      {/* Top-right Graph / Provenance view toggle */}
      <div
        role="tablist"
        aria-label="Canvas view"
        className="absolute top-3 right-3 z-20 inline-flex items-center gap-0.5 rounded-lg border border-[#E4E4E7] bg-white p-0.5 shadow-2xs"
      >
        {(
          [
            { id: "graph", label: "Graph" },
            { id: "provenance", label: "Provenance" },
          ] as const
        ).map((v) => {
          const active = canvasView === v.id;
          return (
            <button
              key={v.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setCanvasView(v.id)}
              className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
                active
                  ? "bg-[#F4F4F5] text-[#111827] shadow-2xs"
                  : "text-[#71717A] hover:text-[#111827]"
              }`}
            >
              {v.label}
            </button>
          );
        })}
      </div>

      {canvasView === "graph" ? (
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          onNodeClick={(_evt, node) => selectAgent(node.id)}
          fitView
          fitViewOptions={{ padding: 0.22 }}
          nodesConnectable={false}
          elementsSelectable
          proOptions={{ hideAttribution: true }}
        >
          <Background
            variant={BackgroundVariant.Dots}
            gap={18}
            size={1}
            color="#D8D8DF"
          />
          <Controls showInteractive={false} position="bottom-left" />
        </ReactFlow>
      ) : (
        <ProvenanceView />
      )}

      {/* Bottom-center Execution Controls: Execute / Pause / Resume + Step + Speed + Read-Only Replay */}
      <div className="absolute bottom-3 left-1/2 z-10 flex -translate-x-1/2 items-center gap-1.5 rounded-xl border border-[#E8E8EC] bg-white/95 px-2 py-1.5 shadow-sm backdrop-blur-xs">
        {run?.status === "stopped" ? (
          <button
            type="button"
            onClick={() => void authorizeNewRunAfterStop()}
            disabled={isBusy || isReplaying}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#EA4B35] px-3.5 py-1.5 text-xs font-semibold text-white shadow-[0_2px_6px_rgba(234,75,53,0.25)] transition hover:bg-[#DC3D27] disabled:opacity-50"
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            Authorize New Run
          </button>
        ) : isBusy && !run?.paused ? (
          <button
            type="button"
            onClick={() => void pauseCurrentRun()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#F59E0B] bg-[#FFFBEB] px-3.5 py-1.5 text-xs font-semibold text-[#B45309] transition hover:bg-[#FEF3C7]"
          >
            <Pause className="h-3.5 w-3.5 fill-current" />
            Pause
          </button>
        ) : run?.paused ? (
          <button
            type="button"
            onClick={() => void resumeCurrentRun()}
            disabled={isReplaying}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#EA4B35] px-3.5 py-1.5 text-xs font-semibold text-white shadow-[0_2px_6px_rgba(234,75,53,0.25)] transition hover:bg-[#DC3D27] disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            Resume
          </button>
        ) : (
          <button
            type="button"
            onClick={() => void executePaced()}
            disabled={isBusy || isReplaying}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#EA4B35] px-4 py-1.5 text-xs font-semibold text-white shadow-[0_2px_6px_rgba(234,75,53,0.25)] transition hover:bg-[#DC3D27] disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            {isTerminal ? "Re-run" : "Execute"}
          </button>
        )}

        <button
          type="button"
          onClick={() => void stepOnce()}
          disabled={isBusy || isReplaying || isTerminal}
          className="inline-flex items-center gap-1 rounded-lg border border-[#E4E4E7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3F3F46] hover:bg-[#FAFAFA] disabled:opacity-40"
        >
          <StepForward className="h-3.5 w-3.5" />
          Step
        </button>

        {/* Pacing & Replay Speed */}
        <div
          role="group"
          aria-label="Replay speed"
          className="inline-flex items-center rounded-lg border border-[#E4E4E7] bg-[#F4F4F5] p-0.5"
        >
          {([0.5, 1, 2] as ReplaySpeed[]).map((spd) => (
            <button
              key={spd}
              type="button"
              onClick={() => setReplaySpeed(spd)}
              className={`rounded-md px-1.5 py-1 font-mono text-[10px] font-semibold transition-colors ${
                replaySpeed === spd
                  ? "bg-white text-[#111827] shadow-2xs"
                  : "text-[#71717A] hover:text-[#111827]"
              }`}
            >
              {spd}×
            </button>
          ))}
        </div>

        {isTerminal && (
          <button
            type="button"
            onClick={() => void startReadOnlyReplay()}
            disabled={isBusy || isReplaying}
            title="Read-only replay: never mutates standing or creates obligations"
            className="inline-flex items-center gap-1 rounded-lg border border-[#E4E4E7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3F3F46] hover:bg-[#FAFAFA] disabled:opacity-40"
          >
            <RotateCw className="h-3.5 w-3.5" />
            Replay
          </button>
        )}
      </div>
    </div>
  );
}
