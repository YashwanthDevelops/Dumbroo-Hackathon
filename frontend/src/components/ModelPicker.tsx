import { Check, ChevronDown, RefreshCw, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { civitasApi } from "../api/civitasClient";
import { useOpenbotsStore } from "../store/useOpenbotsStore";
import type { ProviderKind } from "../types/civitas";

type Model = { provider: ProviderKind; name: string };
const offline: Model = {provider:"keyless",name:"Local tools"};
const id = (model:Model) => model.provider + ":" + model.name;
const source = (model:Model) => model.provider === "ollama" ? "Local" : "API";
let pending: Promise<Model[]> | undefined;
function catalog() {
  return pending ??= civitasApi.discoverModels(3,true).then(report => {
    const available: Model[] = report.models.filter(model => model.available && !/embed/i.test(model.name));
    for (const p of report.optional_providers) {
      if (p.configured && p.provider !== "keyless" && !available.some(m => m.provider === p.provider)) {
        available.push({provider:p.provider, name:p.default_model});
      }
    }
    return [...new Map(available.map(m => [id(m),m])).values()];
  }).finally(() => { pending = undefined; });
}

export function useModelPicker() {
  const {preferences, updatePreferences} = useOpenbotsStore();
  const [models,setModels] = useState<Model[]>([]);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState(false);
  const [revision,refresh] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true);
    catalog().then(items => { if(active) { setModels(items); setError(false); } })
      .catch(() => { if(active) setError(true); })
      .finally(() => { if(active) setLoading(false); });
    return () => {active = false;};
  },[revision]);
  const preference = preferences.modelProvider;
  const selected = preference === "keyless" ? offline : preferences.modelId
    ? models.find(m => id(m) === preferences.modelId)
    : models.find(m => preference === "local" ? source(m) === "Local" : source(m) === "API") ?? models[0];
  const unavailable = Boolean(preferences.modelId && !selected && !loading);
  const model = selected ?? offline;
  function choose(item: Model) {
    updatePreferences({modelId: item === offline ? "" : id(item), modelProvider: item.provider === "keyless" ? "keyless" : item.provider === "ollama" ? "local" : "cloud"});
  }
  return {models,model,loading,error,choose,unavailable,refresh:()=>refresh(n=>n+1)};
}

export function ModelPicker({picker}: {picker:ReturnType<typeof useModelPicker>}) {
  const {model,models,loading,error,choose,unavailable,refresh} = picker;
  const [open,setOpen] = useState(false);
  const [query,setQuery] = useState("");
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [above,setAbove] = useState(false);
  useEffect(() => {
    if (!open) return;
    input.current?.focus({preventScroll:true});
    const dismiss = (e:PointerEvent) => {if (!root.current?.contains(e.target as Node)) setOpen(false);};
    document.addEventListener("pointerdown",dismiss);
    return () => document.removeEventListener("pointerdown",dismiss);
  },[open]);
  function item(m:Model) {
    return <button type="button" key={id(m)} role="option" aria-selected={id(m)===id(model) && !unavailable}
      onClick={()=>{choose(m);setOpen(false);trigger.current?.focus();}}>
      <span>{m.name}</span>{m !== offline && <small>{source(m)}</small>}{id(m)===id(model) && !unavailable && <Check size={15}/>}
    </button>;
  }
  const matches = models.filter(m=>m.name.toLowerCase().includes(query.trim().toLowerCase()));
  return <div ref={root} className="model-picker" onKeyDown={e=>{
    if (!open) return;
    if (e.key === "Escape") {e.stopPropagation();e.preventDefault();setOpen(false);trigger.current?.focus();}
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const items = Array.from(root.current!.querySelectorAll<HTMLButtonElement>('[role=option]'));
      const index=items.indexOf(document.activeElement as HTMLButtonElement);
      if(items.length) items[index<0 ? (e.key==="ArrowDown"?0:items.length-1) : (index+(e.key==="ArrowDown"?1:-1)+items.length)%items.length].focus();
    }
  }} onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))setOpen(false);}}>
    <button type="button" ref={trigger} className="model-trigger" aria-label="Choose model" aria-expanded={open} aria-haspopup="listbox"
      onClick={()=>{
        const rect=trigger.current!.getBoundingClientRect();
        setAbove(rect.top>window.innerHeight-rect.bottom);
        setQuery("");setOpen(!open);
      }}>
      <span>{loading ? "Finding models..." : unavailable ? "Choose model" : model.name}</span>
      {!loading && !unavailable && model !== offline && <small>{source(model)}</small>}<ChevronDown size={15}/>
    </button>
    {open && <div className="model-menu ob-popup" data-above={above}>
      <div className="model-search"><Search size={16}/><input ref={input} placeholder="Search models" aria-label="Search models" value={query} onChange={e=>setQuery(e.target.value)}/>
        <button type="button" aria-label="Refresh models" onClick={refresh}><RefreshCw size={15} className={loading?"animate-spin":""}/></button></div>
      <div role="listbox" aria-label="Models">
        {matches.map(item)}
        {!matches.length && <p>{loading?"Finding models...":error?"Could not load models. Try refresh.":query?"No matching models":"No models connected"}</p>}
        {!query && item(offline)}
      </div>
    </div>}
  </div>;
}
