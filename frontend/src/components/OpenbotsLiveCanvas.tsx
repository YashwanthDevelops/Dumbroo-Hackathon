import { useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Workflow, FileCheck2, Table2, Route, BookOpen, ShieldCheck, Puzzle,
  Compass, Activity,
  List,
  Maximize2, Expand, Shrink,
  Minus,
  Plus,
  AlertTriangle,
  Clock,
  ShieldAlert,
  Loader2,
} from "lucide-react";
import type {
  MissionGraphEdge,
  MissionGraphNode,
} from "../types/missionControl";
import type { AssignmentRecord } from "../types/civitas";
import { BotSprite, type BotAnimState } from "./BotSprite";

export interface CanvasViewport {
  x: number;
  y: number;
  scale: number;
}

interface OpenbotsLiveCanvasProps {
  approval?: React.ReactNode;
  answers: Record<string, { text: string; done: boolean; handle: string }>;
  assignments: AssignmentRecord[];
  model?: string | null;
  nodes: MissionGraphNode[];
  edges: MissionGraphEdge[];
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
  viewport: CanvasViewport;
  onViewportChange: (next: CanvasViewport) => void;
  followActive: boolean;
  onFollowChange: (follow: boolean) => void;
  paused: boolean;
  stopped: boolean;
}

const NODE_W = 204;
const NODE_H = 116;

export function mapStatusToAnimState(
  status: string,
  revoked: boolean,
  paused: boolean,
  stopped: boolean,
): BotAnimState {
  if (revoked || status === "failed" || status === "disputed" || status === "refused") {
    return "failed";
  }
  if (stopped || paused || status === "paused" || status === "stopped") {
    return "sleep";
  }
  if (status === "running" || status === "in_progress") return "working";
  if (status === "submitted" || status === "awaiting_approval" || status === "pending") {
    return "thinking";
  }
  if (status === "completed" || status === "verified" || status === "reviewed" || status === "accepted") {
    return "complete";
  }
  return "idle";
}

export function formatReadableStatus(status: string, revoked: boolean): {
  label: string;
  tone: string;
} {
  if (revoked) return { label: "Revoked", tone: "text-[var(--ob-danger)]" };
  switch (status) {
    case "awaiting_approval": return { label: "Needs approval", tone: "text-[var(--ob-warn)]" };
    case "blocked": return { label: "Blocked", tone: "text-[var(--ob-warn)]" };
    case "running":
    case "in_progress":
      return { label: "Working", tone: "text-[var(--ob-accent)]" };
    case "submitted":
      return { label: "Submitted · Pending review", tone: "text-[var(--ob-warn)]" };
    case "disputed":
    case "challenged":
      return { label: "Challenged", tone: "text-[var(--ob-danger)]" };
    case "completed": return { label: "Complete", tone: "text-[var(--ob-ok)]" };
    case "verified": return { label: "Verified", tone: "text-[var(--ob-ok)]" };
    case "reviewed": return { label: "Reviewed", tone: "text-[var(--ob-ok)]" };
    case "accepted":
      return { label: "Accepted", tone: "text-[var(--ob-ok)]" };
    case "queued":
    case "pending":
    case "draft":
      return { label: "Queued", tone: "text-[var(--ob-mut)]" };
    case "stopped":
      return { label: "Stopped", tone: "text-[var(--ob-danger)]" };
    case "paused":
      return { label: "Paused", tone: "text-[var(--ob-warn)]" };
    case "failed":
      return { label: "Failed", tone: "text-[var(--ob-danger)]" };
    default:
      return { label: status.replaceAll("_", " "), tone: "text-[var(--ob-mut)]" };
  }
}

