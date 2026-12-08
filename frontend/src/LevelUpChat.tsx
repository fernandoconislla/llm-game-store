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
import { request, ApiError, type ChatReply, type ChatTurn, type Conversation, type ConversationSummary, type Account, type OllamaExchange } from './api';

type Session = { token: string; account: Account };
type ChatItem = ChatTurn & { id: string };
type Props = { session: Session | null; onExpired: () => void; onMinimize: () => void };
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

function Thread() {
  return <ThreadPrimitive.Root className="levelup-thread">
    <ThreadPrimitive.Viewport className="levelup-viewport" autoScroll>
      <AuiIf condition={s => s.thread.isEmpty}>
        <div className="levelup-welcome">
          <img src="/assets/brand/isotype.svg" alt="" className="levelup-welcome-logo"/>
          <h2>How can I help?</h2>
          <p>I'm LevelUp, your gaming assistant. Ask me about games, licenses or your library.</p>
          <div className="levelup-suggestions">
            <ThreadPrimitive.Suggestion prompt="What games do you recommend?" send>Discover games</ThreadPrimitive.Suggestion>
            <ThreadPrimitive.Suggestion prompt="How do game licenses work?" send>Game licenses</ThreadPrimitive.Suggestion>
          </div>
        </div>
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

export function LevelUpChat({session,onExpired,onMinimize}: Props) {
  const [messages,setMessages] = useState<ChatItem[]>([]);
  const [conversation,setConversation] = useState<string>();
  const [conversations,setConversations] = useState<ConversationSummary[]>([]);
  const [isRunning,setIsRunning] = useState(false);
  const [isRestoring,setIsRestoring] = useState(false);
  const [error,setError] = useState('');
  const [trace,setTrace] = useState<OllamaExchange[]|null>(null);
  const pending = useRef<AbortController|null>(null);
  const conversationRef = useRef<string|undefined>(undefined);
  const messagesRef = useRef<ChatItem[]>([]);
  const runningRef = useRef(false);
  useEffect(()=>{messagesRef.current=messages;},[messages]);
  useEffect(()=>{conversationRef.current=conversation;},[conversation]);
  useEffect(()=>()=>{pending.current?.abort()},[]);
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
  const onNew=useCallback(async (incoming:AppendMessage)=>{
    if(incoming.content[0]?.type!=='text'||runningRef.current||isRestoring)return;
    const input=incoming.content[0].text.trim();
    if(!input||input.length>2000)return;
    runningRef.current=true;setIsRunning(true);setError('');setTrace(null);
    const previous=messagesRef.current;
    const next=[...previous,{id:id(),role:'user' as const,content:input}];
    messagesRef.current=next;setMessages(next);
    const controller=new AbortController();pending.current=controller;
    try{
      const reply=await request<ChatReply>(session?'/api/ai/chat':'/api/ai/guest/chat',{
        signal:controller.signal,
        token:session?.token,
        body:session?{message:input,...(conversationRef.current?{conversation_id:conversationRef.current}:{})}:
          {message:input,history:previous.slice(-12).map(({role,content})=>({role,content}))}
      });
      if(controller.signal.aborted)return;
      setTrace(reply.llm_trace ?? null);
      const updated=[...next,{id:id(),role:'assistant' as const,content:reply.message}];
      messagesRef.current=updated;setMessages(updated);
      if(session){
        conversationRef.current=reply.conversation_id;
        setConversation(reply.conversation_id);
        void loadHistory();
      }
    }catch(e){
      if(!controller.signal.aborted){
        if(e instanceof ApiError&&e.status===401&&session)onExpired();
        setError(e instanceof Error?e.message:'Could not send the message.');
      }
    }finally{
      if(pending.current===controller)pending.current=null;
      runningRef.current=false;setIsRunning(false);
    }
  },[session?.token,isRestoring,loadHistory,onExpired]);
  const restore=async (conversationId:string)=>{
    if(!session||!conversationId||runningRef.current||isRestoring)return;
    setIsRestoring(true);setError('');setTrace(null);
    try{
      const result=await request<Conversation>('/api/ai/conversations/'+encodeURIComponent(conversationId),{token:session.token});
      const restored=result.messages.map(turn=>({...turn,id:id()}));
      messagesRef.current=restored;setMessages(restored);
      conversationRef.current=result.id;setConversation(result.id);
    }catch(e){setError(e instanceof Error?e.message:'Could not load conversation.')}
    finally{setIsRestoring(false)}
  };
  const newChat=()=>{
    if(runningRef.current)return;
    messagesRef.current=[];setMessages([]);
    conversationRef.current=undefined;setConversation(undefined);setError('');setTrace(null);
  };
  const runtime=useExternalStoreRuntime({
    messages,convertMessage,onNew,
    isRunning,isDisabled:isRestoring,
  });
  return <section className="levelup-content" aria-label="LevelUp conversation">
    <div className="levelup-header">
      <div className="levelup-header-identity">
        <img src="/assets/brand/isotype.svg" alt="" className="levelup-header-logo"/>
        <div><strong>LevelUp</strong><span>AI Gaming Assistant</span></div>
      </div>
      <div className="levelup-header-actions">
        <button type="button" className="levelup-icon-button" aria-label="Start a new conversation" title="New chat" onClick={newChat} disabled={isRunning||isRestoring||messages.length===0}>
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
      <Thread/>
    </AssistantRuntimeProvider>
    {session&&<details className="levelup-http-trace">
      <summary>Ollama HTTP Trace{trace!==null?' · '+trace.length+' exchange'+(trace.length===1?'':'s'):''}</summary>
      <p>Temporary diagnostics for the last message. Displays the exact request/response JSON, including system prompt, tools, and model output. These data may contain private information and are not saved in chat history.</p>
      {trace===null?<p>Capture not enabled or no message sent yet. Set LEVELUP_HTTP_TRACE_ENABLED=true in Kali's .env and recreate the API container to enable it.</p>:trace.length===0?<p>No Ollama request was needed for this message.</p>:trace.map((exchange,index)=><div className="levelup-trace-exchange" key={index}>
        <strong>Round {index+1} · {exchange.method} {exchange.path} · HTTP {exchange.status}</strong>
        <details open={index===0}><summary>Request · system prompt, conversation, tools</summary><pre>{JSON.stringify(exchange.request,null,2)}</pre></details>
        <details open={index===0}><summary>Response · model output and tool_calls</summary><pre>{JSON.stringify(exchange.response,null,2)}</pre></details>
      </div>)}
    </details>}
    {error&&<p className="levelup-error" role="alert">{error}</p>}
    {!session&&<p className="levelup-guest-label">Guest mode · Sign in for orders and personal assistance</p>}
  </section>;
}
