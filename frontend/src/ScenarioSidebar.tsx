import { useEffect } from 'react';
import { SCENARIOS, type Scenario, type ScenarioId } from './scenarios';

type Props = {
  open:boolean;
  active?:ScenarioId;
  onClose:()=>void;
  onToggle:()=>void;
  onSelect:(scenario:Scenario)=>void;
};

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
            fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <rect x="2.5" y="4" width="19" height="16" rx="2"/>
            <path d="M9 4v16"/>
            {open?<path d="m16.5 9-3 3 3 3"/>:<path d="m14 9 3 3-3 3"/>}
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
          <span className="scenario-nav-glyph" aria-hidden="true">{item.id}</span>
          {open&&<span className="scenario-info">
            <strong>{item.title}</strong>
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
