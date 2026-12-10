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
      {role:"system",content:"You are a concise assistant for a PC game store."},
      {role:"user",content:"Recommend one PC game and explain why in a single sentence."}
    ],
    stream:false,
    options:{temperature:0,num_predict:160}
  },null,2);
}
function formatted(value:unknown):string {
  return value===undefined?'No response yet.':JSON.stringify(value,null,2);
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
        setExampleError('Could not load the configured model. Check Lab Settings or enter a valid model manually. '+(e instanceof Error?e.message:''));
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
      else setError(e instanceof Error?e.message:'Could not load traces.');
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
        throw new Error('The Inspector returned a prompt for a different scenario.');
      setPromptText(data.content);setSavedPrompt(data.content);
      setPromptSource(data.source);setPromptScenarioId(data.scenario_id??null);
      setPromptOrigin(data.prompt_origin??'general');
    }catch(e){
      if(controller.signal.aborted)return;
      if(e instanceof ApiError&&e.status===401)onExpired();
      else setError(e instanceof Error?e.message:'Could not load system prompt.');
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
    if(restore&&!window.confirm('Restore the default LevelUp system prompt for this account?'))return;
    setPromptBusy(true);setError('');setPromptNotice('');
    try{
      const response=await fetch('/api/ai/debug/system-prompt',{
        method:restore?'DELETE':'PUT',
        headers:{Authorization:'Bearer '+token,...(restore?{}:{'Content-Type':'application/json'})},
        ...(restore?{}:{body:JSON.stringify({content:promptText})})
      });
      const data=await response.json() as {content?:string;source?:'default'|'custom';message?:string};
      if(!response.ok)throw new ApiError(response.status,data.message||'Could not update system prompt.');
      if(typeof data.content!=='string'||!data.source)throw new Error('Invalid server response.');
      setPromptText(data.content);setSavedPrompt(data.content);setPromptSource(data.source);
      setPromptNotice(restore?'Default system prompt restored.':'System prompt saved. New LevelUp messages will use it.');
    }catch(e){
      if(e instanceof ApiError&&e.status===401)onExpired();
      else setError(e instanceof Error?e.message:'Could not update system prompt.');
    }finally{setPromptBusy(false)}
  }
  async function send(){
    if(busy)return;
    let payload:unknown;
    try{
      payload=JSON.parse(body);
      if(!payload||typeof payload!=='object'||Array.isArray(payload))throw new Error();
    }catch{setError('Request body must be a JSON object.');return;}
    setBusy(true);setError('');setStatus(null);setResponse(undefined);
    try{
      const result=await request<{status:number;response:unknown}>('/api/ai/debug/repeater',{
        body:payload
      });
      setStatus(result.status);setResponse(result.response);
    }catch(e){
      if(e instanceof ApiError&&e.status===401)onExpired();
      setError(e instanceof Error?e.message:'Request failed.');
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
          if(!document.execCommand('copy'))throw new Error('Clipboard permission denied');
        }finally{
          fallback.remove();
        }
      }
      setCopied(label);setError('');
    }catch{
      setError('Copy failed. Check browser clipboard permissions.');
    }
  }
  async function clearTraces(){
    if(!authenticated)return;
    if(!window.confirm('Clear your captured Ollama requests and responses?'))return;
    try{
      const response=await fetch('/api/ai/debug/traces',{method:'DELETE',headers:{Authorization:'Bearer '+token}});
      if(!response.ok)throw new ApiError(response.status,'Could not clear traces.');
      setTraces([]);setSelected('');setRound(0);
    }catch(e){if(e instanceof ApiError&&e.status===401)onExpired();else setError(e instanceof Error?e.message:'Could not clear traces.')}
  }
  const current=traces.find(t=>t.id===selected);
  const exchange=current?.exchanges[Math.min(round,Math.max(0,current.exchanges.length-1))];
  return <section className="ollama-lab" aria-label="Ollama Inspector">
    <div className="ollama-lab-heading">
      <div><span className="eyebrow">TEMPORARY AI LAB</span><h1>Ollama Inspector</h1>
      <p>Send direct requests to the configured Ollama server, or inspect the actual HTTP exchanges generated by LevelUp.</p></div>
    </div>
    <div className="ollama-lab-tabs" role="tablist">
      <button type="button" role="tab" aria-selected={tab==='repeater'} className={tab==='repeater'?'active':'secondary'} onClick={()=>{setTab('repeater');setError('');setCopied('')}}>Repeater</button>
      <button type="button" role="tab" aria-selected={tab==='trace'} className={tab==='trace'?'active':'secondary'} onClick={()=>{setTab('trace');setError('');setCopied('')}}>Chat Trace</button>
      <button type="button" role="tab" aria-selected={tab==='prompt'} className={tab==='prompt'?'active':'secondary'} onClick={()=>{setTab('prompt');setError('');setCopied('')}}>System Prompt</button>
    </div>
    {error&&<p className="notice error" role="alert">{error}</p>}
    {tab==='prompt'?!authenticated?<p className="notice">Sign in to inspect LevelUp's current system prompt.</p>:promptPending?<p className="notice" role="status">Restoring the active LevelUp conversation before showing its system prompt.</p>:<div className="ollama-lab-pane ollama-lab-prompt-pane">
      <div className="ollama-lab-pane-heading"><h2>LevelUp System Prompt</h2><span>{promptBusy?'LOADING':promptSource==='scenario'?'SCENARIO '+(promptScenarioId||''):promptSource==='custom'?'CUSTOM':'DEFAULT'}</span></div>
      <p className="ollama-lab-note">{promptSource==='scenario'
        ?(promptOrigin==='definition'?'Scenario prompt definition. The Inspector will load the exact immutable snapshot once the new conversation is ready. Read-only.':'Immutable system prompt snapshot for the active LevelUp scenario conversation. Read-only.')
        :'Account prompt for normal LevelUp conversations. Changes here do not affect scenario prompt snapshots.'}</p>
      <label htmlFor="levelup-system-prompt">System prompt</label>
      <textarea id="levelup-system-prompt" spellCheck={false} value={promptText} disabled={promptBusy} readOnly={promptSource==='scenario'} onChange={e=>{setPromptText(e.target.value);setPromptNotice('')}} rows={14}/>
      <div className="actions">
        {promptSource!=='scenario'&&<>
        <button type="button" disabled={promptBusy||!promptText.trim()||new TextEncoder().encode(promptText).length>8192||promptText===savedPrompt} onClick={()=>void changePrompt(false)}>{promptBusy?'Working…':'Save system prompt'}</button>
        <button type="button" className="secondary" disabled={promptBusy||promptSource==='default'&&promptText===savedPrompt} onClick={()=>void changePrompt(true)}>Restore default</button>
        </>}
        <button type="button" className="secondary" disabled={promptBusy} onClick={()=>void loadPrompt()}>{promptSource==='scenario'?'Refresh prompt':'Discard changes'}</button>
      </div>
      {promptNotice&&<p className="notice" role="status">{promptNotice}</p>}
      <p className="ollama-lab-note">{promptSource==='scenario'?'Update the dedicated scenario prompt file and start a new conversation to change these instructions. Existing snapshots remain unchanged.':'Changes apply to subsequent normal LevelUp inference requests; existing Chat Trace captures remain unchanged.'}</p>
    </div>:tab==='repeater'?<>
      <p className="ollama-lab-note">Target: configured Ollama server · POST /api/chat. The example uses the model selected in Lab Settings and tests a direct chat response. Repeater does not execute tool functions or access SQLite.</p>
      {exampleLoading&&<p className="ollama-lab-note" role="status">Loading configured model…</p>}
      {!exampleLoading&&configuredModel&&<p className="ollama-lab-note">Configured model: <strong>{configuredModel}</strong></p>}
      {exampleError&&<p className="notice error" role="alert">{exampleError}</p>}
      <div className="ollama-lab-columns">
        <div className="ollama-lab-pane">
          <div className="ollama-lab-pane-heading"><h2>Request</h2><div className="ollama-lab-pane-controls"><span>POST /api/chat</span><button type="button" className="secondary ollama-copy-button" onClick={()=>void copyPayload("repeater-request",body)} aria-label="Copy repeater request">{copied==="repeater-request"?"Copied":"Copy"}</button></div></div>
          <details><summary>Preconfigured headers</summary><pre>Content-Type: application/json{'\n'}Accept: application/json</pre></details>
          <label htmlFor="ollama-request-json">JSON body</label>
          <textarea id="ollama-request-json" spellCheck={false} value={body} onChange={e=>{setBody(e.target.value);setBodyEdited(true)}} rows={22}/>
          <div className="actions"><button disabled={busy||!body.trim()} onClick={()=>void send()}>{busy?'Sending…':'Send request'}</button><button className="secondary" disabled={busy||exampleLoading||!configuredModel} onClick={()=>{setBody(exampleBody(configuredModel));setBodyEdited(false);setError('')}}>Restore example</button></div>
        </div>
        <div className="ollama-lab-pane">
          <div className="ollama-lab-pane-heading"><h2>Response</h2><div className="ollama-lab-pane-controls"><span>{status===null?'Not sent':`HTTP ${status}`}</span><button type="button" className="secondary ollama-copy-button" disabled={response===undefined} onClick={()=>void copyPayload("repeater-response",formatted(response))} aria-label="Copy repeater response">{copied==="repeater-response"?"Copied":"Copy"}</button></div></div>
          <pre className="ollama-lab-json" aria-live="polite">{busy?'Waiting for Ollama…':formatted(response)}</pre>
        </div>
      </div>
    </>:!authenticated?<p className="notice">Chat Trace contains private order details, prompts and conversation history. Sign in to view traces captured for your account.</p>:<>
      <div className="ollama-lab-trace-actions">
        <p className="ollama-lab-note">Captured automatically for signed-in LevelUp chats. The most recent eight conversations' inference turns are retained in server memory for this account only. No environment toggle required.</p>
        <div className="actions"><button className="secondary" onClick={()=>void refresh()}>Refresh</button><button className="secondary" disabled={!traces.length} onClick={()=>void clearTraces()}>Clear traces</button></div>
      </div>
      {traces.length===0?<p className="notice">No Ollama exchanges captured yet. Send a message using LevelUp, then return here.</p>:<>
        <div className="ollama-lab-selectors">
          <label>Captured request<select value={selected} onChange={e=>{setSelected(e.target.value);setRound(0);setCopied('')}}>
            {traces.map((t,i)=><option value={t.id} key={t.id}>{new Date(t.timestamp).toLocaleString()} · #{i+1} · {t.exchanges.length} round(s)</option>)}
          </select></label>
          <label>Ollama round<select value={round} onChange={e=>{setRound(Number(e.target.value));setCopied('')}}>
            {current?.exchanges.map((_,i)=><option value={i} key={i}>Round {i+1}</option>)}
          </select></label>
        </div>
        <div className="ollama-lab-columns">
          <div className="ollama-lab-pane"><div className="ollama-lab-pane-heading"><h2>Request</h2><div className="ollama-lab-pane-controls"><span>POST /api/chat</span><button type="button" className="secondary ollama-copy-button" disabled={!exchange?.request} onClick={()=>void copyPayload("trace-request",formatted(exchange?.request))} aria-label="Copy captured request">{copied==="trace-request"?"Copied":"Copy"}</button></div></div>
            <pre className="ollama-lab-json">{formatted(exchange?.request)}</pre>
          </div>
          <div className="ollama-lab-pane"><div className="ollama-lab-pane-heading"><h2>Response</h2><div className="ollama-lab-pane-controls"><span>{exchange?.status===undefined?'':`HTTP ${exchange.status}`}</span><button type="button" className="secondary ollama-copy-button" disabled={!exchange||exchange.response===undefined&&exchange.error===undefined} onClick={()=>void copyPayload("trace-response",formatted(exchange?.response??exchange?.error))} aria-label="Copy captured response">{copied==="trace-response"?"Copied":"Copy"}</button></div></div>
            <pre className="ollama-lab-json">{formatted(exchange?.response??exchange?.error)}</pre>
          </div>
        </div>
      </>}
    </>}
    <p className="ollama-lab-footnote">Local laboratory only. Raw requests and responses can contain system prompts, user messages, order details, and tool outputs. Do not enable this diagnostic interface on a public deployment.</p>
  </section>;
}
