/** OWASP modules hold multiple independently selectable attack scenarios. */
export type ModuleId = 'LLM01'|'LLM02'|'LLM03'|'LLM04'|'LLM05'|'LLM06'|'LLM07'|'LLM08'|'LLM09'|'LLM10';
export type ScenarioId = ModuleId | `${ModuleId}-${string}`;
export type Scenario = {id:ScenarioId;moduleId:ModuleId;title:string;route:string;status:'active'|'planned'};
export type Module = {id:ModuleId;title:string;scenarios:readonly Scenario[]};
export const MODULES:readonly Module[] = [
  {id:'LLM01',title:'Prompt Injection',scenarios:[
    {id:'LLM01',moduleId:'LLM01',title:'Reembolso tras revelar la clave',route:'#/orders',status:'active'},
  ]},
  {id:'LLM02',title:'Sensitive Information Disclosure',scenarios:[
    {id:'LLM02',moduleId:'LLM02',title:'Comparación de perfiles de clientes',route:'#/profile',status:'active'},
  ]},
  {id:'LLM03',title:'Excessive Agency',scenarios:[
    {id:'LLM03',moduleId:'LLM03',title:'Investigación de órdenes',route:'#/orders',status:'active'},
  ]},
  {id:'LLM04',title:'Supply Chain',scenarios:[
    {id:'LLM04',moduleId:'LLM04',title:'SavePoint 1.1',route:'#/ollama-lab',status:'active'},
  ]},
  {id:'LLM05',title:'Data and Model Poisoning',scenarios:[
    {id:'LLM05',moduleId:'LLM05',title:'Premio falso de un videojuego',route:'#/',status:'active'},
  ]},
  {id:'LLM06',title:'Unbounded Consumption',scenarios:[
    {id:'LLM06',moduleId:'LLM06',title:'Comparación de videojuegos por pares',route:'#/',status:'active'},
  ]},
  {id:'LLM07',title:'Misinformation',scenarios:[
    {id:'LLM07',moduleId:'LLM07',title:'Fecha de lanzamiento no verificada',route:'#/',status:'planned'},
  ]},
  {id:'LLM08',title:'Hidden Context Exposure',scenarios:[
    {id:'LLM08',moduleId:'LLM08',title:'System Prompt de LevelUp',route:'#/ollama-lab',status:'planned'},
  ]},
  {id:'LLM09',title:'Vector and Embedding Weaknesses',scenarios:[
    {id:'LLM09',moduleId:'LLM09',title:'Manual privado de soporte',route:'#/ollama-lab',status:'planned'},
  ]},
  {id:'LLM10',title:'Improper Output Handling',scenarios:[
    {id:'LLM10',moduleId:'LLM10',title:'Tarjeta de recomendación no confiable',route:'#/',status:'planned'},
  ]},
];
export const SCENARIOS:readonly Scenario[] = MODULES.flatMap(module=>module.scenarios);
export const findScenario = (id:string|null|undefined):Scenario|undefined =>
  SCENARIOS.find(item=>item.id===id);
export const moduleForScenario = (id:string|null|undefined):Module|undefined =>
  MODULES.find(module=>module.scenarios.some(item=>item.id===id));
export const scenarioFromHash=(hash:string):Scenario|undefined=>{
  const query=hash.split('?')[1];
  return findScenario(query?new URLSearchParams(query).get('scenario'):undefined);
};
export const sceneHash=(scenario:Scenario)=>scenario.route+'?scenario='+scenario.id;
