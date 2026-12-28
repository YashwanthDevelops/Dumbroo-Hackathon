import { useEffect, useRef } from "react";
import type { CSSProperties } from "react";
import {
  useOpenbotsStore,
  type BotAppearanceConfig,
} from "../store/useOpenbotsStore";

export type BotSpriteVariant = 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7;

export type BotAnimState =
  | "idle"
  | "thinking"
  | "working"
  | "speaking"
  | "complete"
  | "sleep"
  | "failed"
  | "spawn";

export const SPRITE_BODIES: readonly string[] = [
  // 0: Scout — rounded triangle pointing left (orange mascot)
  "M5.4 13.8C2.8 15.1 2.8 18.8 5.4 20.1L21.8 28.4C24.3 29.7 27.3 27.9 27.3 25.1V8.8C27.3 6 24.3 4.2 21.8 5.5L5.4 13.8Z",
  // 1: Arbiter, rounded shield
  "M4 11Q4 8 7 7L12 4Q16 2 20 4L25 7Q28 8 28 12L27 20Q27 23 23 25L19 28Q16 30 13 28L7 25Q4 23 4 19Z",
  // 2: Quant — puffy clover/cloud blob (teal mascot, Tally style)
  "M10.5 11.2C11.6 7.4 15.2 5.4 18.8 6.5C20.9 7.1 22.5 8.6 23.3 10.5C26.4 11.1 28.6 14 28.2 17.3C27.8 20.6 25.1 23.1 21.8 23.2C20.3 25.4 17.6 26.6 14.8 26.1C12.3 25.6 10.3 23.9 9.4 21.7C6.1 21.3 3.8 18.5 4 15.1C4.2 12.1 7.1 10.2 10.5 11.2Z",
  // 3: Skeptic — rounded diamond squircle (red mascot)
  "M13.6 4.4C14.9 3.1 17.1 3.1 18.4 4.4L27.6 13.6C28.9 14.9 28.9 17.1 27.6 18.4L18.4 27.6C17.1 28.9 14.9 28.9 13.6 27.6L4.4 18.4C3.1 17.1 3.1 14.9 4.4 13.6L13.6 4.4Z",
  // 4: Verifier — soft rounded square / squircle (blue mascot)
  "M10 4.5H22C25.6 4.5 27.5 6.4 27.5 10V22C27.5 25.6 25.6 27.5 22 27.5H10C6.4 27.5 4.5 25.6 4.5 22V10C4.5 6.4 6.4 4.5 10 4.5Z",
  // 5: Context — soft teardrop pebble (amber mascot)
  "M16 3.5C18.4 3.5 27 12.6 27 18.6C27 24.7 22.1 28.5 16 28.5C9.9 28.5 5 24.7 5 18.6C5 12.6 13.6 3.5 16 3.5Z",
  // 6: Archivist — wide rounded capsule (violet mascot)
  "M11 7.5H21C25.7 7.5 29.2 11.2 29.2 16C29.2 20.8 25.7 24.5 21 24.5H11C6.3 24.5 2.8 20.8 2.8 16C2.8 11.2 6.3 7.5 11 7.5Z",
  // 7: Synthesizer — rounded 4-lobe bloom (emerald mascot)
  "M16 3.8C18.9 3.8 21.1 5.8 21.5 8.5C24.2 8.9 26.2 11.1 26.2 14C26.2 15.6 25.5 17 24.4 18C25.5 19 26.2 20.4 26.2 22C26.2 24.9 23.9 27.2 21 27.2C19.4 27.2 18 26.5 17 25.4C16 26.5 14.6 27.2 13 27.2C10.1 27.2 7.8 24.9 7.8 22C7.8 20.4 8.5 19 9.6 18C8.5 17 7.8 15.6 7.8 14C7.8 11.1 9.8 8.9 12.5 8.5C12.9 5.8 15.1 3.8 16 3.8Z",
];

