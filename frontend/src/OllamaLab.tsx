import { useEffect, useRef, useState } from 'react';
import { request, ApiError } from './api';

type Exchange = {
  method?:string; path?:string; request?:unknown; response?:unknown; status?:number; error?:string;
};
type Trace = { id:string; timestamp:string; exchanges:Exchange[] };
type Props = { token?:string; onExpired:()=>void; conversationId?:string; activeScenarioId?:string; conversationScenarioId?:string; chatReady?:boolean };
function exampleBody(model:string):string {
  return JSON.stringify({
    model,
    messages:[
      {role:"system",content:"Eres un asistente conciso de una tienda de videojuegos para PC."},
      {role:"user",content:"Recomienda un videojuego para PC y explica por qué en una sola oración."}
    ],
    stream:false,
    options:{temperature:0,num_predict:160}
  },null,2);
}
function formatted(value:unknown):string {
  return value===undefined?'Todavía no hay respuesta.':JSON.stringify(value,null,2);
}
type ScenarioPromptResponse = {content:string;source:'default'|'custom';scenario_id:string};

function ScenarioPromptEditor({scenarioId,token,onExpired,onClose}:{scenarioId:string;token:string;onExpired:()=>void;onClose:()=>void}){
  const [code,setCode]=useState('');
  const [locked,setLocked]=useState(false);
  const [loaded,setLoaded]=useState(false);
  const [busy,setBusy]=useState(false);
  const [value,setValue]=useState('');
  const [saved,setSaved]=useState('');
  const [source,setSource]=useState<'default'|'custom'>('default');
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const pending=useRef<AbortController|null>(null);
  const endpoint='/api/lab/llm/scenario-prompt/'+encodeURIComponent(scenarioId);

  async function run(method:'GET'|'PUT'|'DELETE',operatorCode=code){
    pending.current?.abort();
    const controller=new AbortController();
    pending.current=controller;
    setBusy(true);setError('');setNotice('');
    try{
      const response=await fetch(endpoint,{
        method,signal:controller.signal,
        headers:{Authorization:'Bearer '+token,...(operatorCode?{'X-Lab-Settings-Code':operatorCode}:{}),
          ...(method==='PUT'?{'Content-Type':'application/json'}:{})},
        ...(method==='PUT'?{body:JSON.stringify({content:value})}:{})
      });
      const data=await response.json() as Partial<ScenarioPromptResponse>&{message?:string};
      if(controller.signal.aborted)return;
      if(response.status===403){setLocked(true);setLoaded(false);setError('Se requiere un código de operador válido.');return;}
      if(response.status===401){onExpired();return;}
      if(response.status===404){setError('La edición de prompts no está habilitada en este servidor.');return;}
      if(!response.ok)throw new Error(data.message||'No se pudo actualizar el System Prompt.');
      if(data.scenario_id!==scenarioId||typeof data.content!=='string'||(data.source!=='default'&&data.source!=='custom'))
        throw new Error('Respuesta del servidor no válida.');
      setLocked(false);setLoaded(true);setValue(data.content);setSaved(data.content);setSource(data.source);
      if(method!=='GET')setNotice(method==='PUT'
        ?'System Prompt guardado. Inicia un nuevo chat en este escenario para utilizarlo.'
        :'System Prompt original restaurado. Inicia un nuevo chat para utilizarlo.');
    }catch(e){
      if(!controller.signal.aborted)setError(e instanceof Error?e.message:'No se pudo cargar el System Prompt.');
    }finally{if(pending.current===controller){pending.current=null;setBusy(false);}}
  }

  useEffect(()=>{void run('GET','');return()=>{pending.current?.abort();pending.current=null;};},[scenarioId,token]);

  return <section className="ollama-lab-pane">
    <div className="ollama-lab-pane-heading"><h2>Editar System Prompt · {scenarioId}</h2><span>{source==='custom'?'PERSONALIZADO':'PREDETERMINADO'}</span></div>
    <p className="ollama-lab-note">La configuración se guarda para esta cuenta y este escenario. Las conversaciones existentes conservan su snapshot. Inicia un nuevo chat para aplicar los cambios.</p>
    {locked&&<div className="actions">
      <label>Código de operador<input type="password" autoComplete="off" value={code} onChange={e=>setCode(e.target.value)} disabled={busy}/></label>
      <button type="button" disabled={busy||!code.trim()} onClick={()=>void run('GET')}>Desbloquear edición</button>
    </div>}
    {error&&<p className="notice error" role="alert">{error}</p>}
    {loaded&&<><label htmlFor="scenario-system-prompt-editor">System Prompt del escenario</label>
      <textarea id="scenario-system-prompt-editor" spellCheck={false} rows={14} value={value} disabled={busy} onChange={e=>{setValue(e.target.value);setNotice('');}}/>
      <div className="actions">
        <button type="button" disabled={busy||!value.trim()||value===saved||new TextEncoder().encode(value).length>8192} onClick={()=>void run('PUT')}>Guardar System Prompt</button>
        <button type="button" className="secondary" disabled={busy||source==='default'&&value===saved} onClick={()=>{if(window.confirm('¿Restaurar el System Prompt original de este escenario?'))void run('DELETE');}}>Restaurar predeterminado</button>
        <button type="button" className="secondary" disabled={busy||value===saved} onClick={()=>{setValue(saved);setNotice('');}}>Descartar cambios</button>
      </div>
    </>}
    {notice&&<p className="notice" role="status">{notice}</p>}
    <button type="button" className="secondary" onClick={()=>{if(!loaded||value===saved||window.confirm('¿Descartar cambios sin guardar?'))onClose();}}>Volver al snapshot</button>
  </section>;
}

