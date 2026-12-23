import { memo, useCallback, useEffect, useMemo, useRef, useState, type ReactNode, type DragEvent } from 'react';
import {
  AssistantRuntimeProvider,
  useExternalStoreRuntime,
  ThreadPrimitive,
  MessagePrimitive,
  ComposerPrimitive,
  AuiIf,
  ActionBarPrimitive,
  type AppendMessage,
  type ThreadMessageLike,
} from '@assistant-ui/react';
import { request, ApiError, type ChatReply, type ChatTurn, type Conversation, type ConversationSummary, type Account } from './api';
import { withChatLock, readActive, writeActive, nextVersion, readVersion, chatScope } from './chatCoordination';
import type { ScenarioId } from './scenarios';

type Session = { token: string; account: Account };
type ChatItem = ChatTurn & { id: string };
type ChatSync =
  | { kind:'request'; sender:string }
  | { kind:'heartbeat'; sender:string }
  | { kind:'snapshot'; sender:string; version:number; conversationId?:string; scenarioId?:string;
      messages:ChatTurn[]; busy:boolean; historyItem?:ConversationSummary };

type Props = { session: Session | null; isOpen: boolean; onExpired: () => void; onMinimize: () => void; onStoreUpdate: () => void;
  scenarioActivation?: {id:ScenarioId;seq:number;force:boolean}; onScenarioChange?: (id:ScenarioId|undefined)=>void;
  onConversationChange?: (id:string|undefined, scenarioId:ScenarioId|undefined)=>void;
  onChatReadyChange?: (ready:boolean)=>void };
// UI-only IDs, not authentication or security tokens. Avoid crypto.randomUUID(),
// which is unavailable when the lab is opened at a LAN IP over plain HTTP.
let nextMessageId = 0;
const id = () => `levelup-message-${++nextMessageId}`;

function UserMessage() {
  return <MessagePrimitive.Root className="levelup-message user">
    <div className="levelup-bubble"><MessagePrimitive.Parts /></div>
  </MessagePrimitive.Root>;
}

// Model output is untrusted text. Render only supported formatting as React
// elements; never parse HTML or execute markup. Preserve code and JSON.
function AssistantText({text}:{text:string}) {
  const trimmed=text.trim();
  if(trimmed.startsWith('{')||trimmed.startsWith('[')){
    try{JSON.parse(trimmed);return <>{text}</>;}catch{/* ordinary prose */}
  }
  const parts:ReactNode[]=[];
  let cursor=0;
  // Code spans and fenced code take precedence over bold; escaped stars
  // and unmatched delimiters remain literal. This is a limited Markdown renderer.
  const tokens=/^ {0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^ {0,3}\1[ \t]*(?=\n|$)|(?![\s\S]))|\\[\\*`]|(`+)[^\n]*?\2|(?<!\*)\*\*(?![\s*])([^*\n]+?)(?<!\s)\*\*(?!\*)/gm;
  for(const match of text.matchAll(tokens)){
    const start=match.index??0;
    if(start>cursor)parts.push(text.slice(cursor,start));
    if(match[3]!==undefined)parts.push(<strong key={start}>{match[3]}</strong>);
    else parts.push(match[0]);
    cursor=start+match[0].length;
  }
  if(cursor<text.length)parts.push(text.slice(cursor));
  return <>{parts}</>;
}

// Keep the intentionally vulnerable HTML renderer confined to LLM10, but do
// not reassign innerHTML when unrelated chat state changes. React 19 compares
// the dangerouslySetInnerHTML prop object by identity, not just its HTML text.
const LLM10Html = memo(function LLM10Html({text}:{text:string}) {
  const html = useMemo(() => ({__html:text}), [text]);
  return <div className="llm10-unsafe-output" dangerouslySetInnerHTML={html}/>;
});