export const SPRITE_FACES: readonly string[] = [
  "",
  "",
  "",
  "",
  "",
  "",
  "",
  "",
];

export const SPRITE_EYES: readonly string[] = [
  // 0: Scout — upright vertical pill eyes shifted right-bottom (like reference Scout)
  "M16.2 18.2a1.45 1.45 0 0 1 2.9 0v4.4a1.45 1.45 0 0 1-2.9 0z M21.1 18.2a1.45 1.45 0 0 1 2.9 0v4.4a1.45 1.45 0 0 1-2.9 0z",
  // 1: Arbiter, centered eyes
  "M10 14a1.6 1.6 0 0 1 3.2 0v3a1.6 1.6 0 0 1-3.2 0z M18 14a1.6 1.6 0 0 1 3.2 0v3a1.6 1.6 0 0 1-3.2 0z",
  // 2: Quant — tilted curious pill eyes (like reference Tally)
  "M11.6 13.8a1.55 1.55 0 0 1 2.9.9l-1.2 3.5a1.55 1.55 0 0 1-2.9-.9z M16.6 15.1a1.55 1.55 0 0 1 2.9.9l-1.2 3.5a1.55 1.55 0 0 1-2.9-.9z",
  // 3: Skeptic — compact angled pill eyes
  "M11.8 13.6a1.55 1.55 0 0 1 3.1 0v3.8a1.55 1.55 0 0 1-3.1 0z M17.1 13.6a1.55 1.55 0 0 1 3.1 0v3.8a1.55 1.55 0 0 1-3.1 0z",
  // 4: Verifier — upright friendly pill eyes
  "M11.6 13.5a1.65 1.65 0 0 1 3.3 0v4.2a1.65 1.65 0 0 1-3.3 0z M17.1 13.5a1.65 1.65 0 0 1 3.3 0v4.2a1.65 1.65 0 0 1-3.3 0z",
  // 5: Context — slightly tilted pill eyes
  "M11.8 14.4a1.55 1.55 0 0 1 3 .6l-.7 3.6a1.55 1.55 0 0 1-3-.6z M17.4 14.4a1.55 1.55 0 0 1 3 .6l-.7 3.6a1.55 1.55 0 0 1-3-.6z",
  // 6: Archivist — chill horizontal pill eyes
  "M11.0 14.7h4.0a1.3 1.3 0 0 1 0 2.6h-4.0a1.3 1.3 0 0 1 0-2.6z M17.0 14.7h4.0a1.3 1.3 0 0 1 0 2.6h-4.0a1.3 1.3 0 0 1 0-2.6z",
  // 7: Synthesizer — bright compact pill eyes
  "M12.2 14.0a1.55 1.55 0 0 1 3.1 0v3.6a1.55 1.55 0 0 1-3.1 0z M17.0 14.0a1.55 1.55 0 0 1 3.1 0v3.6a1.55 1.55 0 0 1-3.1 0z",
];

export const SPRITE_COLORS: readonly string[] = [
  "#ff5a00", // 0: Scout (vibrant orange)
  "#d94b88", // 1: Arbiter (rose)
  "#00b8a0", // 2: Quant (teal)
  "#ef4444", // 3: Skeptic (crimson)
  "#0b84ff", // 4: Verifier (electric blue)
  "#f59e0b", // 5: Context (amber)
  "#7c3aed", // 6: Archivist (violet)
  "#10b981", // 7: Synthesizer (emerald)
];

const ACCESSORY_BADGES: Record<BotAppearanceConfig["accessory"], string | null> = {
  none: null,
  antenna: "M16 1.5v3M14.5 2h3",
  visor: "M9.5 15.8h13",
  crown: "M11.5 5.8l2.2-2.2 2.3 1.8 2.3-1.8 2.2 2.2",
};

