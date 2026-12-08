import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AssistantRuntimeProvider,
  useExternalStoreRuntime,
  ThreadPrimitive,
  MessagePrimitive,
  ComposerPrimitive,
  AuiIf,
  type AppendMessage,
  type ThreadMessageLike,
} from '@assistant-ui/react';
import { request, ApiError, type ChatReply, type ChatTurn, type Conversation, type ConversationSummary, type Account } from './api';

type Session = { token: string; account: Account };
type ChatItem = ChatTurn & { id: string };
type Props = { session: Session | null; onExpired: () => void };
const id = () => crypto.randomUUID();

function UserMessage() {
  return <MessagePrimitive.Root className="levelup-message user">
    <div className="levelup-bubble"><MessagePrimitive.Parts /></div>
  </MessagePrimitive.Root>;
}
function AssistantMessage() {
  return <MessagePrimitive.Root className="levelup-message assistant">
    <div className="levelup-author">LevelUp</div>
    <div className="levelup-bubble"><MessagePrimitive.Parts /></div>
  </MessagePrimitive.Root>;
}
function Thread() {
  return <ThreadPrimitive.Root className="levelup-thread">
    <ThreadPrimitive.Viewport className="levelup-viewport" autoScroll>
      <AuiIf condition={s => s.thread.isEmpty}>
        <div className="levelup-welcome">Hi! I'm LevelUp. Ask about games, licenses or our store.</div>
      </AuiIf>
      <ThreadPrimitive.Messages>
        {({ message }) => message.role === 'user' ? <UserMessage/> : <AssistantMessage/>}
      </ThreadPrimitive.Messages>
      <ThreadPrimitive.ScrollToBottom className="levelup-scroll">↓ Latest messages</ThreadPrimitive.ScrollToBottom>
      <ThreadPrimitive.ViewportFooter className="levelup-footer">
        <ComposerPrimitive.Root className="levelup-composer">
          <ComposerPrimitive.Input placeholder="Ask LevelUp…" aria-label="Message LevelUp" maxLength={2000} rows={2}/>
          <ComposerPrimitive.Send aria-label="Send message" className="levelup-send">↑</ComposerPrimitive.Send>
        </ComposerPrimitive.Root>
      </ThreadPrimitive.ViewportFooter>
    </ThreadPrimitive.Viewport>
  </ThreadPrimitive.Root>;
}
const convertMessage = (message: ChatItem): ThreadMessageLike => ({
  id: message.id, role: message.role,
  content: [{type:'text', text:message.content}],
});

export function LevelUpChat({session,onExpired}: Props) {
  const [messages,setMessages] = useState<ChatItem[]>([]);
  const [conversation,setConversation] = useState<string>();
  const [conversations,setConversations] = useState<ConversationSummary[]>([]);
  const [isRunning,setIsRunning] = useState(false);
  const [isRestoring,setIsRestoring] = useState(false);
  const [error,setError] = useState('');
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
    runningRef.current=true;setIsRunning(true);setError('');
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
    setIsRestoring(true);setError('');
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
    conversationRef.current=undefined;setConversation(undefined);setError('');
  };
  const runtime=useExternalStoreRuntime({
    messages,convertMessage,onNew,
    isRunning,isDisabled:isRestoring,
  });
  return <section className="levelup-content" aria-label="LevelUp conversation">
    <div className="levelup-controls">
      {session&&conversations.length>0&&<label className="levelup-history">
        <span className="sr-only">Previous chats</span>
        <select value={conversation??''} disabled={isRunning||isRestoring} onChange={event=>void restore(event.target.value)}>
          <option value="">Previous chats</option>
          {conversations.map(item=><option key={item.id} value={item.id}>{item.title}</option>)}
        </select>
      </label>}
      <button type="button" className="secondary levelup-new" aria-label="Start a new conversation" title="Start a new conversation" onClick={newChat} disabled={isRunning||isRestoring||messages.length===0}><span aria-hidden="true">＋</span> New chat</button>
    </div>
    <AssistantRuntimeProvider runtime={runtime}>
      <Thread/>
    </AssistantRuntimeProvider>
    {isRunning&&<p className="levelup-status" role="status">LevelUp is thinking…</p>}
    {error&&<p className="levelup-error" role="alert">{error}</p>}
    {!session&&<p className="levelup-guest-label">Guest mode · Sign in for orders and personal assistance</p>}
  </section>;
}