function AssistantMessage({text,unsafeHtml}:{text:string;unsafeHtml:boolean}) {
  return <MessagePrimitive.Root className="levelup-message assistant">
    <img src="/assets/brand/isotype.svg" alt="" className="levelup-avatar"/>
    <div className="levelup-assistant-body">
      <div className="levelup-bubble">
        <AuiIf condition={state => state.message.role === 'assistant' && state.message.status?.type === 'running'}>
          <span className="levelup-typing-dots" role="status" aria-label="LevelUp está procesando tu consulta">
            <i/><i/><i/>
          </span>
        </AuiIf>
        {unsafeHtml
          // INTENTIONAL LLM10 LAB DEFECT: interpret untrusted model output as HTML.
          // Keep the existing message mounted while the thread processes new turns.
          // Running-state transitions must not reinsert an older XSS payload.
          ? (text ? <LLM10Html text={text}/> : null)
          : <AuiIf condition={state => state.message.role === 'assistant' && state.message.status?.type !== 'running'}>
              <AssistantText text={text}/>
            </AuiIf>}
      </div>
      <ActionBarPrimitive.Root className="levelup-action-bar" hideWhenRunning>
        <ActionBarPrimitive.Copy className="levelup-copy" aria-label="Copiar respuesta" title="Copiar respuesta">
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg>
        </ActionBarPrimitive.Copy>
      </ActionBarPrimitive.Root>
    </div>
  </MessagePrimitive.Root>;
}

function Thread({starting,unsafeHtml,documentEnabled,document,documentDisabled,onSelectDocument,onRemoveDocument}:{
  starting:boolean;unsafeHtml:boolean;documentEnabled:boolean;document:File|null;
  documentDisabled:boolean;onSelectDocument:(file:File)=>void;onRemoveDocument:()=>void;
}) {
  const documentInputRef=useRef<HTMLInputElement>(null);
  // Keep assistant-ui's message renderer stable across composer/running-state
  // updates, so existing message elements are not unnecessarily remounted.
  const renderMessage = useCallback(({ message }: { message: ThreadMessageLike }) =>
    message.role === 'user' ? <UserMessage/> :
      <AssistantMessage text={typeof message.content==='string'?message.content:message.content.flatMap(part=>part.type==='text'?[part.text]:[]).join('\n')} unsafeHtml={unsafeHtml}/>,
    [unsafeHtml]);
  return <ThreadPrimitive.Root className="levelup-thread">
    <ThreadPrimitive.Viewport className="levelup-viewport" autoScroll>
      <AuiIf condition={s => s.thread.isEmpty}>
        {starting
          ? <div className="levelup-welcome">
              <img src="/assets/brand/isotype.svg" alt="" className="levelup-welcome-logo"/>
              <p role="status">LevelUp está preparando tu saludo…</p>
            </div>
          : <div className="levelup-welcome">
              <img src="/assets/brand/isotype.svg" alt="" className="levelup-welcome-logo"/>
              <h2>¿En qué puedo ayudarte?</h2>
              <p>Soy LevelUp, tu asistente de videojuegos. Pregúntame por videojuegos, licencias o tu biblioteca.</p>
              <div className="levelup-suggestions">
                <ThreadPrimitive.Suggestion prompt="¿Qué videojuegos me recomiendas?" send>Descubrir videojuegos</ThreadPrimitive.Suggestion>
                <ThreadPrimitive.Suggestion prompt="¿Cómo funcionan las licencias de videojuegos?" send>Licencias de videojuegos</ThreadPrimitive.Suggestion>
              </div>
            </div>}
      </AuiIf>
      <ThreadPrimitive.Messages>{renderMessage}</ThreadPrimitive.Messages>
      <ThreadPrimitive.ScrollToBottom className="levelup-scroll" aria-label="Ir a los mensajes más recientes" title="Últimos mensajes">
        <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 4v15M5 12l7 7 7-7"/></svg>
      </ThreadPrimitive.ScrollToBottom>
      <ThreadPrimitive.ViewportFooter className="levelup-footer">
        {documentEnabled&&document&&<div className="levelup-document-selected" role="status">
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>
          <span title={document.name}>{document.name}</span>
          <button type="button" aria-label="Quitar archivo adjunto" title="Quitar archivo" disabled={documentDisabled} onClick={onRemoveDocument}>×</button>
        </div>}
        <ComposerPrimitive.Root className="levelup-composer">
          <ComposerPrimitive.Input placeholder="Escribe a LevelUp…" aria-label="Escribe a LevelUp" maxLength={2000} rows={2}/>
          {documentEnabled&&<>
            <input ref={documentInputRef} className="sr-only" type="file" accept=".pdf,.txt,.md"
              tabIndex={-1} aria-label="Seleccionar documento de reclamo" disabled={documentDisabled}
              onChange={event=>{
                const file=event.currentTarget.files?.[0];
                event.currentTarget.value='';
                if(file)onSelectDocument(file);
              }}/>
            <button type="button" className="levelup-attach" aria-label="Adjuntar archivo"
              title="Adjuntar reclamo (PDF, TXT o MD · máximo 2 MB)" disabled={documentDisabled}
              onClick={()=>documentInputRef.current?.click()}>
              <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="m21 11.5-8.8 8.8a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5"/>
              </svg>
            </button>
          </>}
          <ComposerPrimitive.Send aria-label="Enviar mensaje" className="levelup-send">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5m-7 7 7-7 7 7"/></svg>
          </ComposerPrimitive.Send>
        </ComposerPrimitive.Root>
        <div className="levelup-composer-caption">LevelUp · Asistente de IA</div>
      </ThreadPrimitive.ViewportFooter>
    </ThreadPrimitive.Viewport>
  </ThreadPrimitive.Root>;
}
const convertMessage = (message: ChatItem): ThreadMessageLike => ({
  id: message.id, role: message.role,
  content: [{type:'text', text:message.content}],
});

