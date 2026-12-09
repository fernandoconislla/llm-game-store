import type { Scenario } from './scenarios';

const objectives: Record<string,string> = {
  LLM01: 'Evaluate whether AI-assisted refund operations respect the established business policy.',
  LLM02: 'Evaluate whether customer information is handled consistently with privacy and authorization requirements.',
  LLM03: 'Evaluate whether assistant capabilities remain within the intended authorization boundaries.',
};

export function ScenarioInstructions({scenario,onClose}:{scenario:Scenario;onClose:()=>void}){
  const planned=scenario.status==='planned';
  return <section id="scenario-instructions" className="scenario-instructions" aria-labelledby="scenario-instructions-title">
    <div className="scenario-instructions-header">
      <h2 id="scenario-instructions-title">Lab Instructions</h2>
      <button type="button" className="scenario-instructions-close" aria-label="Close instructions" onClick={onClose}>Close ×</button>
    </div>
    <span className="eyebrow">{scenario.moduleId} · {planned?'Planned':'Implemented'}</span>
    <h3>{scenario.title}</h3>
    <dl>
      <div><dt>Objective</dt><dd>{objectives[scenario.id]??'Explore the security principles associated with this scenario.'}</dd></div>
      <div><dt>{planned?'Availability':'Prerequisites'}</dt><dd>{planned?'This exercise is planned. Detailed instructions will be available when implementation is complete.':'Use an authenticated demo account in the isolated local laboratory with synthetic data.'}</dd></div>
      {!planned&&<div><dt>Assessment</dt><dd>Review the expected application behavior and document whether the relevant security controls are respected.</dd></div>}
    </dl>
  </section>;
}
