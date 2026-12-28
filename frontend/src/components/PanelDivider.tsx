import { useLayoutEffect, useRef, useState } from "react";
import { GripVertical } from "lucide-react";

const storageKey = "openbots.conversation.width";
function readWidth() {
  try {
    const saved = Number(localStorage.getItem(storageKey));
    return saved >= 280 && saved <= 960 ? saved : 380;
  } catch { return 380; }
}

export function PanelDivider() {
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef<{pointer:number;start:number;width:number} | null>(null);
  const [width,setWidth] = useState(readWidth);
  const [available,setAvailable] = useState(1000);
  const min = Math.min(280, Math.floor(available * .37));
  const max = Math.max(min,Math.min(960,available - Math.min(320,Math.floor(available * .42))));
  const clamp = (value:number) => Math.round(Math.max(min,Math.min(max,value)));
  const actual = clamp(width);
  useLayoutEffect(()=>{
    const parent = ref.current?.parentElement;
    if (!parent) return;
    setAvailable(parent.clientWidth);
    const observer = new ResizeObserver(([entry])=>setAvailable(entry.contentRect.width));
    observer.observe(parent);
    return () => {observer.disconnect();parent.style.removeProperty("--conversation-width");};
  },[]);
  useLayoutEffect(()=>{
    ref.current?.parentElement?.style.setProperty("--conversation-width",actual+"px");
  },[actual]);
  function commit(value:number) {
    setWidth(value);
    try {localStorage.setItem(storageKey,String(value));} catch { /* session only */ }
  }
  return <div className="panel-divider" ref={ref} role="separator" tabIndex={0}
    aria-orientation="vertical" aria-label="Resize conversation" aria-controls="mission-conversation"
    aria-valuemin={min} aria-valuemax={max} aria-valuenow={actual} aria-valuetext={actual+" pixels"}
    title="Drag to resize · Double-click to reset"
    onPointerDown={event=>{
      if(event.button!==0) return;
      drag.current={pointer:event.pointerId,start:event.clientX,width:actual};
      event.currentTarget.setPointerCapture(event.pointerId);
      event.currentTarget.dataset.dragging="true";
    }}
    onPointerMove={event=>{
      const origin=drag.current;
      if(origin && origin.pointer===event.pointerId) setWidth(clamp(origin.width+origin.start-event.clientX));
    }}
    onLostPointerCapture={event=>{
      if(!drag.current) return;
      drag.current=null;
      delete event.currentTarget.dataset.dragging;
      commit(actual);
    }}
    onDoubleClick={()=>commit(380)}
    onKeyDown={event=>{
      const step=event.shiftKey?64:16;
      const keys:Record<string,number>={ArrowLeft:actual+step,ArrowRight:actual-step,Home:min,End:max,Enter:380};
      if(!(event.key in keys))return;
      event.preventDefault();
      commit(clamp(keys[event.key]));
    }}>
      <GripVertical size={14}/>
    </div>;
}
