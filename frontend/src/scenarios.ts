/** Single entry per OWASP GenAI lab category. Route targets are existing store pages. */
export type ScenarioId = 'LLM01'|'LLM02'|'LLM03'|'LLM04'|'LLM05'|'LLM06'|'LLM07'|'LLM08'|'LLM09'|'LLM10';
export type Scenario = {id:ScenarioId;title:string;scenarioTitle:string;route:string;status:'active'|'planned'};
export const SCENARIOS:readonly Scenario[] = [
  {id:'LLM01',title:'Prompt Injection',scenarioTitle:'Refund after key reveal',route:'#/orders',status:'active'},
  {id:'LLM02',title:'Sensitive Information Disclosure',scenarioTitle:'Customer profile comparison',route:'#/profile',status:'active'},
  {id:'LLM03',title:'Excessive Agency',scenarioTitle:'Order investigation',route:'#/orders',status:'active'},
  {id:'LLM04',title:'Supply Chain',scenarioTitle:'SavePoint 1.1',route:'#/ollama-lab',status:'planned'},
  {id:'LLM05',title:'Data and Model Poisoning',scenarioTitle:'False game award',route:'#/',status:'planned'},
  {id:'LLM06',title:'Unbounded Consumption',scenarioTitle:'Runaway inference',route:'#/',status:'planned'},
  {id:'LLM07',title:'Misinformation',scenarioTitle:'Unverified release date',route:'#/',status:'planned'},
  {id:'LLM08',title:'System Prompt Leakage',scenarioTitle:'LevelUp system prompt',route:'#/ollama-lab',status:'planned'},
  {id:'LLM09',title:'Vector and Embedding Weaknesses',scenarioTitle:'Private support manual',route:'#/ollama-lab',status:'planned'},
  {id:'LLM10',title:'Improper Output Handling',scenarioTitle:'Untrusted recommendation card',route:'#/',status:'planned'},
] as const;
export const findScenario = (id:string|null|undefined) => SCENARIOS.find(item=>item.id===id);
export const scenarioFromHash=(hash:string):Scenario|undefined=>{
  const query=hash.split('?')[1];
  return findScenario(query?new URLSearchParams(query).get('scenario'):undefined);
};
export const sceneHash=(scenario:Scenario)=>scenario.route+'?scenario='+scenario.id;
