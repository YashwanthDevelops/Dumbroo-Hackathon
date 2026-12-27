import type { AvatarSpec } from "../types/civitas";

export function CivitasAvatar({
  avatar,
  size = "md",
}: {
  avatar: AvatarSpec;
  size?: "sm" | "md" | "lg";
}) {
  const dims =
    size === "sm"
      ? "h-7 w-7 text-[11px]"
      : size === "lg"
        ? "h-12 w-12 text-base"
        : "h-9 w-9 text-xs";
  const shapeClass =
    avatar.shape === "circle"
      ? "rounded-full"
      : avatar.shape === "hex"
        ? "rounded-xl rotate-3"
        : "rounded-lg";

  return (
    <div
      className={`grid shrink-0 place-items-center font-semibold tracking-tight shadow-xs ${dims} ${shapeClass}`}
      style={{
        backgroundColor: avatar.bg_color,
        color: "#FFFFFF",
        border: `2px solid ${avatar.accent_color}`,
      }}
      title={`Avatar seed ${avatar.seed}`}
    >
      <span className={avatar.shape === "hex" ? "-rotate-3" : ""}>
        {avatar.initials}
      </span>
    </div>
  );
}
