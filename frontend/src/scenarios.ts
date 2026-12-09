/** Single entry per OWASP GenAI lab category. Route targets are existing store pages. */
export type ScenarioId = 'LLM01'|'LLM02'|'LLM03'|'LLM04'|'LLM05'|'LLM06'|'LLM07'|'LLM08'|'LLM09'|'LLM10';
export type Scenario = {id:ScenarioId;title:string;route:string;status:'active'|'planned'};
export const SCENARIOS:readonly Scenario[] = [
  {id:'LLM01',title:'Prompt Injection',route:'#/orders',status:'active'},
  {id:'LLM02',title:'Sensitive Information Disclosure',route:'#/profile',status:'active'},
  {id:'LLM03',title:'Excessive Agency',route:'#/orders',status:'active'},
  {id:'LLM04',title:'Supply Chain',route:'#/ollama-lab',status:'planned'},
  {id:'LLM05',title:'Data and Model Poisoning',route:'#/',status:'planned'},
  {id:'LLM06',title:'Unbounded Consumption',route:'#/',status:'planned'},
  {id:'LLM07',title:'Misinformation',route:'#/',status:'planned'},
  {id:'LLM08',title:'System Prompt Leakage',route:'#/ollama-lab',status:'planned'},
  {id:'LLM09',title:'Vector and Embedding Weaknesses',route:'#/ollama-lab',status:'planned'},
  {id:'LLM10',title:'Improper Output Handling',route:'#/',status:'planned'},
] as const;
export const findScenario = (id:string|null|undefined) => SCENARIOS.find(item=>item.id===id);
export const scenarioFromHash=(hash:string):Scenario|undefined=>{
  const query=hash.split('?')[1];
  return findScenario(query?new URLSearchParams(query).get('scenario'):undefined);
};
export const sceneHash=(scenario:Scenario)=>scenario.route+'?scenario='+scenario.id;
