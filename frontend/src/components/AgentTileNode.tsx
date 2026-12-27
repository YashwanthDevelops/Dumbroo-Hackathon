import { Handle, Position, type NodeProps } from "@xyflow/react";
import {
  Eye,
  MapPin,
  Radio,
  Route,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import type { AgentProfile } from "../types/domain";

export interface AgentTileData extends Record<string, unknown> {
  agent: AgentProfile;
  captionPosition: "above" | "below";
  tileState: "idle" | "verified" | "active" | "warn" | "dashed";
  isTrigger?: boolean;
  isSelected: boolean;
  subtitle: string;
}

const COLOR_MAP: Record<string, string> = {
  coral: "bg-[#FFF1EE] text-[#EA4B35]",
  indigo: "bg-[#EEF2FF] text-[#4F46E5]",
  emerald: "bg-[#ECFDF5] text-[#059669]",
  blue: "bg-[#EFF6FF] text-[#2563EB]",
  amber: "bg-[#FFFBEB] text-[#D97706]",
  teal: "bg-[#F0FDFA] text-[#0D9488]",
  violet: "bg-[#F5F3FF] text-[#7C3AED]",
};

function AgentIcon({ id }: { id: string }) {
  switch (id) {
    case "relay":
      return <Route className="h-[18px] w-[18px]" />;
    case "trace":
      return <Search className="h-[18px] w-[18px]" />;
    case "atlas":
      return <Eye className="h-[18px] w-[18px]" />;
    case "civic":
      return <ShieldCheck className="h-[18px] w-[18px]" />;
    case "scout":
      return <MapPin className="h-[18px] w-[18px]" />;
    case "echo":
      return <Radio className="h-[18px] w-[18px]" />;
    case "nova":
      return <Sparkles className="h-[18px] w-[18px]" />;
    default:
      return <Search className="h-[18px] w-[18px]" />;
  }
}

export function AgentTileNode({ data }: NodeProps) {
  const { agent, captionPosition, tileState, isTrigger, isSelected, subtitle } =
    data as AgentTileData;

  const iconColors = COLOR_MAP[agent.category_color] ?? COLOR_MAP.indigo;

  let tileBorder = "border-[#D4D4D8] bg-white";
  if (isSelected) {
    tileBorder =
      "border-[#4F46E5] bg-white shadow-[0_0_0_3px_rgba(79,70,229,0.14),0_4px_10px_rgba(79,70,229,0.10)]";
  } else if (tileState === "verified") {
    tileBorder =
      "border-[#10B981] bg-white shadow-[0_0_0_3px_rgba(16,185,129,0.10),0_2px_6px_rgba(16,185,129,0.08)]";
  } else if (tileState === "active") {
    tileBorder =
      "border-[#4F46E5] bg-white shadow-[0_0_0_3px_rgba(79,70,229,0.12)]";
  } else if (tileState === "warn") {
    tileBorder = "border-[#F59E0B] bg-white";
  } else if (tileState === "dashed") {
    tileBorder = "border-dashed border-[#CBD5E1] bg-[#FAFAFA]";
  }

  const shape = isTrigger
    ? "rounded-l-[28px] rounded-r-[12px]"
    : "rounded-[14px]";

  const caption = (
    <div
      className={`rounded bg-[#FAFAFB]/90 px-1.5 py-0.5 text-center ${
        captionPosition === "above" ? "mb-1.5" : "mt-1.5"
      }`}
    >
      <div className="text-[11px] leading-tight font-semibold text-[#111827]">
        {agent.name}
      </div>
      <div className="text-[9.5px] leading-tight text-[#71717A]">{subtitle}</div>
    </div>
  );

  return (
    <div className="flex w-24 flex-col items-center select-none">
      {captionPosition === "above" && caption}

      <div
        className={`relative grid h-14 w-14 place-items-center border-[1.5px] transition-all ${shape} ${tileBorder}`}
      >
        {/* Top-right reputation chip */}
        <span className="absolute -top-2 -right-2.5 rounded-full border border-[#E4E4E7] bg-white px-1.5 py-0.5 font-mono text-[9px] font-bold text-[#3F3F46] shadow-2xs">
          {agent.standing}
        </span>

        {/* Category icon */}
        <div className={`grid h-8.5 w-8.5 place-items-center rounded-[9px] ${iconColors}`}>
          <AgentIcon id={agent.id} />
        </div>

        {/* Bottom-right status badge */}
        {tileState === "verified" && (
          <span className="absolute -right-1.5 -bottom-1.5 grid h-4.5 w-4.5 place-items-center rounded-full border-2 border-white bg-[#10B981] text-[9px] font-bold text-white">
            ✓
          </span>
        )}
        {tileState === "warn" && (
          <span className="absolute -right-1.5 -bottom-1.5 grid h-4.5 w-4.5 place-items-center rounded-full border-2 border-white bg-[#F59E0B] text-[9px] font-bold text-white">
            !
          </span>
        )}

        {/* Handles on all 4 sides for clean semantic routing */}
        <Handle
          id="top"
          type="source"
          position={Position.Top}
          className="!h-2 !w-2 !border-[#94A3B8] !bg-white"
        />
        <Handle
          id="top-t"
          type="target"
          position={Position.Top}
          className="!h-2 !w-2 !border-[#94A3B8] !bg-white"
        />
        <Handle
          id="bottom"
          type="source"
          position={Position.Bottom}
          className="!h-2 !w-2 !border-[#94A3B8] !bg-white"
        />
        <Handle
          id="bottom-t"
          type="target"
          position={Position.Bottom}
          className="!h-2 !w-2 !border-[#94A3B8] !bg-white"
        />
        <Handle
          id="left"
          type="target"
          position={Position.Left}
          className="!h-2 !w-2 !border-[#94A3B8] !bg-white"
        />
        <Handle
          id="right"
          type="source"
          position={Position.Right}
          className="!h-2 !w-2 !border-[#94A3B8] !bg-white"
        />
        <Handle
          id="right-t"
          type="target"
          position={Position.Right}
          className="!h-2 !w-2 !border-[#94A3B8] !bg-white"
        />
      </div>

      {captionPosition === "below" && caption}
    </div>
  );
}
