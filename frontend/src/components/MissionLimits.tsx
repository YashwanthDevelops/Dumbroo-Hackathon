import { CalendarDays, Clock3, Coins, Minus, Plus, Users, X } from "lucide-react";

function Stepper({label,value,max,onChange}:{label:string;value:number;max:number;onChange:(n:number)=>void}) {
  return <div className="limit-stepper">
    <button type="button" aria-label={"Decrease "+label} disabled={value<=1} onClick={()=>onChange(value-1)}><Minus size={15}/></button>
    <input aria-label={"Mission "+label} type="number" min={1} max={max} value={value}
      onFocus={event=>event.target.select()} onChange={event=>onChange(Math.min(max, Math.max(1,Math.round(Number(event.target.value)) || 1)))}/>
    <button type="button" aria-label={"Increase "+label} disabled={value>=max} onClick={()=>onChange(value+1)}><Plus size={15}/></button>
  </div>;
}

export function MissionLimits({scope,deadline,budget,team,setScope,setDeadline,setBudget,setTeam,close}:{
  scope:string;deadline:string;budget:number;team:number;setScope:(s:string)=>void;setDeadline:(s:string)=>void;
  setBudget:(n:number)=>void;setTeam:(n:number)=>void;close:()=>void;
}) {
  return <section className="mission-limits" aria-label="Mission limits" onKeyDown={e=>{if(e.key==="Escape")close();}}>
    <header><h3>Mission limits</h3><button type="button" aria-label="Close limits" onClick={close}><X size={17}/></button></header>
    <div className="limits-grid">
      <label><CalendarDays/><span>Period</span><input aria-label="Mission scope" placeholder="Any time" value={scope} onChange={e=>setScope(e.target.value)}/></label>
      <label><Clock3/><span>Deadline</span><input type="time" aria-label="Mission deadline" value={deadline} onChange={e=>setDeadline(e.target.value)}/></label>
      <div><Coins/><span>Credits</span><Stepper label="budget" value={budget} max={100} onChange={setBudget}/></div>
      <div><Users/><span>Team size</span><Stepper label="team size" value={team} max={12} onChange={setTeam}/></div>
    </div>
    <footer><button type="button" onClick={()=>{setScope("");setDeadline("08:30");setBudget(40);setTeam(5);}}>Reset defaults</button>
      <button type="button" onClick={close}>Done</button></footer>
  </section>;
}
