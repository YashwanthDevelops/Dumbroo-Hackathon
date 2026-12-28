import { ModelPicker, useModelPicker } from "./ModelPicker";
﻿import { useEffect, useRef, useState } from "react";
import { Monitor, SlidersHorizontal, Bell, Keyboard, X, Check, ChevronDown } from "lucide-react";
import { useOpenbotsStore, type OpenbotsPreferences } from "../store/useOpenbotsStore";

const sections = [["General",Monitor],["Missions",SlidersHorizontal],["Preferences",Bell],["Shortcuts",Keyboard]] as const;
function Choice({label, options, value, onChange}: {
  label:string; options:Record<string,string>; value:string; onChange:(value:string)=>void;
}) {
  const [open,setOpen] = useState(false);
  const [above,setAbove] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const keys = Object.keys(options);
  function show() {
    const button = trigger.current;
    if (!button) return;
    const bounds = button.getBoundingClientRect();
    const limit = button.closest("dialog")?.getBoundingClientRect().bottom ?? window.innerHeight;
    setAbove(limit - bounds.bottom < keys.length * 40 + 20 && bounds.top > keys.length * 40);
    setOpen(true);
  }
  useEffect(() => {
    if (open) list.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]')?.focus({preventScroll:true});
  },[open]);
  function close() {
    setOpen(false);
    trigger.current?.focus({preventScroll:true});
  }
  return <div className="ob-choice-row"><span>{label}</span>
    <div className="ob-choice" onBlur={e => {if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);}}
      onKeyDown={event => {
        if (open && event.key === "Escape") {
          event.preventDefault(); event.stopPropagation(); close(); return;
        }
        if (!["ArrowUp","ArrowDown","Home","End"].includes(event.key)) return;
        event.preventDefault();
        if (!open) {show();return;}
        const buttons = Array.from(list.current?.querySelectorAll("button") ?? []);
        const current = buttons.indexOf(document.activeElement as HTMLButtonElement);
        const next = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1 :
          (current + (event.key === "ArrowDown" ? 1 : -1) + buttons.length) % buttons.length;
        buttons[next]?.focus();
      }}>
      <button type="button" ref={trigger} className="ob-choice-trigger" aria-label={label} aria-haspopup="listbox"
        aria-expanded={open} onClick={() => open ? close() : show()}>
        {options[value]}<ChevronDown size={15}/>
      </button>
      {open && <div className="ob-choice-list" ref={list} role="listbox" aria-label={label} data-above={above}>
        {keys.map(key => <button type="button" key={key} role="option" tabIndex={-1} aria-selected={key===value}
          onClick={() => {onChange(key);close();}}>{options[key]}{key===value && <Check size={15}/>}</button>)}
      </div>}
    </div>
  </div>;
}

function ModelSetting() {
  const picker = useModelPicker();
  return <div className="ob-choice-row"><span>Model</span><ModelPicker picker={picker}/></div>;
}

export function OpenbotsSettingsModal() {
  const {settingsOpen,setSettingsOpen,preferences,updatePreferences} = useOpenbotsStore();
  const [section,setSection] = useState("General");
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = dialog.current;
    if (!el || !settingsOpen) return;
    el.showModal();
    return () => el.close();
  },[settingsOpen]);
  if (!settingsOpen) return null;
  const close = () => setSettingsOpen(false);
  function choice(key: Exclude<keyof OpenbotsPreferences,"defaultPreviewPlan" | "modelId">, label:string, options:Record<string,string>) {
    return <Choice label={label} options={options} value={preferences[key]}
      onChange={value => updatePreferences({[key]:value})}/>;
  }
  return <dialog ref={dialog} className="ob-settings" aria-label="Openbots Settings"
    onCancel={close} onClick={event => { if(event.target === event.currentTarget) close(); }}>
    <div className="ob-settings-inner">
      <nav aria-label="Settings categories">
        <strong>Settings</strong>
        {sections.map(([name,Icon]) => <button key={name} aria-current={section === name ? "page" : undefined}
          onClick={() => setSection(name)}><Icon size={17}/>{name}</button>)}
        <select aria-label="Settings category" value={section} onChange={event=>setSection(event.target.value)}>
          {sections.map(([name])=><option key={name}>{name}</option>)}
        </select>
      </nav>
      <section key={section}>
        <header><h2>{section}</h2><button aria-label="Close settings" onClick={close}><X size={19}/></button></header>
        {section === "General" && <>
          {choice("appearance","Appearance",{graphite:"Dark",light:"Light",contrast:"High contrast"})}
          <ModelSetting/>
          {choice("notifications","Notifications",{decisions:"Decisions only",all:"All updates",off:"Off"})}
        </>}
        {section === "Missions" && <>
          {choice("executionStyle","Execution",{parallel:"Parallel",sequential:"Sequential"})}
          <label>Review plans before launch<input type="checkbox" role="switch" checked={preferences.defaultPreviewPlan}
            onChange={e => updatePreferences({defaultPreviewPlan:e.target.checked})}/></label>
          {choice("permissions","Permissions",{ask:"Ask first",supervised:"Supervised",readonly:"Read only"})}
        </>}
        {section === "Preferences" && <>
          {choice("dataRetention","Data management",{keep:"Keep history",session:"Session only"})}
          <p>Preferences are saved in this browser. Changing them does not delete existing missions.</p>
        </>}
        {section === "Shortcuts" && [["Search","Ctrl / Cmd + K"],["Mention a bot","@"],["Send","Enter"],["New line","Shift + Enter"],["Close","Esc"]].map(([action,key]) =>
          <div className="ob-key" key={action}>{action}<kbd>{key}</kbd></div>)}
      </section>
    </div>
  </dialog>;
}
