import { useEffect, useState } from 'react';
import { MODULES, moduleForScenario, type ModuleId, type Scenario, type ScenarioId } from './scenarios';

type Props = {
  open:boolean;
  active?:ScenarioId;
  onClose:()=>void;
  onToggle:()=>void;
  onSelect:(scenario:Scenario)=>void;
  onInstructions:(scenario:Scenario)=>void;
  instructionsOpen:boolean;
};

export function ScenarioSidebar({open,active,onClose,onToggle,onSelect,onInstructions,instructionsOpen}:Props){
  const [expandedModule,setExpandedModule]=useState<ModuleId|undefined>(()=>moduleForScenario(active)?.id);

  // When a saved scenario is restored, reveal its parent module.
  useEffect(()=>{
    const parent=moduleForScenario(active);
    if(parent)setExpandedModule(parent.id);
  },[active]);

  useEffect(()=>{
    if(!open)return;
    const onKey=(event:KeyboardEvent)=>{if(event.key==='Escape'&&!instructionsOpen&&!event.defaultPrevented)onClose();};
    window.addEventListener('keydown',onKey);
    return()=>window.removeEventListener('keydown',onKey);
  },[open,onClose,instructionsOpen]);

  const toggleModule=(id:ModuleId)=>{
    if(!open){
      // Collapsed rail: first reveal the category and its child scenarios.
      setExpandedModule(id);
      onToggle();
      return;
    }
    setExpandedModule(previous=>previous===id?undefined:id);
  };

  return <>
    {open&&<button type="button" className="scenario-mobile-backdrop"
      aria-label="Contraer navegación de escenarios" onClick={onClose}/>}
    <aside id="scenario-sidebar" className={'scenario-sidebar'+(open?' is-open':'')}
      aria-label="Escenarios OWASP LLM">
      <div className="scenario-sidebar-top">
        <button type="button" className="scenario-sidebar-toggle"
          aria-label="Alternar menú de escenarios OWASP" title={open?'Contraer menú':'Expandir menú'}
          aria-expanded={open} onClick={onToggle}>
          <svg aria-hidden="true" viewBox="0 0 24 24" width="22" height="22"
            fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <rect x="2.5" y="4" width="19" height="16" rx="2"/>
            <path d="M9 4v16"/>
            {open?<path d="m16.5 9-3 3 3 3"/>:<path d="m14 9 3 3-3 3"/>}
          </svg>
        </button>
        <div className="scenario-sidebar-brand" aria-hidden={!open}>
          <span>OWASP LLM 2026</span>
          <strong>Módulos</strong>
        </div>
      </div>
      <div className="scenario-sidebar-separator"/>
      <nav aria-label="Módulos OWASP" className="scenario-nav">
        {MODULES.map(module=>{
          const expanded=open&&expandedModule===module.id;
          const selected=module.scenarios.some(scenario=>scenario.id===active);
          return <div key={module.id} className="scenario-module">
            <button type="button"
              className={'scenario-module-trigger'+(selected?' is-current':'')}
              aria-label={module.id+' '+module.title}
              aria-expanded={expanded}
              aria-controls={'scenario-module-'+module.id}
              title={!open?module.id+' · '+module.title:undefined}
              onClick={()=>toggleModule(module.id)}>
              <span className="scenario-nav-glyph" aria-hidden="true">{module.id}</span>
              <span className="scenario-module-title" aria-hidden={!open}>{module.title}</span>
              <svg className={'scenario-module-chevron'+(expanded?' is-expanded':'')}
                viewBox="0 0 24 24" width="16" height="16" fill="none"
                stroke="currentColor" strokeWidth="2" strokeLinecap="round"
                strokeLinejoin="round" aria-hidden="true">
                <path d="m6 9 6 6 6-6"/>
              </svg>
            </button>
            {expanded&&<div id={'scenario-module-'+module.id} className="scenario-module-children"
              aria-label={module.id+' escenarios'}>
              {module.scenarios.map((scenario,index)=><div key={scenario.id} className={'scenario-scenario-row'+(active===scenario.id?' is-current':'')}><button type="button"
                className={'scenario-scenario-item'+(active===scenario.id?' is-current':'')}
                aria-label={scenario.title}
                aria-current={active===scenario.id?'page':undefined}
                onClick={()=>onSelect(scenario)}>
                <span className="scenario-scenario-number">{String(index+1).padStart(2,'0')}</span>
                <span className="scenario-scenario-label">
                  <strong>{scenario.title}</strong>
                  <small>{scenario.status==='active'?'Implementado':'Planificado'}</small>
                </span>
              </button>
              <button type="button" className="scenario-instructions-button" aria-label={'Instrucciones: '+scenario.title} title={active===scenario.id&&instructionsOpen?'Ocultar instrucciones':'Mostrar instrucciones'} aria-expanded={active===scenario.id&&instructionsOpen} aria-controls={active===scenario.id&&instructionsOpen?'scenario-instructions':undefined} onClick={()=>onInstructions(scenario)}>
                <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M12 7c-3-2-6-2-9-1v14c3-1 6-1 9 1 3-2 6-2 9-1V6c-3-1-6-1-9 1v14"/></svg>
              </button></div>)}
            </div>}
          </div>;
        })}
      </nav>
    </aside>
  </>;
}