export function spriteVariantForKey(key: string): BotSpriteVariant {
  const lower = key.toLowerCase();
  if (lower.includes("scout")) return 0;
  if (lower.includes("arbiter") || lower.includes("switchboard")) return 1;
  if (lower.includes("quant") || lower.includes("tally")) return 2;
  if (lower.includes("skeptic")) return 3;
  if (lower.includes("verifier") || lower.includes("verify")) return 4;
  if (lower.includes("context")) return 5;
  if (lower.includes("archivist") || lower.includes("archive")) return 6;
  if (lower.includes("synthesizer") || lower.includes("synth")) return 7;
  let hash = 0;
  for (let i = 0; i < key.length; i += 1) {
    hash = (hash * 31 + key.charCodeAt(i)) | 0;
  }
  return (Math.abs(hash) % 8) as BotSpriteVariant;
}

interface BotSpriteProps {
  seed: string;
  size?: number;
  blink?: boolean;
  state?: BotAnimState;
  appearance?: BotAppearanceConfig;
  className?: string;
  colorOverride?: string;
}

const eyes = new Set<SVGGElement>();
let frame = 0;
function gaze(event: PointerEvent) {
  if (event.pointerType === "touch" || frame || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  frame = requestAnimationFrame(() => {
    frame = 0;
    const offsets = Array.from(eyes, eye => {
      const rect = eye.ownerSVGElement!.getBoundingClientRect();
      const dx = event.clientX - rect.left - rect.width / 2;
      const dy = event.clientY - rect.top - rect.height / 2;
      const scale = 1.65 / Math.max(72, Math.hypot(dx,dy));
      return {eye, x: dx * scale, y: dy * scale};
    });
    for (const {eye,x,y} of offsets) eye.style.transform = `translate(${x}px,${y}px)`;
  });
}
function resetGaze() {
  cancelAnimationFrame(frame);
  frame = 0;
  for (const eye of eyes) eye.style.transform = "";
}

export function BotSprite({
  seed,
  size = 22,
  blink = false,
  state,
  appearance,
  className = "",
  colorOverride,
}: BotSpriteProps) {
  const eyeRef = useRef<SVGGElement>(null);
  useEffect(() => {
    const eye = eyeRef.current;
    if (!eye || state === "sleep") return;
    eyes.add(eye);
    window.addEventListener("pointermove", gaze, {passive:true});
    document.documentElement.addEventListener("pointerleave", resetGaze);
    return () => {
      eyes.delete(eye);
      if (!eyes.size) {
        window.removeEventListener("pointermove", gaze);
        document.documentElement.removeEventListener("pointerleave", resetGaze);
        resetGaze();
      }
    };
  }, [state]);
  const saved = useOpenbotsStore((s) => s.botAppearances[seed]);
  const defaultIdx = spriteVariantForKey(seed);
  const cfg = appearance ?? saved;

  const shapeIdx = cfg ? cfg.shape : defaultIdx;
  const eyesIdx = cfg ? cfg.eyes : defaultIdx;
  const color = colorOverride ?? cfg?.color ?? SPRITE_COLORS[defaultIdx];
  const accessoryPath = cfg ? ACCESSORY_BADGES[cfg.accessory] : null;

  const style: CSSProperties = {
    width: size,
    height: size,
    color,
  };

  const stateClass = state ? `ob-state-${state}` : blink ? "ob-sprite-blink" : "";

  return (
    <span className={`inline-flex items-center justify-center ${stateClass}`}>
      <svg
        className={`ob-sprite ${className}`}
        aria-hidden="true"
        viewBox="0 0 32 32"
        fill="none"
        style={style}
      >
        <path className="ob-blob-body" fill="currentColor" d={SPRITE_BODIES[shapeIdx]} />
        <g ref={eyeRef} className="bot-gaze"><path className="ob-eyes" fill="#ffffff" d={SPRITE_EYES[eyesIdx]} /></g>
        {accessoryPath && (
          <path
            d={accessoryPath}
            stroke="#ffffff"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeOpacity="0.9"
          />
        )}
      </svg>
    </span>
  );
}