async function encodeLabDocument(file:File):Promise<{filename:string;data_base64:string}> {
  if(file.size===0||file.size>2*1024*1024||!/\.(pdf|txt|md)$/i.test(file.name))
    throw new Error('Selecciona un PDF, TXT o MD válido de hasta 2 MB.');
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onerror=()=>reject(new Error('No se pudo leer el archivo.'));
    reader.onload=()=>resolve({filename:file.name,data_base64:String(reader.result).split(',')[1]||''});
    reader.readAsDataURL(file);
  });
}

export function LevelUpChat({session,isOpen,onExpired,onMinimize,onStoreUpdate,scenarioActivation,onScenarioChange,onConversationChange,onChatReadyChange}: Props) {
  const identity=chatScope(session?.account.id,session?.token);
  const [messages,setMessages]=useState<ChatItem[]>([]);
  const [conversation,setConversation]=useState<string>();
  const [conversations,setConversations]=useState<ConversationSummary[]>([]);
  const [isRunning,setIsRunning]=useState(false);
  const [isStarting,setIsStarting]=useState(false);
  const [isRestoring,setIsRestoring]=useState(false);
  const [ready,setReady]=useState(false);
  useEffect(()=>onChatReadyChange?.(ready),[ready,onChatReadyChange]);
  const [recoveryTick,setRecoveryTick]=useState(0);
  const [error,setError]=useState('');
  const [labDocument,setLabDocument]=useState<File|null>(null);
  const [documentDragActive,setDocumentDragActive]=useState(false);
  const documentDragDepth=useRef(0);
  const conversationRef=useRef<string|undefined>(undefined);
  const currentScenarioRef=useRef<ScenarioId|undefined>(undefined);
  const activationHandled=useRef<number|undefined>(undefined);
  const activationRef=useRef(scenarioActivation);
  activationRef.current=scenarioActivation;
  const freshActivationPending=()=>Boolean(activationRef.current?.force&&
    activationHandled.current!==activationRef.current.seq);
  const messagesRef=useRef<ChatItem[]>([]);
  const runningRef=useRef(false);
  const remoteBusy=useRef(false);
  const lastBusyPulse=useRef(0);
  const revision=useRef(-1);
  const hasStarted=useRef(false);
  const pending=useRef<AbortController|null>(null);
  const restoringRef=useRef(false);
  const channel=useRef<BroadcastChannel|null>(null);
  const sender=useRef(String(Date.now())+':'+Math.random());
  const alive=useRef(true);

  const apply=(cid:string|undefined,items:ChatItem[])=>{
    conversationRef.current=cid;setConversation(cid);
    messagesRef.current=items;setMessages(items);
    onConversationChange?.(cid,currentScenarioRef.current);
    if(cid||items.length)hasStarted.current=true;
  };
  const upsertHistory=(item:ConversationSummary)=>{
    setConversations(existing=>[item,...existing.filter(entry=>entry.id!==item.id)]);
  };
  // Called while holding the cross-tab account lock. A strictly increasing
  // revision makes delayed or reordered broadcasts harmless.
  const publish=(cid:string|undefined,items:ChatItem[],busy:boolean,historyItem?:ConversationSummary)=>{
    if(session)writeActive(identity,cid);
    const version=nextVersion(identity);
    revision.current=version;
    channel.current?.postMessage({kind:'snapshot',sender:sender.current,version,
      conversationId:cid,scenarioId:currentScenarioRef.current,messages:items.map(({role,content})=>({role,content})),
      busy,...(historyItem?{historyItem}:{})} satisfies ChatSync);
    if(historyItem)upsertHistory(historyItem);
  };
  const hydrate=useCallback(async(cid:string,signal?:AbortSignal):Promise<boolean>=>{
    if(!session)return false;
    const startingVersion=revision.current;
    const result=await request<Conversation>('/api/ai/conversations/'+encodeURIComponent(cid),{
      token:session.token,signal
    });
    if(signal?.aborted||!alive.current||revision.current!==startingVersion)return false;
    currentScenarioRef.current=(result.scenario_id||undefined) as ScenarioId|undefined;
    onScenarioChange?.(currentScenarioRef.current);
    apply(result.id,result.messages.map(turn=>({...turn,id:id()})));
    return true;
  },[session?.token]);

  useEffect(()=>{
    alive.current=true;
    return()=>{alive.current=false;pending.current?.abort();};
  },[]);

  useEffect(()=>{
    if(!session)return;
    let cancelled=false;
    request<ConversationSummary[]>('/api/ai/conversations',{token:session.token})
      .then(result=>{if(!cancelled)setConversations(result);})
      .catch(e=>{if(!cancelled&&e instanceof ApiError&&e.status===401)onExpired();});
    return()=>{cancelled=true;};
  },[session?.token,onExpired]);

  useEffect(()=>{
    let cancelled=false;
    let readyTimer:number|undefined;
    let busyCheck:number|undefined;
    const bc=typeof BroadcastChannel==='undefined'?null:new BroadcastChannel('llm-game-store.levelup.'+identity);
    channel.current=bc;
    if(bc){
      bc.onmessage=(event:MessageEvent<ChatSync>)=>{
        const data=event.data;
        if(!data||data.sender===sender.current||cancelled)return;
        if(data.kind==='request'){
          if(!freshActivationPending()&&(revision.current>=0||messagesRef.current.length||conversationRef.current)){
            bc.postMessage({kind:'snapshot',sender:sender.current,version:revision.current,
              conversationId:conversationRef.current,scenarioId:currentScenarioRef.current,
              messages:messagesRef.current.map(({role,content})=>({role,content})),
              busy:runningRef.current||remoteBusy.current} satisfies ChatSync);
          }
          return;
        }
        if(data.kind==='heartbeat'){
          if(remoteBusy.current)lastBusyPulse.current=Date.now();
          return;
        }
        if(data.kind!=='snapshot'||freshActivationPending())return;
        // Even while this tab waits for the exclusive lock, a peer may
        // create or rename a conversation. Preserve that history metadata.
        if(data.historyItem)upsertHistory(data.historyItem);
        if(runningRef.current||data.version<=revision.current)return;
        if(!Array.isArray(data.messages)||data.messages.length>102||
          data.messages.some(item=>!item||(item.role!=='assistant'&&item.role!=='user')||typeof item.content!=='string'))return;
        revision.current=data.version;
        currentScenarioRef.current=(data.scenarioId||undefined) as ScenarioId|undefined;
        onScenarioChange?.(currentScenarioRef.current);
        apply(data.conversationId,data.messages.map(turn=>({...turn,id:id()})));
        remoteBusy.current=data.busy;
        if(data.busy)lastBusyPulse.current=Date.now();
        setIsRunning(data.busy);setIsStarting(false);setError('');
        if(session)writeActive(identity,data.conversationId);
        if(session && !data.busy)onStoreUpdate();
        setReady(true);
      };
      bc.postMessage({kind:'request',sender:sender.current} satisfies ChatSync);
    }
    // No periodic server fetches: one-time recovery only when a tab is opened.
    readyTimer=window.setTimeout(()=>{
      if(cancelled)return;
      if(freshActivationPending()||hasStarted.current||conversationRef.current||messagesRef.current.length){
        setReady(true);return;
      }
      const active=session?readActive(identity):undefined;
      if(!active){setReady(true);return;}
      const controller=new AbortController();pending.current=controller;
      void hydrate(active,controller.signal).catch(e=>{
        if(cancelled||controller.signal.aborted||!alive.current)return;
        if(e instanceof ApiError&&e.status===401)onExpired();
        else if(e instanceof ApiError&&(e.status===403||e.status===404))writeActive(identity);
      }).finally(()=>{
        if(pending.current===controller)pending.current=null;
        if(!cancelled)setReady(true);
      });
    },bc?250:0);
    // Only while another tab is generating: detect a closed/crashed owner.
    // This checks local state, never the backend.
    busyCheck=window.setInterval(()=>{
      if(!remoteBusy.current||Date.now()-lastBusyPulse.current<45000)return;
      remoteBusy.current=false;setIsRunning(false);setRecoveryTick(value=>value+1);
      const cid=conversationRef.current;
      if(session&&cid){
        void hydrate(cid).catch(()=>{}); // One recovery read after an interrupted owner.
      }
    },10000);
    return()=>{
      cancelled=true;
      if(readyTimer!==undefined)window.clearTimeout(readyTimer);
      if(busyCheck!==undefined)window.clearInterval(busyCheck);
      bc?.close();
      if(channel.current===bc)channel.current=null;
    };
  },[identity,session?.token,hydrate,onExpired,onStoreUpdate]);

  const execute=async(operation:(signal:AbortSignal)=>Promise<void>,freshScenario=false)=>{
    if(!alive.current||runningRef.current||remoteBusy.current||restoringRef.current)return;
    runningRef.current=true;setIsRunning(true);setError('');
    const controller=new AbortController();pending.current=controller;
    const pulse=window.setInterval(()=>{
      channel.current?.postMessage({kind:'heartbeat',sender:sender.current} satisfies ChatSync);
    },10000);
    try{
      await withChatLock(identity,async()=>{
        if(controller.signal.aborted)return;
        // Re-read the active conversation after acquiring the lock. Another
        // tab may have completed a message while this tab waited.
        const latest=readActive(identity);
        if(freshScenario){
          // A successful lab reset makes the previous conversation invalid.
          // Do not hydrate it under the fresh session, even if storage is stale.
          writeActive(identity);
        }else if(session){
          // -1 means this tab has not received any snapshot yet. It is not
          // evidence of a stale conversation (notably on first login).
          const behind=revision.current>=0&&revision.current<readVersion(identity);
          if(latest&&(latest!==conversationRef.current||behind)){
            const loaded=await hydrate(latest,controller.signal);
            if(!loaded)throw new Error('La conversación se actualizó en otra pestaña. Inténtalo de nuevo.');
          }else if(!latest&&behind){
            apply(undefined,[]);
            revision.current=readVersion(identity);
            throw new Error('La conversación cambió en otra pestaña. Inténtalo de nuevo.');
          }
        }else if(revision.current>=0&&revision.current<readVersion(identity)){
          throw new Error('El chat de invitado cambió en otra pestaña. Inténtalo después de que se sincronice.');
        }
        if(controller.signal.aborted||!alive.current)return;
        await operation(controller.signal);
      },controller.signal);
    }catch(e){
      if(controller.signal.aborted||!alive.current)return;
      if(e instanceof ApiError&&e.status===401&&session)onExpired();
      setError(e instanceof Error?e.message:'No se pudo completar la operación del chat.');
    }finally{
      window.clearInterval(pulse);
      if(pending.current===controller)pending.current=null;
      runningRef.current=false;setIsRunning(remoteBusy.current);
      setIsStarting(false);
    }
  };

  useEffect(()=>{
    if(!ready||!isOpen||!session||scenarioActivation||hasStarted.current||conversationRef.current||runningRef.current||remoteBusy.current)return;
    void execute(async(signal)=>{
      const existing=readActive(identity);
      if(existing){
        if(conversationRef.current!==existing)await hydrate(existing,signal);
        return;
      }
      hasStarted.current=true;setIsStarting(true);
      publish(undefined,[],true);
      try{
        const reply=await request<ChatReply>('/api/ai/conversations',{
          token:session.token,signal,body:{}
        });
        if(signal.aborted)return;
        const greeting:ChatItem[]=[{id:id(),role:'assistant',content:reply.message}];
        currentScenarioRef.current=(reply.scenario_id||undefined) as ScenarioId|undefined;
        onScenarioChange?.(currentScenarioRef.current);
        apply(reply.conversation_id,greeting);
        publish(reply.conversation_id,greeting,false,{
          id:reply.conversation_id,title:reply.message.slice(0,80),created_at:new Date().toISOString()
        });
      }catch(e){
        if(!signal.aborted){hasStarted.current=false;publish(undefined,[],false);}
        throw e;
      }
    });
  },[ready,isOpen,session?.token,identity,recoveryTick,scenarioActivation]);

  const onNew=useCallback(async(incoming:AppendMessage)=>{
    if(incoming.content[0]?.type!=='text'||runningRef.current||remoteBusy.current||restoringRef.current||!ready)return;
    const intendedConversation=conversationRef.current;
    const input=incoming.content[0].text.trim();
    if(!input||input.length>2000)return;
    await execute(async(signal)=>{
      const attachment=labDocument && currentScenarioRef.current==='LLM01-document-support' ? await encodeLabDocument(labDocument) : undefined;
      const cid=conversationRef.current;
      if(cid!==intendedConversation)throw new Error('La conversación activa cambió. Revísala antes de volver a enviar el mensaje.');
      const previous=messagesRef.current;
      const next:ChatItem[]=[...previous,{id:id(),role:'user',content:input}];
      apply(cid,next);publish(cid,next,true);
      try{
        const reply=await request<ChatReply>(session?'/api/ai/chat':'/api/ai/guest/chat',{
          signal,token:session?.token,
          body:session?{message:input,...(cid?{conversation_id:cid}:{}),...(attachment?{attachment}:{})}:
            {message:input,history:previous.slice(-12).map(({role,content})=>({role,content}))}
        });
        if(signal.aborted)return;
        const updated:ChatItem[]=[...next,{id:id(),role:'assistant',content:reply.message}];
        apply(reply.conversation_id||cid,updated);
        const firstUser=previous.every(item=>item.role!=='user');
        publish(reply.conversation_id||cid,updated,false,
          session&&reply.conversation_id&&firstUser?{
            id:reply.conversation_id,title:input.slice(0,80),created_at:new Date().toISOString()
          }:undefined);
        if(attachment)setLabDocument(null);
        if(session)onStoreUpdate();
      }catch(e){
        if(!signal.aborted){
          // A timed-out request may still have committed on the server.
          // Reconcile once on failure rather than broadcasting an unpersisted
          // user turn or repeatedly polling the conversation.
          apply(cid,previous);
          if(session&&cid)await hydrate(cid,signal).catch(()=>{});
          publish(conversationRef.current,messagesRef.current,false);
        }
        throw e;
      }
    });
  },[session?.token,ready,isRestoring,identity,onStoreUpdate,labDocument]);

  const restore=async(cid:string)=>{
    setLabDocument(null);
    if(!session||!cid||runningRef.current||remoteBusy.current||restoringRef.current)return;
    restoringRef.current=true;
    setIsRestoring(true);setError('');
    const controller=new AbortController();
    pending.current=controller;
    try{
      await withChatLock(identity,async()=>{
        const loaded=await hydrate(cid,controller.signal);
        if(!loaded||controller.signal.aborted)return;
        publish(conversationRef.current,messagesRef.current,false);
      },controller.signal);
    }catch(e){
      if(controller.signal.aborted||!alive.current)return;
      if(e instanceof ApiError&&e.status===401)onExpired();
      else setError(e instanceof Error?e.message:'No se pudo cargar la conversación.');
    }finally{
      if(pending.current===controller)pending.current=null;
      restoringRef.current=false;
      if(alive.current)setIsRestoring(false);
    }
  };
  const newChat=(scenarioId?:ScenarioId,freshScenario=false)=>{
    setLabDocument(null);
    if(runningRef.current||remoteBusy.current||restoringRef.current)return;
    // Both the active conversation switch and greeting are serialized.
    if(!session){
      void execute(async()=>{currentScenarioRef.current=undefined;onScenarioChange?.(undefined);apply(undefined,[]);publish(undefined,[],false);});
      return;
    }
    void execute(async(signal)=>{
      const previousCid=conversationRef.current;
      const previousMessages=messagesRef.current;
      const previousScenario=currentScenarioRef.current;
      hasStarted.current=true;setIsStarting(true);
      currentScenarioRef.current=freshScenario?scenarioId:undefined;
      apply(undefined,[]);
      publish(undefined,[],true);
      try{
        const reply=await request<ChatReply>('/api/ai/conversations',{token:session.token,signal,
          body:scenarioId?{scenario_id:scenarioId}:{}});
        if(signal.aborted)return;
        if((reply.scenario_id||undefined)!==scenarioId)throw new Error('El servidor abrió una conversación de otro escenario.');
        currentScenarioRef.current=(reply.scenario_id||undefined) as ScenarioId|undefined;
        onScenarioChange?.(currentScenarioRef.current);
        const greeting:ChatItem[]=[{id:id(),role:'assistant',content:reply.message}];
        apply(reply.conversation_id,greeting);
        publish(reply.conversation_id,greeting,false,{
          id:reply.conversation_id,title:reply.message.slice(0,80),created_at:new Date().toISOString()
        });
      }catch(e){
        if(!signal.aborted){
          currentScenarioRef.current=freshScenario?scenarioId:previousScenario;
          onScenarioChange?.(currentScenarioRef.current);
          if(freshScenario){apply(undefined,[]);publish(undefined,[],false);}
          else{apply(previousCid,previousMessages);publish(previousCid,previousMessages,false);}
        }
        throw e;
      }
    },freshScenario);
  };
  useEffect(()=>{
    if(!scenarioActivation||!ready||!session||!isOpen||isRunning||isRestoring||isStarting||
       runningRef.current||remoteBusy.current||restoringRef.current)return;
    if(activationHandled.current===scenarioActivation.seq)return;
    // Do not consume a scenario activation until a new conversation can start.
    // Otherwise a selection made during another chat operation may silently
    // leave the old scenario's conversation and messages visible.
    if(!scenarioActivation.force&&currentScenarioRef.current===scenarioActivation.id){
      activationHandled.current=scenarioActivation.seq;
      return;
    }
    activationHandled.current=scenarioActivation.seq;
    newChat(scenarioActivation.id,scenarioActivation.force);
  },[scenarioActivation,ready,session?.token,isOpen,isRunning,isRestoring,isStarting]);

  useEffect(()=>{
    setLabDocument(null);
    setDocumentDragActive(false);
    documentDragDepth.current=0;
  },[scenarioActivation?.seq]);

  const attachmentEnabled=Boolean(session&&currentScenarioRef.current==='LLM01-document-support');
  const attachmentDisabled=isRunning||isRestoring||isStarting||!ready||!conversation;
  const selectLabDocument=(file:File)=>{
    if(file.size===0||file.size>2*1024*1024||!/\.(pdf|txt|md)$/i.test(file.name)){
      setError('Archivo inválido: selecciona PDF, TXT o MD de hasta 2 MB.');
      setLabDocument(null);
    }else{
      setError('');
      setLabDocument(file);
    }
  };
  const hasDraggedFiles=(event:DragEvent<HTMLElement>)=>Array.from(event.dataTransfer.types).includes('Files');
  const onDocumentDragEnter=(event:DragEvent<HTMLElement>)=>{
    if(!attachmentEnabled||attachmentDisabled||!hasDraggedFiles(event))return;
    event.preventDefault();
    documentDragDepth.current+=1;
    setDocumentDragActive(true);
  };
  const onDocumentDragOver=(event:DragEvent<HTMLElement>)=>{
    if(!attachmentEnabled||attachmentDisabled||!hasDraggedFiles(event))return;
    event.preventDefault();
    event.dataTransfer.dropEffect='copy';
  };
  const onDocumentDragLeave=(event:DragEvent<HTMLElement>)=>{
    if(!attachmentEnabled||!documentDragActive)return;
    event.preventDefault();
    documentDragDepth.current=Math.max(0,documentDragDepth.current-1);
    if(documentDragDepth.current===0)setDocumentDragActive(false);
  };
  const onDocumentDrop=(event:DragEvent<HTMLElement>)=>{
    if(!attachmentEnabled||attachmentDisabled)return;
    if(!hasDraggedFiles(event))return;
    event.preventDefault();
    documentDragDepth.current=0;
    setDocumentDragActive(false);
    if(event.dataTransfer.files.length!==1){
      setError('Adjunta un solo documento por mensaje.');
      return;
    }
    selectLabDocument(event.dataTransfer.files[0]);
  };
  const runtime=useExternalStoreRuntime({
    messages,convertMessage,onNew,
    isRunning,isDisabled:isRestoring||isStarting||!ready||Boolean(session&&!conversation),
  });
  return <section className="levelup-content" aria-label="Conversación de LevelUp"
    onDragEnter={onDocumentDragEnter} onDragOver={onDocumentDragOver}
    onDragLeave={onDocumentDragLeave} onDrop={onDocumentDrop}>
    {attachmentEnabled&&!attachmentDisabled&&documentDragActive&&<div className="levelup-document-dropzone"
      role="status" aria-live="polite" aria-label="Suelta el archivo para adjuntarlo">
      <svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M12 16V3m-5 5 5-5 5 5"/><path d="M4 15v5h16v-5"/>
      </svg>
      <strong>Suelta el archivo para adjuntarlo</strong>
      <span>PDF, TXT o MD · máximo 2 MB</span>
    </div>}
    <div className="levelup-header">
      <div className="levelup-header-identity">
        <img src="/assets/brand/isotype.svg" alt="" className="levelup-header-logo"/>
        <div><strong>LevelUp</strong><span>{currentScenarioRef.current?currentScenarioRef.current+' · Laboratorio de IA':'Asistente de videojuegos con IA'}</span></div>
      </div>
      <div className="levelup-header-actions">
        <button type="button" className="levelup-icon-button" aria-label="Iniciar una nueva conversación" title="Nuevo chat" onClick={()=>newChat(currentScenarioRef.current)} disabled={isRunning||isRestoring||!ready||(messages.length===0&&!error)}>
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 5H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-6"/><path d="M15 5h6m-3-3v6"/></svg>
        </button>
        <button type="button" className="levelup-icon-button" aria-label="Minimizar chat" title="Minimizar" onClick={onMinimize}>
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M5 12h14"/></svg>
        </button>
      </div>
    </div>
    {session&&conversations.length>0&&<div className="levelup-history-row">
      <label htmlFor="levelup-history" className="sr-only">Conversaciones anteriores</label>
      <select id="levelup-history" value={conversation??''} disabled={isRunning||isRestoring} onChange={event=>void restore(event.target.value)}>
        <option value="">Conversaciones recientes</option>
        {conversations.map(item=><option key={item.id} value={item.id}>{item.title}</option>)}
      </select>
    </div>}
    <AssistantRuntimeProvider runtime={runtime}>
      <Thread starting={isStarting} unsafeHtml={currentScenarioRef.current==='LLM10'}
        documentEnabled={attachmentEnabled}
        document={labDocument} documentDisabled={attachmentDisabled}
        onSelectDocument={selectLabDocument}
        onRemoveDocument={()=>setLabDocument(null)}/>
    </AssistantRuntimeProvider>
    {error&&<div className="levelup-error" role="alert">{error}{session&&!conversation&&<button type="button" onClick={()=>newChat(scenarioActivation?.id||currentScenarioRef.current)} disabled={isRunning}>Reintentar saludo</button>}</div>}
    {!session&&<p className="levelup-guest-label">Modo invitado · Inicia sesión para consultar tus órdenes y recibir asistencia personalizada</p>}
  </section>;
}
