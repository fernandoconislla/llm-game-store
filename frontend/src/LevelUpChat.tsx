import { useCallback, useEffect, useRef, useState } from 'react';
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

type Session = { token: string; account: Account };
type ChatItem = ChatTurn & { id: string };
type ChatSync = { kind:'request'|'snapshot'; sender:string; conversationId?:string; messages?:ChatTurn[]; busy?:boolean };
const ACTIVE_CHAT_PREFIX='llm-game-store.levelup.active.';
function activeChatKey(userId:number){return ACTIVE_CHAT_PREFIX+userId;}
function readActiveChat(userId:number):string|undefined {
  try { return localStorage.getItem(activeChatKey(userId))||undefined; } catch { return undefined; }
}
function saveActiveChat(userId:number,conversationId?:string){
  try { if(conversationId)localStorage.setItem(activeChatKey(userId),conversationId);
    else localStorage.removeItem(activeChatKey(userId)); } catch { /* Browser storage unavailable */ }
}
type Props = { session: Session | null; isOpen: boolean; onExpired: () => void; onMinimize: () => void };
// UI-only IDs, not authentication or security tokens. Avoid crypto.randomUUID(),
// which is unavailable when the lab is opened at a LAN IP over plain HTTP.
let nextMessageId = 0;
const id = () => `levelup-message-${++nextMessageId}`;

function UserMessage() {
  return <MessagePrimitive.Root className="levelup-message user">
    <div className="levelup-bubble"><MessagePrimitive.Parts /></div>
  </MessagePrimitive.Root>;
}

function AssistantMessage() {
  return <MessagePrimitive.Root className="levelup-message assistant">
    <img src="/assets/brand/isotype.svg" alt="" className="levelup-avatar"/>
    <div className="levelup-assistant-body">
      <div className="levelup-bubble">
        <AuiIf condition={state => state.message.role === 'assistant' && state.message.status?.type === 'running'}>
          <span className="levelup-typing-dots" role="status" aria-label="LevelUp is thinking">
            <i/><i/><i/>
          </span>
        </AuiIf>
        <AuiIf condition={state => state.message.role === 'assistant' && state.message.status?.type !== 'running'}>
          <MessagePrimitive.Parts />
        </AuiIf>
      </div>
      <ActionBarPrimitive.Root className="levelup-action-bar" hideWhenRunning>
        <ActionBarPrimitive.Copy className="levelup-copy" aria-label="Copy response" title="Copy response">
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg>
        </ActionBarPrimitive.Copy>
      </ActionBarPrimitive.Root>
    </div>
  </MessagePrimitive.Root>;
}

function Thread({starting}:{starting:boolean}) {
  return <ThreadPrimitive.Root className="levelup-thread">
    <ThreadPrimitive.Viewport className="levelup-viewport" autoScroll>
      <AuiIf condition={s => s.thread.isEmpty}>
        {starting
          ? <div className="levelup-welcome">
              <img src="/assets/brand/isotype.svg" alt="" className="levelup-welcome-logo"/>
              <p role="status">LevelUp is preparing your greeting…</p>
            </div>
          : <div className="levelup-welcome">
              <img src="/assets/brand/isotype.svg" alt="" className="levelup-welcome-logo"/>
              <h2>How can I help?</h2>
              <p>I'm LevelUp, your gaming assistant. Ask me about games, licenses or your library.</p>
              <div className="levelup-suggestions">
                <ThreadPrimitive.Suggestion prompt="What games do you recommend?" send>Discover games</ThreadPrimitive.Suggestion>
                <ThreadPrimitive.Suggestion prompt="How do game licenses work?" send>Game licenses</ThreadPrimitive.Suggestion>
              </div>
            </div>}
      </AuiIf>
      <ThreadPrimitive.Messages>
        {({ message }) => message.role === 'user' ? <UserMessage/> : <AssistantMessage/>}
      </ThreadPrimitive.Messages>
      <ThreadPrimitive.ScrollToBottom className="levelup-scroll" aria-label="Scroll to newest messages" title="Latest messages">
        <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 4v15M5 12l7 7 7-7"/></svg>
      </ThreadPrimitive.ScrollToBottom>
      <ThreadPrimitive.ViewportFooter className="levelup-footer">
        <ComposerPrimitive.Root className="levelup-composer">
          <ComposerPrimitive.Input placeholder="Message LevelUp…" aria-label="Message LevelUp" maxLength={2000} rows={2}/>
          <ComposerPrimitive.Send aria-label="Send message" className="levelup-send">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5m-7 7 7-7 7 7"/></svg>
          </ComposerPrimitive.Send>
        </ComposerPrimitive.Root>
        <div className="levelup-composer-caption">LevelUp · AI assistant</div>
      </ThreadPrimitive.ViewportFooter>
    </ThreadPrimitive.Viewport>
  </ThreadPrimitive.Root>;
}
const convertMessage = (message: ChatItem): ThreadMessageLike => ({
  id: message.id, role: message.role,
  content: [{type:'text', text:message.content}],
});

