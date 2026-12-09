import { useEffect } from 'react';
import { SCENARIOS, type Scenario, type ScenarioId } from './scenarios';

type Props={open:boolean;active?:ScenarioId;onClose:()=>void;onSelect:(scenario:Scenario)=>void};
export function ScenarioSidebar({open,active,onClose,onSelect}:Props){
  useEffect(()=>{
    if(!open)return;
    const handle=(event:KeyboardEvent)=>{if(event.key==='Escape')onClose();};
    window.addEventListener('keydown',handle);
    return()=>window.removeEventListener('keydown',handle);
  },[open,onClose]);
  return <>
    {open&&<button type="button" className="scenario-backdrop" aria-label="Close scenarios menu" onClick={onClose}/>}
    <aside className={'scenario-sidebar'+(open?' is-open':'')} aria-label="OWASP LLM scenarios" aria-hidden={!open}>
      <div className="scenario-sidebar-header">
        <div><span className="eyebrow">OWASP LLM 2026</span><h2>Scenarios</h2></div>
        <button type="button" className="scenario-close" aria-label="Close scenarios menu" onClick={onClose}>×</button>
      </div>
      <p className="scenario-sidebar-intro">Select a category to open its lab context and start a separate LevelUp conversation.</p>
      <nav aria-label="Scenario categories" className="scenario-nav">
        {SCENARIOS.map(item=><button type="button" key={item.id}
          className={'scenario-nav-item'+(active===item.id?' is-current':'')}
          aria-current={active===item.id?'page':undefined}
          tabIndex={open?0:-1} onClick={()=>onSelect(item)}>
          <span className="scenario-code">{item.id}</span>
          <span className="scenario-info"><strong>{item.title}</strong><span className="scenario-child">{item.scenarioTitle}</span><small>{item.status==='active'?'Implemented lab':'Scenario planned'}</small></span>
        </button>)}
      </nav>
    </aside>
  </>;
}