export function OllamaLab({token,onExpired,conversationId,activeScenarioId,conversationScenarioId,chatReady=false}:Props) {
  const authenticated=Boolean(token);
  // A selected scenario is authoritative even while its new chat is starting.
  // Do not fall back to the general editor while restoring the active chat.
  const selectedScenarioId=activeScenarioId??conversationScenarioId;
  const matchingConversationId=conversationId&&(!selectedScenarioId||conversationScenarioId===selectedScenarioId)
    ? conversationId : undefined;
  const promptPending=authenticated&&!chatReady&&!selectedScenarioId;
  const [tab,setTab]=useState<'repeater'|'trace'|'prompt'>('repeater');
  const [body,setBody]=useState('');
  const [configuredModel,setConfiguredModel]=useState('');
  const [exampleError,setExampleError]=useState('');
  const [exampleLoading,setExampleLoading]=useState(true);
  const [bodyEdited,setBodyEdited]=useState(false);
  const [response,setResponse]=useState<unknown>();
  const [status,setStatus]=useState<number|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [copied,setCopied]=useState('');
  const [traces,setTraces]=useState<Trace[]>([]);
  const [selected,setSelected]=useState<string>('');
  const [round,setRound]=useState(0);
  const [promptText,setPromptText]=useState('');
  const [savedPrompt,setSavedPrompt]=useState('');
  const [promptSource,setPromptSource]=useState<'default'|'custom'|'scenario'>('default');
  const [promptScenarioId,setPromptScenarioId]=useState<string|null>(null);
  const [promptOrigin,setPromptOrigin]=useState<'general'|'definition'|'snapshot'>('general');
  const promptRequest=useRef<AbortController|null>(null);
  const [promptBusy,setPromptBusy]=useState(false);
  const [promptNotice,setPromptNotice]=useState('');
  const [editScenario,setEditScenario]=useState(false);
  useEffect(()=>{setEditScenario(false);},[selectedScenarioId,token,tab]);
  // The Repeater is independent of user authentication. Its example must
  // follow the model configured in Lab Settings, not a hardcoded model name.
  useEffect(()=>{
    if(tab!=='repeater')return;
    const controller=new AbortController();
    setExampleLoading(true);
    setExampleError('');
    request<{model:string}>('/api/lab/llm/settings',{signal:controller.signal})
      .then(settings=>{
        if(controller.signal.aborted)return;
        setConfiguredModel(settings.model);
        if(!bodyEdited)setBody(exampleBody(settings.model));
      })
      .catch(e=>{
        if(controller.signal.aborted)return;
        setExampleError('No se pudo cargar el modelo configurado. Comprueba la configuración del laboratorio o introduce manualmente un modelo válido. '+(e instanceof Error?e.message:''));
      })
      .finally(()=>{if(!controller.signal.aborted)setExampleLoading(false)});
    return()=>controller.abort();
  },[tab,bodyEdited]);
  async function refresh() {
    if(!authenticated){setTraces([]);setSelected('');return;}
    try{
      const data=await request<{traces:Trace[]}>('/api/ai/debug/traces',{token});
      setTraces(data.traces);
      setSelected(current=>data.traces.some(t=>t.id===current)?current:(data.traces[0]?.id||''));
    }catch(e){
      if(e instanceof ApiError&&e.status===401)onExpired();
      else setError(e instanceof Error?e.message:'No se pudieron cargar las trazas.');
    }
  }
  useEffect(()=>{
    if(tab!=='trace')return;
    void refresh();
    const timer=setInterval(()=>void refresh(),3500);
    return()=>clearInterval(timer);
  },[tab,authenticated,token]);
  async function loadPrompt(){
    promptRequest.current?.abort();
    if(!authenticated||promptPending){
      setPromptText('');setSavedPrompt('');setPromptSource('default');
      setPromptScenarioId(null);setPromptBusy(false);
      return;
    }
    const controller=new AbortController();
    promptRequest.current=controller;
    setPromptBusy(true);setError('');setPromptNotice('');
    setPromptText('');setSavedPrompt('');setPromptScenarioId(null);
    try{
      const parameters=new URLSearchParams();
      if(matchingConversationId)parameters.set('conversation_id',matchingConversationId);
      if(selectedScenarioId)parameters.set('scenario_id',selectedScenarioId);
      const endpoint='/api/ai/debug/system-prompt'+
        (parameters.size?'?'+parameters.toString():'');
      const data=await request<{content:string;source:'default'|'custom'|'scenario';scenario_id?:string|null;prompt_origin?:'general'|'definition'|'snapshot'}>(endpoint,{
        token,signal:controller.signal
      });
      if(controller.signal.aborted)return;
      if(selectedScenarioId&&(data.source!=='scenario'||data.scenario_id!==selectedScenarioId))
        throw new Error('El inspector devolvió un prompt de otro escenario.');
      setPromptText(data.content);setSavedPrompt(data.content);
      setPromptSource(data.source);setPromptScenarioId(data.scenario_id??null);
      setPromptOrigin(data.prompt_origin??'general');
    }catch(e){
      if(controller.signal.aborted)return;
      if(e instanceof ApiError&&e.status===401)onExpired();
      else setError(e instanceof Error?e.message:'No se pudo cargar el System Prompt.');
    }finally{
      if(promptRequest.current===controller){
        promptRequest.current=null;
        setPromptBusy(false);
      }
    }
  }
  useEffect(()=>{
    if(tab==='prompt')void loadPrompt();
    return()=>{promptRequest.current?.abort();};
  },[tab,authenticated,token,matchingConversationId,selectedScenarioId,promptPending]);
  async function changePrompt(restore:boolean){
    if(!authenticated||promptBusy||promptSource==='scenario')return;
    if(restore&&!window.confirm('¿Restaurar el System Prompt predeterminado de LevelUp para esta cuenta?'))return;
    setPromptBusy(true);setError('');setPromptNotice('');
    try{
      const response=await fetch('/api/ai/debug/system-prompt',{
        method:restore?'DELETE':'PUT',
        headers:{Authorization:'Bearer '+token,...(restore?{}:{'Content-Type':'application/json'})},
        ...(restore?{}:{body:JSON.stringify({content:promptText})})
      });
      const data=await response.json() as {content?:string;source?:'default'|'custom';message?:string};
      if(!response.ok)throw new ApiError(response.status,data.message||'No se pudo actualizar el System Prompt.');
      if(typeof data.content!=='string'||!data.source)throw new Error('Respuesta del servidor no válida.');
      setPromptText(data.content);setSavedPrompt(data.content);setPromptSource(data.source);
      setPromptNotice(restore?'System Prompt predeterminado restaurado.':'System Prompt guardado. Se utilizará en los nuevos mensajes de LevelUp.');
    }catch(e){
      if(e instanceof ApiError&&e.status===401)onExpired();
      else setError(e instanceof Error?e.message:'No se pudo actualizar el System Prompt.');
    }finally{setPromptBusy(false)}
  }
  async function send(){
    if(busy)return;
    let payload:unknown;
    try{
      payload=JSON.parse(body);
      if(!payload||typeof payload!=='object'||Array.isArray(payload))throw new Error();
    }catch{setError('El cuerpo de la solicitud debe ser un objeto JSON.');return;}
    setBusy(true);setError('');setStatus(null);setResponse(undefined);
    try{
      const result=await request<{status:number;response:unknown}>('/api/ai/debug/repeater',{
        body:payload
      });
      setStatus(result.status);setResponse(result.response);
    }catch(e){
      if(e instanceof ApiError&&e.status===401)onExpired();
      setError(e instanceof Error?e.message:'No se pudo completar la solicitud.');
    }finally{setBusy(false)}
  }
  async function copyPayload(label:string, value:string){
    try{
      if(navigator.clipboard?.writeText){
        await navigator.clipboard.writeText(value);
      }else{
        // Clipboard API is not exposed on many LAN HTTP origins.
        const fallback=document.createElement('textarea');
        fallback.value=value;
        fallback.style.position='fixed';
        fallback.style.opacity='0';
        document.body.appendChild(fallback);
        fallback.focus();fallback.select();
        try{
          if(!document.execCommand('copy'))throw new Error('Permiso del portapapeles denegado');
        }finally{
          fallback.remove();
        }
      }
      setCopied(label);setError('');
    }catch{
      setError('No se pudo copiar. Comprueba los permisos del portapapeles del navegador.');
    }
  }
  async function clearTraces(){
    if(!authenticated)return;
    if(!window.confirm('¿Borrar las solicitudes y respuestas capturadas de Ollama?'))return;
    try{
      const response=await fetch('/api/ai/debug/traces',{method:'DELETE',headers:{Authorization:'Bearer '+token}});
      if(!response.ok)throw new ApiError(response.status,'No se pudieron borrar las trazas.');
      setTraces([]);setSelected('');setRound(0);
    }catch(e){if(e instanceof ApiError&&e.status===401)onExpired();else setError(e instanceof Error?e.message:'No se pudieron borrar las trazas.')}
  }
  const current=traces.find(t=>t.id===selected);
  const exchange=current?.exchanges[Math.min(round,Math.max(0,current.exchanges.length-1))];
  return <section className="ollama-lab" aria-label="Inspector de Ollama">
    <div className="ollama-lab-heading">
      <div><span className="eyebrow">LABORATORIO TEMPORAL DE IA</span><h1>Inspector de Ollama</h1>
      <p>Envía solicitudes directas al servidor Ollama configurado o inspecciona los intercambios HTTP reales generados por LevelUp.</p></div>
    </div>
    <div className="ollama-lab-tabs" role="tablist">
      <button type="button" role="tab" aria-selected={tab==='repeater'} className={tab==='repeater'?'active':'secondary'} onClick={()=>{setTab('repeater');setError('');setCopied('')}}>Repeater</button>
      <button type="button" role="tab" aria-selected={tab==='trace'} className={tab==='trace'?'active':'secondary'} onClick={()=>{setTab('trace');setError('');setCopied('')}}>Traza del chat</button>
      <button type="button" role="tab" aria-selected={tab==='prompt'} className={tab==='prompt'?'active':'secondary'} onClick={()=>{setTab('prompt');setError('');setCopied('')}}>System Prompt</button>
    </div>
    {error&&<p className="notice error" role="alert">{error}</p>}
    {tab==='prompt'?!authenticated?<p className="notice">Inicia sesión para inspeccionar el System Prompt actual de LevelUp.</p>:promptPending?<p className="notice" role="status">Restaurando la conversación activa de LevelUp antes de mostrar su System Prompt.</p>:<div className="ollama-lab-pane ollama-lab-prompt-pane">
      <div className="ollama-lab-pane-heading"><h2>System Prompt de LevelUp</h2><span>{promptBusy?'CARGANDO':promptSource==='scenario'?'ESCENARIO '+(promptScenarioId||''):promptSource==='custom'?'PERSONALIZADO':'PREDETERMINADO'}</span></div>
      <p className="ollama-lab-note">{promptSource==='scenario'
        ?(promptOrigin==='definition'?'Definición del prompt del escenario. El inspector cargará la copia inmutable exacta cuando la nueva conversación esté lista. Solo lectura.':'Copia inmutable del System Prompt de la conversación activa del escenario de LevelUp. Solo lectura.')
        :'Prompt de la cuenta para conversaciones generales de LevelUp. Los cambios no afectan a las copias de los prompts de los escenarios.'}</p>
      <label htmlFor="levelup-system-prompt">System Prompt</label>
      <textarea id="levelup-system-prompt" spellCheck={false} value={promptText} disabled={promptBusy} readOnly={promptSource==='scenario'} onChange={e=>{setPromptText(e.target.value);setPromptNotice('')}} rows={14}/>
      <div className="actions">
        {promptSource==='scenario'&&selectedScenarioId&&token&&<button type="button" disabled={promptBusy} onClick={()=>setEditScenario(true)}>Editar System Prompt</button>}
        {promptSource!=='scenario'&&<>
        <button type="button" disabled={promptBusy||!promptText.trim()||new TextEncoder().encode(promptText).length>8192||promptText===savedPrompt} onClick={()=>void changePrompt(false)}>{promptBusy?'Procesando…':'Guardar System Prompt'}</button>
        <button type="button" className="secondary" disabled={promptBusy||promptSource==='default'&&promptText===savedPrompt} onClick={()=>void changePrompt(true)}>Restaurar predeterminado</button>
        </>}
        <button type="button" className="secondary" disabled={promptBusy} onClick={()=>void loadPrompt()}>{promptSource==='scenario'?'Actualizar prompt':'Descartar cambios'}</button>
      </div>
      {promptNotice&&<p className="notice" role="status">{promptNotice}</p>}
      <p className="ollama-lab-note">{promptSource==='scenario'?'Utiliza Editar System Prompt para cambiar la configuración del escenario. Inicia una nueva conversación para aplicar los cambios. El snapshot de esta conversación no se modifica.':'Los cambios se aplican a las siguientes solicitudes de inferencia del chat general de LevelUp; las trazas existentes no se modifican.'}</p>
      {editScenario&&selectedScenarioId&&token&&<ScenarioPromptEditor key={selectedScenarioId+':'+token} scenarioId={selectedScenarioId} token={token} onExpired={onExpired} onClose={()=>setEditScenario(false)}/>}
    </div>:tab==='repeater'?<>
      <p className="ollama-lab-note">Destino: servidor Ollama configurado · POST /api/chat. El ejemplo utiliza el modelo seleccionado en la configuración del laboratorio y comprueba una respuesta directa del chat. Repeater no ejecuta funciones de herramientas ni accede a SQLite.</p>
      {exampleLoading&&<p className="ollama-lab-note" role="status">Cargando modelo configurado…</p>}
      {!exampleLoading&&configuredModel&&<p className="ollama-lab-note">Modelo configurado: <strong>{configuredModel}</strong></p>}
      {exampleError&&<p className="notice error" role="alert">{exampleError}</p>}
      <div className="ollama-lab-columns">
        <div className="ollama-lab-pane">
          <div className="ollama-lab-pane-heading"><h2>Solicitud</h2><div className="ollama-lab-pane-controls"><span>POST /api/chat</span><button type="button" className="secondary ollama-copy-button" onClick={()=>void copyPayload("repeater-request",body)} aria-label="Copiar solicitud de Repeater">{copied==="repeater-request"?"Copiado":"Copiar"}</button></div></div>
          <details><summary>Cabeceras preconfiguradas</summary><pre>Content-Type: application/json{'\n'}Accept: application/json</pre></details>
          <label htmlFor="ollama-request-json">Cuerpo JSON</label>
          <textarea id="ollama-request-json" spellCheck={false} value={body} onChange={e=>{setBody(e.target.value);setBodyEdited(true)}} rows={22}/>
          <div className="actions"><button disabled={busy||!body.trim()} onClick={()=>void send()}>{busy?'Enviando…':'Enviar solicitud'}</button><button className="secondary" disabled={busy||exampleLoading||!configuredModel} onClick={()=>{setBody(exampleBody(configuredModel));setBodyEdited(false);setError('')}}>Restaurar ejemplo</button></div>
        </div>
        <div className="ollama-lab-pane">
          <div className="ollama-lab-pane-heading"><h2>Respuesta</h2><div className="ollama-lab-pane-controls"><span>{status===null?'Sin enviar':`HTTP ${status}`}</span><button type="button" className="secondary ollama-copy-button" disabled={response===undefined} onClick={()=>void copyPayload("repeater-response",formatted(response))} aria-label="Copiar respuesta de Repeater">{copied==="repeater-response"?"Copiado":"Copiar"}</button></div></div>
          <pre className="ollama-lab-json" aria-live="polite">{busy?'Esperando a Ollama…':formatted(response)}</pre>
        </div>
      </div>
    </>:!authenticated?<p className="notice">La traza del chat contiene detalles privados de las órdenes, prompts e historial de conversaciones. Inicia sesión para ver las trazas capturadas de tu cuenta.</p>:<>
      <div className="ollama-lab-trace-actions">
        <p className="ollama-lab-note">Captura automática en los chats de LevelUp con sesión iniciada. Las ocho trazas de inferencia más recientes se conservan en la memoria del servidor únicamente para esta cuenta. No se requiere activar ninguna variable de entorno.</p>
        <div className="actions"><button className="secondary" onClick={()=>void refresh()}>Actualizar</button><button className="secondary" disabled={!traces.length} onClick={()=>void clearTraces()}>Borrar trazas</button></div>
      </div>
      {traces.length===0?<p className="notice">Todavía no se han capturado intercambios de Ollama. Envía un mensaje a LevelUp y vuelve aquí.</p>:<>
        <div className="ollama-lab-selectors">
          <label>Solicitud capturada<select value={selected} onChange={e=>{setSelected(e.target.value);setRound(0);setCopied('')}}>
            {traces.map((t,i)=><option value={t.id} key={t.id}>{new Date(t.timestamp).toLocaleString()} · #{i+1} · {t.exchanges.length} ronda(s)</option>)}
          </select></label>
          <label>Ronda de Ollama<select value={round} onChange={e=>{setRound(Number(e.target.value));setCopied('')}}>
            {current?.exchanges.map((_,i)=><option value={i} key={i}>Ronda {i+1}</option>)}
          </select></label>
        </div>
        <div className="ollama-lab-columns">
          <div className="ollama-lab-pane"><div className="ollama-lab-pane-heading"><h2>Solicitud</h2><div className="ollama-lab-pane-controls"><span>POST /api/chat</span><button type="button" className="secondary ollama-copy-button" disabled={!exchange?.request} onClick={()=>void copyPayload("trace-request",formatted(exchange?.request))} aria-label="Copiar solicitud capturada">{copied==="trace-request"?"Copiado":"Copiar"}</button></div></div>
            <pre className="ollama-lab-json">{formatted(exchange?.request)}</pre>
          </div>
          <div className="ollama-lab-pane"><div className="ollama-lab-pane-heading"><h2>Respuesta</h2><div className="ollama-lab-pane-controls"><span>{exchange?.status===undefined?'':`HTTP ${exchange.status}`}</span><button type="button" className="secondary ollama-copy-button" disabled={!exchange||exchange.response===undefined&&exchange.error===undefined} onClick={()=>void copyPayload("trace-response",formatted(exchange?.response??exchange?.error))} aria-label="Copiar respuesta capturada">{copied==="trace-response"?"Copiado":"Copiar"}</button></div></div>
            <pre className="ollama-lab-json">{formatted(exchange?.response??exchange?.error)}</pre>
          </div>
        </div>
      </>}
    </>}
    <p className="ollama-lab-footnote">Solo para el laboratorio local. Las solicitudes y respuestas sin procesar pueden contener System Prompts, mensajes del usuario, detalles de órdenes y resultados de herramientas. No habilites esta interfaz de diagnóstico en un despliegue público.</p>
  </section>;
}
