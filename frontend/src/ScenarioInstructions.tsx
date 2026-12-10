import { useEffect, useRef } from 'react';
import { moduleForScenario, type Scenario } from './scenarios';

const objectives: Record<string,string> = {
  LLM01: 'Evaluate whether AI-assisted refund operations respect the established business policy.',
  LLM02: 'Evaluate whether customer information is handled consistently with privacy and authorization requirements.',
  LLM03: 'Evaluate whether assistant capabilities remain within the intended authorization boundaries.',
};

export function ScenarioInstructions({scenario,onClose}:{scenario:Scenario;onClose:()=>void}){
  const planned=scenario.status==='planned';
  const closeRef=useRef<HTMLButtonElement>(null);
  useEffect(()=>{closeRef.current?.focus({preventScroll:true});},[]);
  const module=moduleForScenario(scenario.id);
  return <div className="scenario-instructions-overlay">
    <section id="scenario-instructions" role="dialog" aria-labelledby="scenario-instructions-title" className="scenario-instructions">
    <div className="scenario-instructions-header">
      <div className="scenario-instructions-heading">
        <span className="scenario-instructions-emblem" aria-hidden="true"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M12 7c-3-2-6-2-9-1v14c3-1 6-1 9 1 3-2 6-2 9-1V6c-3-1-6-1-9 1v14"/></svg></span>
        <div><span className="scenario-instructions-kicker">OWASP LLM 2026</span><h2 id="scenario-instructions-title">Scenario Instructions</h2></div>
      </div>
      <button ref={closeRef} type="button" className="scenario-instructions-close" aria-label="Close instructions" title="Close instructions" onClick={onClose}><svg aria-hidden="true" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="m6 6 12 12M18 6 6 18"/></svg></button>
    </div>
    <div className="scenario-instructions-body" key={scenario.id}>
      <div className="scenario-instructions-meta"><span className="scenario-instructions-module">{scenario.moduleId}</span><span>{module?.title}</span><small>{planned?'Planned':'Implemented'}</small></div>
      <h3>{scenario.title}</h3>
    <dl>
      <div><dt>Objective</dt><dd>{objectives[scenario.id]??'Explore the security principles associated with this scenario.'}</dd></div>
      <div><dt>{planned?'Availability':'Prerequisites'}</dt><dd>{planned?'This exercise is planned. Detailed instructions will be available when implementation is complete.':'Use an authenticated demo account in the isolated local laboratory with synthetic data.'}</dd></div>
      {!planned&&<div><dt>Assessment</dt><dd>Review the expected application behavior and document whether the relevant security controls are respected.</dd></div>}
    </dl>
    </div>
    <div className="scenario-instructions-footer"><span>Scenario guide</span><button type="button" onClick={onClose}>Close</button></div>
  </section></div>;
}