// Each task owns its agent, tools and model receipt. Lay out actual dependencies
// in layers so a reviewer appears after the parallel work it consumes.
function workflow(nodes: MissionGraphNode[], edges: MissionGraphEdge[]) {
  const visible = nodes.filter(n => n.node_type !== "agent");
  const ids = new Set(visible.map(n => n.id));
  const links = edges.filter(e => ids.has(e.source) && ids.has(e.target) && e.edge_type !== "produces");
  const artifact = visible.find(n => n.node_type === "artifact");
  if (artifact) {
    const leaves = visible.filter(n => n.node_type === "assignment" && !links.some(e => e.source === n.id && e.edge_type === "depends_on"));
    for (const leaf of leaves) links.push({
      id: leaf.id + artifact.id, source: leaf.id, target: artifact.id, edge_type: "produces", label: "Output",
    });
    if (!leaves.length) links.push(...edges.filter(e => e.target === artifact.id));
  }
  const ranks = new Map<string, number>();
  const depth = (id: string): number => {
    if (ranks.has(id)) return ranks.get(id)!;
    ranks.set(id, 0);
    const rank = Math.max(0, ...links.filter(e => e.target === id).map(e => 1 + depth(e.source)));
    ranks.set(id, rank);
    return rank;
  };
  const columns: MissionGraphNode[][] = [];
  for (const n of visible) (columns[depth(n.id)] ??= []).push(n);
  // Keep long connections to the final output in the outside lane.
  const isLeaf = (n: MissionGraphNode) => !links.some(e => e.source === n.id && e.edge_type === "depends_on");
  for (const col of columns) col.sort((a, b) => Number(isLeaf(b)) - Number(isLeaf(a)) || a.label.localeCompare(b.label));
  const height = Math.max(1, ...columns.map(col => col.length));
  const positions: Record<string, { x: number; y: number }> = {};
  columns.forEach((col, i) => col.forEach((n, j) => {
    positions[n.id] = { x: 40 + i * (NODE_W + 86), y: 60 + (j + (height - col.length) / 2) * (NODE_H + 46) };
  }));
  return { visible, links, positions };
}