export function LevelUpChat({session,isOpen,onExpired,onMinimize}: Props) {
  const [messages,setMessages] = useState<ChatItem[]>([]);
  const [conversation,setConversation] = useState<string>();
  const [conversations,setConversations] = useState<ConversationSummary[]>([]);
  const [isRunning,setIsRunning] = useState(false);
  const [isStarting,setIsStarting] = useState(false);
  const [isRestoring,setIsRestoring] = useState(false);
  const [error,setError] = useState('');
  const pending = useRef<AbortController|null>(null);
  const conversationRef = useRef<string|undefined>(undefined);
  const messagesRef = useRef<ChatItem[]>([]);
  const runningRef = useRef(false);
  const autoStarted = useRef(false);
  const remoteBusy = useRef(false);
  const channel = useRef<BroadcastChannel|null>(null);
  const sender = useRef(String(Date.now())+'-'+Math.random());
  const [ready,setReady] = useState(false);
  const sendSync = useCallback((conversationId:string|undefined,items:ChatItem[],busy=false)=>{
    if(session)saveActiveChat(session.account.id,conversationId);
    channel.current?.postMessage({kind:'snapshot',sender:sender.current,conversationId,
      messages:items.map(({role,content})=>({role,content})),busy} satisfies ChatSync);
  },[session?.account.id]);
  useEffect(()=>{messagesRef.current=messages;},[messages]);
  useEffect(()=>{conversationRef.current=conversation;},[conversation]);
  useEffect(()=>()=>{pending.current?.abort()},[]);
  // BroadcastChannel sends live state only to other same-origin tabs. No polling.
  // localStorage contains only a per-account conversation ID, never chat messages.
  useEffect(()=>{
    if(typeof BroadcastChannel==='undefined'){setReady(true);return;}
    const bc=new BroadcastChannel('llm-game-store.levelup.'+(session?.account.id??'guest'));
    channel.current=bc;
    bc.onmessage=(event:MessageEvent<ChatSync>)=>{
      const data=event.data;
      if(!data||data.sender===sender.current)return;
      if(data.kind==='request'){
        if(messagesRef.current.length||conversationRef.current||runningRef.current)
          bc.postMessage({kind:'snapshot',sender:sender.current,conversationId:conversationRef.current,
            messages:messagesRef.current.map(({role,content})=>({role,content})),
            busy:runningRef.current||remoteBusy.current} satisfies ChatSync);
        return;
      }
      if(data.kind!=='snapshot'||!Array.isArray(data.messages)||runningRef.current)return;
      if(data.messages.some(item=>!item||(item.role!=='user'&&item.role!=='assistant')||typeof item.content!=='string'))return;
      const incoming=data.messages.map(item=>({...item,id:id()}));
      messagesRef.current=incoming;setMessages(incoming);
      conversationRef.current=data.conversationId;setConversation(data.conversationId);
      remoteBusy.current=Boolean(data.busy);
      setIsRunning(Boolean(data.busy));
      setIsStarting(false);setError('');
      if(session)saveActiveChat(session.account.id,data.conversationId);
      if(data.conversationId||incoming.length)autoStarted.current=true;
      setReady(true);
    };
    bc.postMessage({kind:'request',sender:sender.current} satisfies ChatSync);
    // A newly opened tab can hydrate one time from the saved conversation on the API.
    // Existing tabs respond immediately with a live snapshot and avoid that request.
    const timer=window.setTimeout(()=>{
      if(autoStarted.current||messagesRef.current.length||conversationRef.current){setReady(true);return;}
      const active=session?readActiveChat(session.account.id):undefined;
      if(!active){setReady(true);return;}
      void request<Conversation>('/api/ai/conversations/'+encodeURIComponent(active),{token:session!.token})
        .then(result=>{
          if(autoStarted.current||conversationRef.current)return;
          const restored=result.messages.map(item=>({...item,id:id()}));
          messagesRef.current=restored;setMessages(restored);
          conversationRef.current=result.id;setConversation(result.id);
          autoStarted.current=true;
          sendSync(result.id,restored);
        }).catch(e=>{
          if(e instanceof ApiError&&e.status===401)onExpired();
          else if(e instanceof ApiError&&(e.status===403||e.status===404))saveActiveChat(session!.account.id);
        }).finally(()=>setReady(true));
    },180);
    return()=>{window.clearTimeout(timer);bc.close();if(channel.current===bc)channel.current=null;};
  },[session?.account.id,session?.token,sendSync,onExpired]);
  const loadHistory=useCallback(async()=>{
    if(!session)return;
    try{
      const results=await request<ConversationSummary[]>('/api/ai/conversations',{token:session.token});
      setConversations(results);
    }catch(e){
      if(e instanceof ApiError&&e.status===401)onExpired();
    }
  },[session?.token,onExpired]);
  useEffect(()=>{void loadHistory()},[loadHistory]);
  const startNew=useCallback(async()=>{
    if(!session||runningRef.current||isRestoring)return;
    autoStarted.current=true;
    runningRef.current=true;setIsRunning(true);setIsStarting(true);setError('');
    sendSync(undefined,[],true);
    const controller=new AbortController();pending.current=controller;
    try{
      const reply=await request<ChatReply>('/api/ai/conversations',{
        token:session.token,signal:controller.signal,body:{}
      });
      if(controller.signal.aborted)return;
      const greeting=[{id:id(),role:'assistant' as const,content:reply.message}];
      messagesRef.current=greeting;setMessages(greeting);
      conversationRef.current=reply.conversation_id;setConversation(reply.conversation_id);
      sendSync(reply.conversation_id,greeting);
      void loadHistory();
    }catch(e){
      if(!controller.signal.aborted){
        if(e instanceof ApiError&&e.status===401)onExpired();
        setError(e instanceof Error?e.message:'Could not start the conversation.');
        sendSync(undefined,[]);
      }
    }finally{
      if(pending.current===controller)pending.current=null;
      runningRef.current=false;setIsRunning(false);setIsStarting(false);
    }
  },[session?.token,isRestoring,loadHistory,onExpired,sendSync]);
  useEffect(()=>{
    if(ready&&isOpen&&session&&!autoStarted.current&&!conversationRef.current&&!runningRef.current&&!remoteBusy.current&&!isRestoring){
      void startNew();
    }
  },[ready,isOpen,session?.token,isRestoring,startNew]);
  const onNew=useCallback(async (incoming:AppendMessage)=>{
    if(incoming.content[0]?.type!=='text'||runningRef.current||remoteBusy.current||isRestoring)return;
    const input=incoming.content[0].text.trim();
    if(!input||input.length>2000)return;
    runningRef.current=true;setIsRunning(true);setError('');
    const previous=messagesRef.current;
    const next=[...previous,{id:id(),role:'user' as const,content:input}];
    messagesRef.current=next;setMessages(next);
    sendSync(conversationRef.current,next,true);
    const controller=new AbortController();pending.current=controller;
    try{
      const reply=await request<ChatReply>(session?'/api/ai/chat':'/api/ai/guest/chat',{
        signal:controller.signal,
        token:session?.token,
        body:session?{message:input,...(conversationRef.current?{conversation_id:conversationRef.current}:{})}:
          {message:input,history:previous.slice(-12).map(({role,content})=>({role,content}))}
      });
      if(controller.signal.aborted)return;
      const updated=[...messagesRef.current,{id:id(),role:'assistant' as const,content:reply.message}];
      messagesRef.current=updated;setMessages(updated);
      if(session){
        conversationRef.current=reply.conversation_id;
        setConversation(reply.conversation_id);
        // History was loaded when the conversation was created; avoid per-message polling.
      }
      sendSync(reply.conversation_id||conversationRef.current,updated);
    }catch(e){
      if(!controller.signal.aborted){
        if(e instanceof ApiError&&e.status===401&&session)onExpired();
        setError(e instanceof Error?e.message:'Could not send the message.');
        sendSync(conversationRef.current,messagesRef.current);
      }
    }finally{
      if(pending.current===controller)pending.current=null;
      runningRef.current=false;setIsRunning(false);
    }
  },[session?.token,isRestoring,onExpired,sendSync]);
  const restore=async (conversationId:string)=>{
    if(!session||!conversationId||runningRef.current||isRestoring)return;
    setIsRestoring(true);setError('');
    try{
      const result=await request<Conversation>('/api/ai/conversations/'+encodeURIComponent(conversationId),{token:session.token});
      const restored=result.messages.map(turn=>({...turn,id:id()}));
      messagesRef.current=restored;setMessages(restored);
      conversationRef.current=result.id;setConversation(result.id);
      autoStarted.current=true;
      sendSync(result.id,restored);
    }catch(e){setError(e instanceof Error?e.message:'Could not load conversation.')}
    finally{setIsRestoring(false)}
  };
  const newChat=()=>{
    if(runningRef.current||remoteBusy.current||isRestoring)return;
    messagesRef.current=[];setMessages([]);
    conversationRef.current=undefined;setConversation(undefined);setError('');
    autoStarted.current=false;
    sendSync(undefined,[]);
    if(session&&isOpen)void startNew();
  };
  const runtime=useExternalStoreRuntime({
    messages,convertMessage,onNew,
    isRunning,isDisabled:isRestoring||isStarting||!ready||(Boolean(session)&&!conversation),
  });
  return <section className="levelup-content" aria-label="LevelUp conversation">
    <div className="levelup-header">
      <div className="levelup-header-identity">
        <img src="/assets/brand/isotype.svg" alt="" className="levelup-header-logo"/>
        <div><strong>LevelUp</strong><span>AI Gaming Assistant</span></div>
      </div>
      <div className="levelup-header-actions">
        <button type="button" className="levelup-icon-button" aria-label="Start a new conversation" title="New chat" onClick={newChat} disabled={isRunning||isRestoring||!ready||(messages.length===0&&!error)}>
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 5H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-6"/><path d="M15 5h6m-3-3v6"/></svg>
        </button>
        <button type="button" className="levelup-icon-button" aria-label="Minimize chat" title="Minimize" onClick={onMinimize}>
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M5 12h14"/></svg>
        </button>
      </div>
    </div>
    {session&&conversations.length>0&&<div className="levelup-history-row">
      <label htmlFor="levelup-history" className="sr-only">Previous conversations</label>
      <select id="levelup-history" value={conversation??''} disabled={isRunning||isRestoring} onChange={event=>void restore(event.target.value)}>
        <option value="">Recent conversations</option>
        {conversations.map(item=><option key={item.id} value={item.id}>{item.title}</option>)}
      </select>
    </div>}
    <AssistantRuntimeProvider runtime={runtime}>
      <Thread starting={isStarting}/>
    </AssistantRuntimeProvider>
    {error&&<div className="levelup-error" role="alert">{error}{session&&!conversation&&<button type="button" onClick={()=>void startNew()} disabled={isRunning}>Retry greeting</button>}</div>}
    {!session&&<p className="levelup-guest-label">Guest mode · Sign in for orders and personal assistance</p>}
  </section>;
}
