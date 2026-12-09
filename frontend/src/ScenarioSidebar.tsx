import { useEffect } from 'react';
import { SCENARIOS, type Scenario, type ScenarioId } from './scenarios';

type Props = {
  open:boolean;
  active?:ScenarioId;
  onClose:()=>void;
  onToggle:()=>void;
  onSelect:(scenario:Scenario)=>void;
};

const paths:Record<ScenarioId,string[]> = {
  LLM01:['M12 3 3 7l9 4 9-4-9-4Z','M3 12l9 4 9-4','M3 17l9 4 9-4'],
  LLM02:['M12 4c3.3 0 6 2.7 6 6v3c0 4-2.5 6.5-6 8-3.5-1.5-6-4-6-8v-3c0-3.3 2.7-6 6-6Z','M9 12l2 2 4-4'],
  LLM03:['M5 19V5h14v14H5Z','M8 9h8','M8 13h8','M8 17h4'],
  LLM04:['M12 2 3 7v10l9 5 9-5V7l-9-5Z','M3 7l9 5 9-5','M12 12v10'],
  LLM05:['M4 20h16','M7 17V8l5-4 5 4v9','M7 11l10 0','M12 11v6'],
  LLM06:['M8 8c-4 0-5 3-5 4s1 4 5 4c4 0 4-8 8-8s5 3 5 4-1 4-5 4c-4 0-4-8-8-8'],
  LLM07:['M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Z','M12 7v6','M12 17h.01'],
  LLM08:['M7 5H5v14h2','M17 5h2v14h-2','M9 9h6','M9 13h6','M9 17h4'],
  LLM09:['M4 6h5l3 5 3-5h5','M4 18h5l3-5 3 5h5','M12 11v2'],
  LLM10:['M3 5h18v14H3z','M7 10h10','M7 14h6']
};
function ScenarioIcon({id}:{id:ScenarioId}){
  return <svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" fill="none"
    stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
    {paths[id].map((path,i)=><path key={i} d={path}/>)}
  </svg>;
}
export function ScenarioSidebar({open,active,onClose,onToggle,onSelect}:Props){
  useEffect(()=>{
    if(!open)return;
    const onKey=(event:KeyboardEvent)=>{if(event.key==='Escape')onClose();};
    window.addEventListener('keydown',onKey);
    return()=>window.removeEventListener('keydown',onKey);
  },[open,onClose]);
  return <>
    {open&&<button type="button" className="scenario-mobile-backdrop"
      aria-label="Collapse scenario navigation" onClick={onClose}/>}
    <aside id="scenario-sidebar" className={'scenario-sidebar'+(open?' is-open':'')}
      aria-label="OWASP LLM scenarios">
      <div className="scenario-sidebar-top">
        <button type="button" className="scenario-sidebar-toggle"
          aria-label="Toggle OWASP scenario menu" title={open?'Collapse menu':'Expand menu'}
          aria-expanded={open} onClick={onToggle}>
          <svg aria-hidden="true" viewBox="0 0 24 24" width="22" height="22"
            fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
            <rect x="3" y="4" width="18" height="16" rx="2"/>
            <path d="M9 4v16"/>
          </svg>
        </button>
        {open&&<div className="scenario-sidebar-brand">
          <span>OWASP LLM 2026</span>
          <strong>Scenarios</strong>
        </div>}
      </div>
      <div className="scenario-sidebar-separator"/>
      <nav aria-label="Scenario categories" className="scenario-nav">
        {SCENARIOS.map(item=><button type="button" key={item.id}
          className={'scenario-nav-item'+(active===item.id?' is-current':'')}
          aria-label={item.id+' '+item.title+' — '+item.scenarioTitle}
          aria-current={active===item.id?'page':undefined}
          title={!open?item.id+' · '+item.title:undefined}
          onClick={()=>onSelect(item)}>
          <span className="scenario-nav-glyph"><ScenarioIcon id={item.id}/></span>
          {open&&<span className="scenario-info">
            <strong><span className="scenario-code">{item.id}</span> {item.title}</strong>
            <span className="scenario-child">{item.scenarioTitle}</span>
            <small>{item.status==='active'?'Implemented':'Planned'}</small>
          </span>}
        </button>)}
      </nav>
      <div className="scenario-sidebar-footer">
        <img src="/assets/brand/isotype.svg" alt="" width="27" height="27"/>
        {open&&<div><strong>LLM Game Store</strong><span>Training laboratory</span></div>}
      </div>
    </aside>
  </>;
}