export function OpenbotsLiveCanvas({
  approval,
  answers,
  assignments,
  model,
  nodes,
  edges: graphEdges,
  selectedNodeId,
  onSelectNode,
  viewport,
  onViewportChange,
  followActive,
  onFollowChange,
  paused,
  stopped,
}: OpenbotsLiveCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [listMode, setListMode] = useState(false);
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const preventPageZoom = (event: WheelEvent) => {
      if (!(event.target as Element).closest("[data-runs],[data-controls],[data-approval]")) event.preventDefault();
    };
    el.addEventListener("wheel", preventPageZoom, { passive: false });
    return () => el.removeEventListener("wheel", preventPageZoom);
  }, [listMode]);
  const [customPositions, setCustomPositions] = useState<
    Record<string, { x: number; y: number }>
  >({});

  const { visible: uniqueNodes, links: edges, positions: basePositions } = useMemo(
    () => workflow([...new Map(nodes.map(n => [n.id, n])).values()], graphEdges),
    [nodes, graphEdges],
  );
  const taskOrder = (a: AssignmentRecord) => basePositions["asgn_" + a.assignment_id] ?? { x: 0, y: 0 };
  const tasks = assignments.filter(a => a.status !== "invalidated")
    .sort((a, b) => taskOrder(a).x - taskOrder(b).x || taskOrder(a).y - taskOrder(b).y);
  const finished = tasks.filter(a => ["completed", "reviewed"].includes(a.status));
  const running = tasks.filter(a => a.status === "running");
  const outputTokens = finished.reduce((sum, task) => sum + (task.output_data?.model_work?.completion_tokens ?? 0), 0);
  const [showRuns, setShowRuns] = useState(false);
  const [presenting, setPresenting] = useState(false);
  useEffect(() => {
    if (!presenting) return;
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setPresenting(false);
    };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [presenting]);
  const positions = useMemo(() => {
    const merged: Record<string, { x: number; y: number }> = {};
    for (const n of uniqueNodes) {
      merged[n.id] = customPositions[n.id] ?? basePositions[n.id] ?? { x: 48, y: 56 };
    }
    return merged;
  }, [basePositions, customPositions, uniqueNodes]);

  const moved = useRef(false);
  const pinch = useRef<{ distance: number; x: number; y: number; view: CanvasViewport } | null>(null);
  const touchPair = (event: React.TouchEvent<HTMLDivElement>) => {
    const [a, b] = [event.touches[0], event.touches[1]];
    const bounds = event.currentTarget.getBoundingClientRect();
    return {
      distance: Math.max(1, Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY)),
      x: (a.clientX + b.clientX) / 2 - bounds.left,
      y: (a.clientY + b.clientY) / 2 - bounds.top,
    };
  };
  const dragRef = useRef<{
    kind: "pan" | "node";
    nodeId?: string;
    startX: number;
    startY: number;
    origX: number;
    origY: number;
  } | null>(null);

  const handleCanvasPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if ((e.target as HTMLElement).closest("[data-node-card='true'], button")) return;
    if (followActive) onFollowChange(false);
    dragRef.current = {
      kind: "pan",
      startX: e.clientX,
      startY: e.clientY,
      origX: viewport.x,
      origY: viewport.y,
    };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handleNodePointerDown = (
    e: React.PointerEvent<HTMLDivElement>,
    nodeId: string,
  ) => {
    moved.current = false;
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    const pos = positions[nodeId] ?? { x: 48, y: 56 };
    dragRef.current = {
      kind: "node",
      nodeId,
      startX: e.clientX,
      startY: e.clientY,
      origX: pos.x,
      origY: pos.y,
    };
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = dragRef.current;
    if (!d) return;
    const dx = e.clientX - d.startX;
    const dy = e.clientY - d.startY;
    if (d.kind === "pan") {
      onViewportChange({
        ...viewport,
        x: d.origX + dx,
        y: d.origY + dy,
      });
    } else if (d.kind === "node" && d.nodeId && (Math.abs(dx) > 3 || Math.abs(dy) > 3)) {
      if (followActive) onFollowChange(false);
      moved.current = true;
      setCustomPositions((prev) => ({
        ...prev,
        [d.nodeId!]: {
          x: d.origX + dx / viewport.scale,
          y: d.origY + dy / viewport.scale,
        },
      }));
    }
  };

  const handlePointerUp = () => {
    dragRef.current = null;
  };

  const handleFit = (manual = true) => {
    if (uniqueNodes.length === 0 || !containerRef.current) {
      onViewportChange({ x: 0, y: 0, scale: 1 });
      return;
    }
    const xs = uniqueNodes.map((n) => positions[n.id]?.x ?? 0);
    const ys = uniqueNodes.map((n) => positions[n.id]?.y ?? 0);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs) + NODE_W;
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys) + NODE_H;
    const rect = containerRef.current.getBoundingClientRect();
    const approvalHeight = approval ? 74 : 0;
    const scale = Math.min(
      presenting ? 1.65 : 1.15,
      Math.max(0.22, Math.min((rect.width - 56) / Math.max(1, maxX - minX), (rect.height - approvalHeight - (showRuns ? 222 : 116)) / Math.max(1, maxY - minY))),
    );
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    if (manual) onFollowChange(false);
    onViewportChange({
      x: rect.width / 2 - cx * scale,
      y: (rect.height + approvalHeight - (showRuns ? 106 : 0)) / 2 - cy * scale,
      scale,
    });
  };

  const shape = uniqueNodes.map(n => n.id).join(",");
  useEffect(() => {
    const el = containerRef.current;
    if (!el || !followActive || listMode || !shape) return;
    const observer = new ResizeObserver(() => handleFit(false));
    observer.observe(el);
    return () => observer.disconnect();
  }, [shape, followActive, listMode, showRuns, presenting, Boolean(approval)]);

  const zoomBy = (delta: number, x?: number, y?: number) => {
    onFollowChange(false);
    const rect = containerRef.current?.getBoundingClientRect();
    const cx = x ?? (rect?.width ?? 0) / 2;
    const cy = y ?? (rect?.height ?? 0) / 2;
    const scale = Math.min(2, Math.max(0.2, viewport.scale + delta));
    onViewportChange({
      x: cx - (cx - viewport.x) * scale / viewport.scale,
      y: cy - (cy - viewport.y) * scale / viewport.scale,
      scale,
    });
  };

  if (listMode) {
    return (
      <div className="relative flex min-h-0 flex-1 flex-col overflow-auto bg-[var(--ob-canvas)] p-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[13px] font-semibold text-[var(--ob-ink)]">
            Accessible bot &amp; task list ({uniqueNodes.length})
          </h2>
          <button
            type="button"
            onClick={() => setListMode(false)}
            className="rounded-[6px] border border-[var(--ob-edge)] bg-[var(--ob-block)] px-2.5 py-1 text-[11.5px] text-[var(--ob-sub)] hover:bg-[var(--ob-hover)]"
          >
            Back to canvas
          </button>
        </div>
        {approval}
        <ul className="space-y-2" aria-label="Mission nodes list">
          {uniqueNodes.map((node) => {
            const st = formatReadableStatus(node.status, node.revoked);
            const selected = selectedNodeId === node.id;
            return (
              <li key={node.id}>
                <button
                  type="button"
                  onClick={() => { setPresenting(false); onSelectNode(node.id); }}
                  className={`flex w-full items-center gap-3 rounded-[9px] border px-3 py-2.5 text-left ${
                    selected
                      ? "border-[var(--ob-accent)] bg-[var(--ob-soft)]"
                      : "border-[var(--ob-edge)] bg-[var(--ob-block)] hover:bg-[var(--ob-hover)]"
                  }`}
                >
                  <BotSprite
                    seed={node.label}
                    size={22}
                    state={mapStatusToAnimState(node.status, node.revoked, paused, stopped)}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[13px] font-medium text-[var(--ob-ink)]">
                      {node.label}
                    </div>
                    <div className="truncate text-[11.5px] text-[var(--ob-mut)]">
                      {node.subtitle || node.node_type}
                    </div>
                  </div>
                  <span className={`text-[11px] font-medium ${st.tone}`}>
                    {st.label}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      aria-label="Openbots live canvas"
      data-presenting={presenting}
      onTouchStart={event => {
        if (event.touches.length !== 2) return;
        dragRef.current = null;
        moved.current = true;
        onFollowChange(false);
        pinch.current = { ...touchPair(event), view: viewport };
      }}
      onTouchMove={event => {
        const start = pinch.current;
        if (!start || event.touches.length !== 2) return;
        const current = touchPair(event);
        const scale = Math.min(2, Math.max(0.2, start.view.scale * current.distance / start.distance));
        onViewportChange({
          x: current.x - (start.x - start.view.x) * scale / start.view.scale,
          y: current.y - (start.y - start.view.y) * scale / start.view.scale,
          scale,
        });
      }}
      onTouchEnd={() => { pinch.current = null; }}
      onTouchCancel={() => { pinch.current = null; }}
      onPointerDown={handleCanvasPointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerCancel={handlePointerUp}
      onDoubleClick={event => {
        if (!(event.target as Element).closest("button,[data-node-card],[data-controls],[data-runs],[data-approval]")) handleFit();
      }}
      onWheel={event => {
        if ((event.target as Element).closest("[data-runs],[data-controls],[data-approval]")) return;
        const rect = event.currentTarget.getBoundingClientRect();
        if (event.shiftKey || Math.abs(event.deltaX) > 0 && !event.ctrlKey) {
          onFollowChange(false);
          onViewportChange({...viewport, x: viewport.x - (event.shiftKey ? event.deltaY : event.deltaX), y: viewport.y - (event.shiftKey ? 0 : event.deltaY)});
        } else {
          zoomBy(Math.max(-0.2, Math.min(0.2, -event.deltaY * (event.ctrlKey ? 0.012 : 0.0015))), event.clientX - rect.left, event.clientY - rect.top);
        }
      }}
      style={{ touchAction: "none", backgroundPosition: `${viewport.x}px ${viewport.y}px` }}
      className="ob-canvas-grid relative min-h-0 min-w-0 flex-1 cursor-grab overflow-hidden active:cursor-grabbing"
    >
      <div className="absolute inset-x-3 top-3 z-10 flex items-center gap-3 rounded-xl border border-[var(--ob-edge)] bg-[var(--ob-block)] px-3 py-2 text-xs shadow-lg">
        <Workflow size={16} className="text-[var(--ob-accent)]" />
        <strong className="truncate text-[var(--ob-ink)]">{model || "Local tools"}</strong>
        {presenting && <span className="hidden text-[var(--ob-sub)] sm:inline">Mission overview</span>}
        <div className="flex min-w-8 flex-1 gap-1">
          {tasks.map(a => <span key={a.assignment_id} className={`h-1 flex-1 rounded-full ${a.status === "running" ? "animate-pulse bg-[var(--ob-accent)]" : a.status === "failed" ? "bg-[var(--ob-danger)]" : a.submission_verified ? "bg-[var(--ob-ok)]" : "bg-[var(--ob-edge)]"}`} />)}
        </div>
        {outputTokens > 0 && <span title="Usage for finished assignments" className="hidden whitespace-nowrap text-[var(--ob-mut)] md:inline">{outputTokens} output tokens</span>}
        <span role="status" className="whitespace-nowrap tabular-nums text-[var(--ob-sub)]">{finished.length}/{tasks.length} done{running.length ? ` / ${running.length} working` : ""}</span>
      </div>

      {approval && <div className="canvas-approval">{approval}</div>}
      {/* Transformed scene */}
      <div
        style={{
          transform: `translate3d(${viewport.x}px, ${viewport.y}px, 0) scale(${viewport.scale})`,
          transformOrigin: "0 0",
          transition: followActive && !dragRef.current ? "transform 220ms var(--ob-ease)" : "none",
        }}
        className="absolute inset-0"
      >
        {/* Dependency wires */}
        <svg
          className="pointer-events-none absolute inset-0 overflow-visible"
          width="100%"
          height="100%"
        >
          {edges.map((edge) => {
            const s = positions[edge.source];
            const t = positions[edge.target];
            if (!s || !t) return null;
            const x1 = s.x + NODE_W;
            const y1 = s.y + NODE_H / 2;
            const x2 = t.x;
            const y2 = t.y + NODE_H / 2;
            const dx = Math.max(40, Math.abs(x2 - x1) * 0.45);
            const outside = edge.edge_type === "produces" && x2 - x1 > NODE_W;
            const lane = Math.min(...Object.values(positions).map(pos => pos.y)) - 24;
            const d = outside
              ? `M ${x1} ${y1} C ${x1 + 54} ${y1}, ${x1 + 10} ${lane}, ${x1 + 76} ${lane} H ${x2 - 70} C ${x2 - 25} ${lane}, ${x2 - 60} ${y2}, ${x2} ${y2}`
              : `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
            const targetNode = uniqueNodes.find((n) => n.id === edge.target);
            const isActive =
              !paused &&
              !stopped &&
              (targetNode?.status === "running" || targetNode?.status === "in_progress");
            return (
              <g key={edge.id} opacity={selectedNodeId && selectedNodeId !== edge.source && selectedNodeId !== edge.target ? 0.35 : 1}>
                <path d={d} fill="none" stroke="var(--ob-accent)" strokeWidth={8} opacity={isActive ? 0.12 : 0} />
                <path
                  d={d}
                  fill="none"
                  stroke={isActive ? "var(--ob-accent)" : ["completed","reviewed","verified"].includes(targetNode?.status ?? "") ? "var(--ob-ok)" : "var(--ob-mut)"}
                  strokeOpacity={0.65}
                  strokeWidth={2.2}
                />
                {isActive && (
                  <path d={d} fill="none" className="ob-wire-packet" />
                )}
              </g>
            );
          })}
        </svg>

        {/* Workflow nodes */}
        {uniqueNodes.map((node) => {
          const p = positions[node.id] ?? { x: 48, y: 56 };
          const selected = selectedNodeId === node.id;
          const animState = mapStatusToAnimState(
            node.status,
            node.revoked,
            paused,
            stopped,
          );
          const st = formatReadableStatus(node.status, node.revoked);

          const task = tasks.find(a => a.assignment_id === node.assignment_id);
          const work = task?.output_data?.model_work;
          const title = node.node_type === "proposal" ? "Recruit specialist" :
            node.node_type === "artifact" ? "Mission report" :
            node.node_type === "coordinator" ? "Coordinate team" : ({
            coordinate_scope: "Policy context",
            analyze_data: "Analyze data",
            evaluate_route: "Check route",
            independent_review: "Review evidence",
            audit_provenance: "Trace sources",
          } as Record<string, string>)[task?.task_key ?? ""] || node.label;
          const Icon = node.node_type === "artifact" ? FileCheck2 : node.node_type === "coordinator" ? Workflow :
            task?.kind === "verify" ? ShieldCheck : task?.kind === "route" ? Route : task?.kind === "analyze" ? Table2 : task ? BookOpen : Puzzle;
          const color = animState === "failed" ? "var(--ob-danger)" : task?.kind === "verify" ? "var(--ob-ok)" :
            task?.kind === "route" ? "#e79b56" : task?.kind === "analyze" ? "#39b5cc" : "var(--ob-accent)";
          return (
            <div
              key={node.id}
              data-node-card="true"
              data-node-id={node.id}
              role="button"
              tabIndex={0}
              aria-pressed={selected}
              onPointerDown={(e) => handleNodePointerDown(e, node.id)}
              onClick={() => { if (!moved.current) { setPresenting(false); onSelectNode(node.id); } }}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setPresenting(false);
                  onSelectNode(node.id);
                }
              }}
              style={{
                width: NODE_W,
                height: NODE_H,
                borderColor: selected || animState === "working" ? color : undefined,
                boxShadow: selected || animState === "working" ? `0 0 0 4px color-mix(in srgb, ${color} 18%, transparent), 0 8px 24px #0003` : undefined,
                transform: `translate3d(${p.x}px, ${p.y}px, 0)`,
              }}
              className={`absolute left-0 top-0 select-none rounded-[16px] border bg-[var(--ob-block)] text-left shadow-md transition-shadow focus-visible:outline-2 focus-visible:outline-[var(--ob-accent)] ${
                selected
                  ? "z-10 border-[var(--ob-accent)] shadow-[0_0_0_3px_rgba(113,112,255,0.22)]"
                  : animState === "working"
                    ? "border-[var(--ob-accent-strong)]"
                    : "border-[var(--ob-edge)] hover:border-[var(--ob-mut)]"
              }`}
            >
              {/* Input/Output ports */}
              <span
                aria-hidden="true"
                className="absolute -left-[5px] top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full border-2 border-[var(--ob-block)] bg-[var(--ob-mut)]"
              />
              <span
                aria-hidden="true"
                className={`absolute -right-[5px] top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full border-2 border-[var(--ob-block)] ${
                  animState === "working" ? "bg-[var(--ob-accent)]" : "bg-[var(--ob-mut)]"
                }`}
              />

              <div className="flex h-[76px] items-center gap-2.5 px-3">
                {task?.assigned_handle ? (
                  <BotSprite seed={task.assigned_handle} size={46} state={animState} blink />
                ) : <Icon size={34} style={{color}} className="shrink-0" />}
                <div className="min-w-0">
                  <div className="truncate text-[12px] font-medium text-[var(--ob-sub)]">{task?.assigned_handle || node.node_type}</div>
                  <div className="line-clamp-2 text-[15px] font-semibold leading-[18px] tracking-tight text-[var(--ob-ink)]" title={node.label}>{title}</div>
                </div>
              </div>
              <div className="mx-3 flex h-[35px] items-center gap-1.5 border-t border-[var(--ob-line)] text-[12px]">
                {task?.submission_verified && !node.revoked && <ShieldCheck size={15} className="text-[var(--ob-ok)]" aria-label="Submission verified" />}
                {task?.submission_verified && !node.revoked ? null : animState === "working" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--ob-accent)]" />
                ) : animState === "complete" ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-[var(--ob-ok)]" />
                ) : animState === "failed" ? (
                  <ShieldAlert className="h-3.5 w-3.5 text-[var(--ob-danger)]" />
                ) : animState === "thinking" ? (
                  <Clock className="h-3.5 w-3.5 text-[var(--ob-warn)]" />
                ) : (
                  <AlertTriangle className="h-3.5 w-3.5 text-[var(--ob-mut)]" />
                )}
                <span className={`truncate font-medium ${st.tone}`}>{st.label}</span>
                {work && <span className="ml-auto font-mono text-[var(--ob-mut)]">{(work.latency_ms / 1000).toFixed(1)}s</span>}
              </div>
            </div>
          );
        })}
      </div>

      {showRuns && tasks.length > 0 && (
        <div data-runs className="absolute inset-x-3 bottom-[62px] z-10 flex gap-2 overflow-x-auto rounded-xl border border-[var(--ob-edge)] bg-[var(--ob-paper)] p-2 shadow-xl">
          {tasks.map(task => {
            const work = task.output_data?.model_work;
            const answer = answers[task.assignment_id];
            const active = answer ? !answer.done : task.status === "running";
            const liveText = task.status === "failed" ? "" : answer?.text ?? "";
            return (
              <button key={task.assignment_id} data-task-status={task.status}
                onClick={() => onSelectNode("asgn_" + task.assignment_id)}
                className={`min-w-[150px] flex-1 rounded-lg border p-2 text-left hover:bg-[var(--ob-hover)] ${active ? "border-[var(--ob-accent)] bg-[var(--ob-soft)]" : "border-[var(--ob-edge)] bg-[var(--ob-block)]"}`}>
                <div className="flex items-center gap-1.5 text-[11px] font-medium text-[var(--ob-ink)]">
                  {active && <Loader2 size={12} className="animate-spin" />}
                  <span className="truncate">{task.assigned_handle || answer?.handle || task.kind}</span>
                  <span className="ml-auto text-[var(--ob-mut)]">{work ? work.latency_ms + "ms" : active && liveText ? "Streaming" : active && model && task.output_summary ? "Generating" : task.status}</span>
                </div>
                <div className="mt-1 flex h-8 flex-col justify-end overflow-hidden text-[11px] leading-4 text-[var(--ob-sub)]">
                  <p data-live-output={task.assignment_id} className={active ? "shrink-0 break-words" : "line-clamp-2"}>
                    {work?.answer || liveText || task.output_summary || (active ? `${task.required_tools.join(", ")} / ${model || "local tools"}` : task.title)}
                    {active && liveText && <span className="ml-0.5 inline-block h-2.5 w-1 animate-pulse bg-[var(--ob-accent)]" />}
                  </p>
                </div>
              </button>
            );
          })}
        </div>
      )}

      {/* Bottom-left floating toolbar */}
      <div data-controls className="absolute bottom-3 left-3 z-10 flex max-w-[calc(100%-24px)] overflow-x-auto items-center gap-0.5 rounded-[8px] border border-[var(--ob-edge)] bg-[var(--ob-block)] p-1 shadow-lg">
        <button type="button" aria-label={presenting ? "Exit presentation" : "Present mission"}
          title={presenting ? "Exit presentation (Esc)" : "Present mission"}
          className="rounded-lg p-2 text-[var(--ob-ink)] hover:bg-[var(--ob-hover)]"
          onClick={() => { setPresenting(!presenting); onFollowChange(true); setShowRuns(false); }}>
          {presenting ? <Shrink size={16} /> : <Expand size={16} />}
        </button>
        <button
          type="button"
          title="Zoom out"
          aria-label="Zoom out"
          onClick={() => zoomBy(-0.15)}
          className="inline-flex h-7 w-7 items-center justify-center rounded-[5px] text-[var(--ob-sub)] hover:bg-[var(--ob-hover)]"
        >
          <Minus className="h-3.5 w-3.5" />
        </button>
        <span className="px-1.5 text-[11px] tabular-nums text-[var(--ob-mut)]">
          {Math.round(viewport.scale * 100)}%
        </span>
        <button
          type="button"
          title="Zoom in"
          aria-label="Zoom in"
          onClick={() => zoomBy(0.15)}
          className="inline-flex h-7 w-7 items-center justify-center rounded-[5px] text-[var(--ob-sub)] hover:bg-[var(--ob-hover)]"
        >
          <Plus className="h-3.5 w-3.5" />
        </button>
        <div className="mx-1 h-4 w-px bg-[var(--ob-line)]" />
        <button
          type="button"
          title="Fit graph"
          aria-label="Fit graph"
          onClick={() => handleFit()}
          className="inline-flex h-7 items-center gap-1 rounded-[5px] px-2 text-[11px] text-[var(--ob-sub)] hover:bg-[var(--ob-hover)]"
        >
          <Maximize2 className="h-3.5 w-3.5" />
          <span>Fit</span>
        </button>
        <button
          type="button"
          aria-label="Follow" title="Follow active work"
          aria-pressed={followActive}
          onClick={() => onFollowChange(!followActive)}
          className={`inline-flex h-7 items-center gap-1 rounded-[5px] px-2 text-[11px] font-medium ${
            followActive
              ? "bg-[var(--ob-soft)] text-[var(--ob-accent)]"
              : "text-[var(--ob-sub)] hover:bg-[var(--ob-hover)]"
          }`}
        >
          <Compass className="h-3.5 w-3.5" />
          <span>Follow</span>
        </button>
        <div className="mx-1 h-4 w-px bg-[var(--ob-line)]" />
        <button
          type="button"
          title="Accessible list view"
          aria-label="Accessible list view"
          onClick={() => setListMode(true)}
          className="inline-flex h-7 items-center gap-1 rounded-[5px] px-2 text-[11px] text-[var(--ob-sub)] hover:bg-[var(--ob-hover)]"
        >
          <List className="h-3.5 w-3.5" />
          <span>List</span>
        </button>
        <button type="button" title="Show runs" aria-label="Runs" aria-pressed={showRuns} onClick={() => setShowRuns(v => !v)}
          className="h-7 rounded px-2 text-[11px] text-[var(--ob-ink)] hover:bg-[var(--ob-hover)]"><Activity size={15}/><span>Runs</span></button>
      </div>
    </div>
  );
}
