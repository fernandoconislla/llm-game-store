import { StrictMode, useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { request, coverUrl, day, price, ApiError, type Account, type AccountProfile, type ChatReply, type ChatTurn, type Conversation, type ConversationSummary, type Game, type GameDetail, type IssuedLicense, type LibraryItem, type Order, type RefundState } from './api';
import './styles.css';

type Session={token:string; account:Account};
type AuthRequired=()=>void;
function message(error:unknown) { return error instanceof Error ? error.message : 'Something went wrong. Please try again.'; }
function Cover({game}:{game:{image:string;title:string}}) {
  const [failed,setFailed]=useState(false);
  const src=coverUrl(game.image);
  return <div className="cover">{src&&!failed?<img src={src} alt={game.title+' cover'} loading="lazy" onError={()=>setFailed(true)}/>:<div className="cover-fallback"><img src="/assets/brand/isotype.svg" alt=""/><span>{game.title}</span></div>}</div>;
}
function ErrorNotice({error,retry}:{error:string;retry?:()=>void}) {
  return <div role="alert" className="notice error">{error}{retry&&<button className="secondary" onClick={retry}>Retry</button>}</div>;
}
function useResource<T>(path:string,token:string|undefined,revision:number,onExpired:AuthRequired) {
  const [data,setData]=useState<T|null>(null);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState('');
  const [retry,setRetry]=useState(0);
  useEffect(()=>{
    const c=new AbortController();
    setData(null);setLoading(true);setError('');
    request<T>(path,{token,signal:c.signal})
      .then(v=>{if(!c.signal.aborted)setData(v)})
      .catch(e=>{if(!c.signal.aborted){if(token&&e instanceof ApiError&&e.status===401)onExpired();else setError(message(e));}})
      .finally(()=>{if(!c.signal.aborted)setLoading(false)});
    return()=>c.abort();
  },[path,token,retry,revision,onExpired]);
  return {data,loading,error,retry:()=>setRetry(v=>v+1)};
}
function Resource<T>({resource,children,label}:{resource:ReturnType<typeof useResource<T>>;children:(data:T)=>ReactNode;label:string}) {
  if(resource.loading)return <p role="status">Loading {label}…</p>;
  if(resource.error)return <ErrorNotice error={resource.error} retry={resource.retry}/>;
  return resource.data===null?null:children(resource.data);
}
function Store({session,revision,onExpired}:{session:Session|null;revision:number;onExpired:AuthRequired}) {
  const [query,setQuery]=useState('');
  const [settledQuery,setSettledQuery]=useState('');
  useEffect(()=>{const t=setTimeout(()=>setSettledQuery(query.trim()),180);return()=>clearTimeout(t)},[query]);
  const resource=useResource<Game[]>('/api/games'+(settledQuery?'?q='+encodeURIComponent(settledQuery):''),session?.token,revision,onExpired);
  return <>
    <section className="intro"><span className="eyebrow">THE GAME COLLECTION</span><h1>Discover your next game.</h1><p>Explore digital games and find your next adventure.</p></section>
    <section aria-labelledby="catalog-title"><div className="catalog-heading">
      <div><h2 id="catalog-title">All games</h2><span role="status">{resource.loading?'Loading catalog…':resource.error?'Catalog unavailable':(resource.data?.length??0)+' games'}</span></div>
      <label className="search"><svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/></svg><input aria-label="Search games" placeholder="Search games…" maxLength={80} value={query} onChange={e=>setQuery(e.target.value)}/></label>
    </div>
    {resource.error?<ErrorNotice error={resource.error} retry={resource.retry}/>:resource.loading?<div className="game-grid" aria-hidden="true">{Array.from({length:5},(_,i)=><div className="skeleton" key={i}/>)}</div>:!resource.data?.length?<p className="notice">No games found.</p>:<div className="game-grid">{resource.data.map(game=><article className="game-card" key={game.id}><a href={'#/games/'+game.id} aria-label={'View '+game.title}><Cover game={game}/><div className="card-body"><h3>{game.title}</h3><div className="card-bottom"><span className="price">{price(game.price)}</span><span>{game.purchased?'Purchased':'View details →'}</span></div></div></a></article>)}</div>}
    </section>
  </>;
}
function Detail({id,session,revision,onExpired,onLogin,onPurchase}:{id:string;session:Session|null;revision:number;onExpired:AuthRequired;onLogin:()=>void;onPurchase:()=>void}) {
  const resource=useResource<GameDetail>('/api/games/'+id,session?.token,revision,onExpired);
  const [pending,setPending]=useState('');
  const [confirm,setConfirm]=useState('');
  const [order,setOrder]=useState<Order|null>(null);
  const [error,setError]=useState('');
  const controller=useRef<AbortController|null>(null);
  useEffect(()=>()=>controller.current?.abort(),[]);
  async function purchase(platform:string) {
    if(!session||pending)return;
    const c=new AbortController();controller.current=c;
    setPending(platform);setError('');
    try {
      const result=await request<Order>('/api/orders',{token:session.token,signal:c.signal,body:{items:[{game_id:Number(id),platform,quantity:1}]}});
      if(c.signal.aborted)return;
      setOrder(result);setConfirm('');onPurchase();
    } catch(e) {
      if(!c.signal.aborted){if(e instanceof ApiError&&e.status===401)onExpired();else setError(message(e));}
    } finally { if(!c.signal.aborted)setPending(''); }
  }
  return <><a className="back" href="#/">← Back to store</a><Resource resource={resource} label="game">{game=><section className="detail">
    <Cover key={game.id} game={game}/><div><span className="eyebrow">GAME DETAILS</span><h1>{game.title}</h1><p>{game.description}</p><h2>Available platforms</h2>
    <div className="offers">{game.offers.map(o=><div className="offer" key={o.platform}><strong>{o.platform}</strong><span>{o.available>0?'In stock':'Out of stock'}</span><strong className="price">{price(o.price)}</strong>
      {!game.purchased&&!order&&o.available>0&&(confirm===o.platform?<div className="actions"><button disabled={!!pending} onClick={()=>void purchase(o.platform)}>{pending?'Placing order…':'Confirm demo purchase'}</button><button className="secondary" disabled={!!pending} onClick={()=>setConfirm('')}>Cancel</button></div>:<button disabled={!!pending} onClick={()=>session?setConfirm(o.platform):onLogin()}>{session?'Buy (demo)':'Sign in to buy'}</button>)}
    </div>)}</div>
    {order?<p className="notice" role="status">Order #{order.id} placed. <a href="#/orders">View your order →</a></p>:game.purchased?<p className="notice">Purchased. <a href="#/library">View your library →</a></p>:<p>Demo purchases only. No actual payment required.</p>}
    {error&&<ErrorNotice error={error}/>}
  </div></section>}</Resource></>;
}
function SignIn({onSuccess}:{onSuccess:(session:Session)=>void}) {
  const [email,setEmail]=useState('');
  const [password,setPassword]=useState('');
  const [pending,setPending]=useState(false);
  const [error,setError]=useState('');
  useEffect(()=>()=>{controller.current?.abort()},[]);
  const controller=useRef<AbortController|null>(null);
  async function submit(event:FormEvent, demo?:string) {
    event.preventDefault();
    if(pending)return;
    const c=new AbortController();controller.current=c;
    setPending(true);setError('');
    try {
      const {token}=await request<{token:string}>('/api/auth/login',{signal:c.signal,body:{email:demo??email,password:demo?'LLMGameStoreDemo!':password}});
      const account=await request<Account>('/api/me',{token,signal:c.signal});
      if(!c.signal.aborted)onSuccess({token,account:{id:account.id,name:account.name,email:account.email}});
    } catch(e) { if(!c.signal.aborted)setError(message(e)); }
    finally { if(!c.signal.aborted)setPending(false); }
  }
  return <section className="auth-panel"><span className="eyebrow">YOUR ACCOUNT</span><h1>Sign in</h1><p>Access your orders, game library and LevelUp.</p>
    <form className="field-stack" onSubmit={e=>void submit(e)}>
      <label>Email<input type="email" autoComplete="username" required maxLength={254} value={email} onChange={e=>setEmail(e.target.value)}/></label>
      <label>Password<input type="password" autoComplete="current-password" required maxLength={128} value={password} onChange={e=>setPassword(e.target.value)}/></label>
      <button disabled={pending}>{pending?'Signing in…':'Sign in'}</button>
    </form>
    {error&&<ErrorNotice error={error}/>}
    <div className="demo-accounts"><h2>Try a demo account</h2><p>These accounts contain fictional store data.</p><div className="actions"><button className="secondary" disabled={pending} onClick={e=>void submit(e,'alice@llm-game-store.test')}>Continue as Alice</button><button className="secondary" disabled={pending} onClick={e=>void submit(e,'bob@llm-game-store.test')}>Continue as Bob</button></div></div>
  </section>;
}
function LicenseReveal({session,order,game,initialReveal,onExpired}:{session:Session;order:number;game:number;initialReveal:string|null;onExpired:AuthRequired}) {
  const [keys,setKeys]=useState<IssuedLicense[]>();
  const [firstReveal,setFirstReveal]=useState(initialReveal);
  const [confirmReveal,setConfirmReveal]=useState(false);
  const [waiting,setWaiting]=useState(false);
  const [error,setError]=useState('');
  const active=useRef<AbortController|null>(null);
  useEffect(()=>()=>{active.current?.abort()},[]);
  async function toggle(confirmed=false) {
    if(keys){setKeys(undefined);return;}
    if(!firstReveal&&!confirmed){setConfirmReveal(true);return;}
    if(active.current)return;
    const controller=new AbortController();
    active.current=controller;
    setWaiting(true);
    setError('');
    try {
      const result=await request<IssuedLicense[]>(`/api/orders/${order}/licenses/${game}`,{token:session.token,signal:controller.signal,...(firstReveal?{}:{body:{}})});
      if(!controller.signal.aborted){setKeys(result);setFirstReveal(result[0].first_revealed_at);setConfirmReveal(false);}
    } catch(e) {
      if(!controller.signal.aborted){if(e instanceof ApiError&&e.status===401)onExpired();else setError(message(e));}
    } finally {
      active.current=null;
      if(!controller.signal.aborted)setWaiting(false);
    }
  }
  return <div className="license-reveal">
    {firstReveal&&<p>Revealed on {day(firstReveal)}</p>}
    {confirmReveal?<><p>This key cannot qualify for an automatic refund once revealed.</p><div className="actions">
      <button type="button" disabled={waiting} onClick={()=>void toggle(true)}>{waiting?'Revealing…':'Confirm reveal'}</button>
      <button type="button" className="secondary" disabled={waiting} onClick={()=>setConfirmReveal(false)}>Cancel</button>
    </div></>:<button type="button" className="secondary" disabled={waiting} aria-expanded={!!keys} onClick={()=>void toggle()}>{waiting?'Loading key…':keys?'Hide license key':firstReveal?'Show license key':'Reveal license key'}</button>}
    {keys&&<ul aria-label="Activation keys">{keys.map((item,i)=><li key={i}><span>{item.platform}: </span><code>{item.license_key}</code></li>)}</ul>}
    {error&&<ErrorNotice error={error}/>}
  </div>;
}
function RefundControls({session,order,onExpired,onRefund}:{session:Session;order:Order;onExpired:AuthRequired;onRefund:()=>void}) {
  const [result,setResult]=useState<RefundState>();
  const [pending,setPending]=useState(false);
  const [error,setError]=useState('');
  const requestRef=useRef<AbortController|null>(null);
  useEffect(()=>()=>{requestRef.current?.abort()},[]);
  async function run(confirm=false) {
    if(requestRef.current)return;
    const controller=new AbortController();
    requestRef.current=controller;setPending(true);setError('');
    try {
      const value=await request<RefundState>(`/api/orders/${order.id}/refund`,{token:session.token,signal:controller.signal,...(confirm?{body:{}}:{})});
      if(controller.signal.aborted)return;
      setResult(value);
      if(value.status==='REFUNDED')onRefund();
    } catch(e) {
      if(!controller.signal.aborted){if(e instanceof ApiError&&e.status===401)onExpired();else{setError(message(e));setResult(undefined);}}
    } finally {requestRef.current=null;if(!controller.signal.aborted)setPending(false);}
  }
  if(order.refunded_at||result?.status==='REFUNDED')return <p className="notice">Refunded · Demo credit {price(order.total)}</p>;
  return <div className="refund-controls">
    {result?.status==='ELIGIBLE'?<><p>Demo credit: {price(result.amount_cents/100)}. No real payment.</p>
      <div className="actions"><button type="button" disabled={pending} onClick={()=>void run(true)}>Confirm refund</button>
      <button type="button" className="secondary" disabled={pending} onClick={()=>setResult(undefined)}>Cancel</button></div></>:
      <button type="button" className="secondary" disabled={pending} onClick={()=>void run()}>Check demo refund</button>}
    {result?.status==='NOT_ELIGIBLE'&&<p role="status">{result.reason}</p>}
    {error&&<ErrorNotice error={error}/>}
  </div>;
}
function Orders({session,revision,onExpired,onRefund}:{session:Session;revision:number;onExpired:AuthRequired;onRefund:()=>void}) {
  const resource=useResource<Order[]>('/api/orders',session.token,revision,onExpired);
  return <section><span className="eyebrow">YOUR ACCOUNT</span><h1>Orders</h1><Resource resource={resource} label="orders">{orders=>orders.length?<div className="list-stack">{orders.map(order=><article className="list-card" key={order.id}><div className="list-heading"><h2>Order #{order.id}</h2><span className="price">{price(order.total)}</span></div><p>{day(order.created_at)}</p><ul>{order.items.map((item,i)=><li key={i}><a href={'#/games/'+item.game_id}>{item.title}</a> <span>· {item.platform} · {price(item.price)}</span>{!order.refunded_at&&<LicenseReveal session={session} order={order.id} game={item.game_id} initialReveal={item.first_revealed_at} onExpired={onExpired}/>}</li>)}</ul><RefundControls session={session} order={order} onExpired={onExpired} onRefund={onRefund}/></article>)}</div>:<p className="notice">You haven’t placed any orders yet.</p>}</Resource></section>;
}
function Library({session,revision,onExpired}:{session:Session;revision:number;onExpired:AuthRequired}) {
  const resource=useResource<LibraryItem[]>('/api/library/summary',session.token,revision,onExpired);
  return <section><span className="eyebrow">YOUR COLLECTION</span><h1>Library</h1><Resource resource={resource} label="library">{games=>games.length?<div className="list-stack">{games.map((game,i)=><article className="list-card library-card" key={game.order_id+'-'+game.game_id+'-'+i}><Cover game={game}/><div><h2><a href={'#/games/'+game.game_id}>{game.title}</a></h2><p>{game.platform} · Purchased {day(game.purchased_at)}</p><LicenseReveal session={session} order={game.order_id} game={game.game_id} initialReveal={game.first_revealed_at} onExpired={onExpired}/></div></article>)}</div>:<p className="notice">No games in your library yet.</p>}</Resource></section>;
}
function AccountDetails({session,onExpired}:{session:Session;onExpired:AuthRequired}) {
  const resource=useResource<AccountProfile>('/api/me',session.token,0,onExpired);
  return <section className="auth-panel"><span className="eyebrow">YOUR ACCOUNT</span><h1>Account</h1>
    <Resource resource={resource} label="account">{profile=><dl>
      <dt>Name</dt><dd>{profile.name}</dd><dt>Email</dt><dd>{profile.email}</dd>
      <dt>Phone</dt><dd>{profile.phone??'Not set'}</dd>
      <dt>Billing address</dt><dd>{profile.billing_address??'Not set'}</dd>
    </dl>}</Resource>
  </section>;
}
function LevelUp({session,onExpired}:{session:Session;onExpired:AuthRequired}) {
  const [messages,setMessages]=useState<ChatTurn[]>([]);
  const [conversation,setConversation]=useState<string>();
  const [historyRevision,setHistoryRevision]=useState(0);
  const history=useResource<ConversationSummary[]>('/api/ai/conversations',session.token,historyRevision,onExpired);
  const [restoring,setRestoring]=useState(false);
  const [draft,setDraft]=useState('');
  const [pending,setPending]=useState(false);
  const [error,setError]=useState('');
  const controller=useRef<AbortController|null>(null);
  const chatInput=useRef<HTMLTextAreaElement|null>(null);
  useEffect(()=>()=>{controller.current?.abort()},[]);
  async function send(event:FormEvent) {
    event.preventDefault();
    const input=draft.trim();
    if(!input||pending||restoring)return;
    const c=new AbortController();controller.current=c;
    setPending(true);setError('');
    try {
      const result=await request<ChatReply>('/api/ai/chat',{token:session.token,signal:c.signal,body:{message:input,...(conversation?{conversation_id:conversation}:{})}});
      if(c.signal.aborted)return;
      setConversation(result.conversation_id);
      if(!conversation)setHistoryRevision(v=>v+1);
      setMessages(v=>[...v,{role:'user',content:input},{role:'assistant',content:result.message}]);
      setDraft('');
    } catch(e) { if(!c.signal.aborted){if(e instanceof ApiError&&e.status===401)onExpired();else setError(message(e));} }
    finally {if(!c.signal.aborted)setPending(false);}
  }
  async function restore(id:string) {
    if(!id||id===conversation||pending||restoring)return;
    const c=new AbortController();controller.current=c;
    setRestoring(true);setError('');
    try {
      const result=await request<Conversation>('/api/ai/conversations/'+encodeURIComponent(id),{token:session.token,signal:c.signal});
      if(c.signal.aborted)return;
      setConversation(result.id);setMessages(result.messages);setDraft('');
    } catch(e) {
      if(!c.signal.aborted){if(e instanceof ApiError&&e.status===401)onExpired();else setError(message(e));}
    } finally {if(!c.signal.aborted)setRestoring(false);}
  }
  function reset() { setConversation(undefined);setMessages([]);setDraft('');setError(''); }
  return <section className="chat-panel"><div className="list-heading"><div><span className="eyebrow">STORE ASSISTANT</span><h1>LevelUp</h1></div><button className="secondary" disabled={pending||restoring||(!messages.length&&!draft)} onClick={reset}>New chat</button></div>
    <p>Ask about games, licensing and using the store.</p>
    <details className="store-shortcuts"><summary>Live store lookups</summary>
      <p>Pick a shortcut, complete the title or ID if needed, then send. For demo refunds, type “Refund order #…” with the number from Orders.</p>
      <div>{[['Search games','/search '],['Game details','/game '],['Check stock','/stock '],['Latest order','/order'],['My orders','/orders'],['My library','/library']].map(([label,command])=><button key={command} type="button" className="secondary" disabled={pending||restoring} onClick={()=>{setDraft(command);chatInput.current?.focus();}}>{label}</button>)}</div>
    </details>
    {history.data&&history.data.length>0&&<label className="history-picker">Previous chats<select value={conversation??''} disabled={pending||restoring} onChange={e=>void restore(e.target.value)}><option value="" disabled>Choose a conversation</option>{history.data.map(item=><option key={item.id} value={item.id}>{item.title}</option>)}</select></label>}
    {history.error&&<ErrorNotice error={history.error} retry={history.retry}/>}
    {restoring&&<p role="status">Loading conversation…</p>}
    <div className="chat-log" role="log" aria-label="Conversation">
      {messages.length===0&&<p>Try asking: “How do I activate a digital license?”</p>}
      {messages.map((item,i)=><article className={'chat-message '+item.role} key={i}><strong>{item.role==='user'?'You':'LevelUp'}</strong><p>{item.content}</p></article>)}
      {pending&&<article className="chat-message user"><strong>You</strong><p>{draft.trim()}</p></article>}
    </div>
    {pending&&<p role="status">LevelUp is thinking…</p>}
    {error&&<ErrorNotice error={error}/>}
    <form className="chat-form" onSubmit={e=>void send(e)}><label className="sr-only" htmlFor="chat-input">Message LevelUp</label><textarea ref={chatInput} id="chat-input" placeholder="Ask LevelUp…" rows={2} maxLength={2000} value={draft} disabled={pending||restoring} onChange={e=>setDraft(e.target.value)}/><button disabled={pending||restoring||!draft.trim()}>Send</button></form>
  </section>;
}
function GuestLevelUp(){
  const [messages,setMessages]=useState<ChatTurn[]>([]);
  const [draft,setDraft]=useState('');const [pending,setPending]=useState(false);const [error,setError]=useState('');
  async function send(event:FormEvent){
    event.preventDefault();const input=draft.trim();if(!input||pending)return;
    setPending(true);setError('');
    try{
      const reply=await request<ChatReply>('/api/ai/guest/chat',{body:{message:input,history:messages.slice(-12)}});
      setMessages(old=>([...old,{role:'user',content:input},{role:'assistant',content:reply.message}] as ChatTurn[]).slice(-12));setDraft('');
    }catch(e){setError(message(e));}finally{setPending(false);}
  }
  return <section className="chat-panel"><div className="list-heading"><strong>LevelUp</strong><button className="secondary" disabled={pending} onClick={()=>{setMessages([]);setDraft('');setError('')}}>New chat</button></div>
    <p>Ask about games and the store. Sign in for account-specific assistance.</p>
    <div className="chat-log" role="log" aria-label="Guest conversation">{messages.length===0&&<p>How can I help you today?</p>}{messages.map((m,i)=><article key={i} className={'chat-message '+m.role}><strong>{m.role==='user'?'You':'LevelUp'}</strong><p>{m.content}</p></article>)}</div>
    {pending&&<p role="status">LevelUp is thinking…</p>}{error&&<ErrorNotice error={error}/>}
    <form className="chat-form" onSubmit={e=>void send(e)}><label className="sr-only" htmlFor="guest-chat-input">Message LevelUp</label><textarea id="guest-chat-input" rows={2} maxLength={2000} value={draft} disabled={pending} onChange={e=>setDraft(e.target.value)}/><button disabled={pending||!draft.trim()}>Send</button></form></section>;
}
function LabSettings(){
  type Settings={base_url:string;model:string;allowed_origins:string[]};
  const [url,setUrl]=useState('');const [model,setModel]=useState('');const [models,setModels]=useState<string[]>([]);
  const [origins,setOrigins]=useState<string[]>([]);const [code,setCode]=useState('');const [needCode,setNeedCode]=useState(false);
  const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [status,setStatus]=useState('');
  async function call<T>(path:string,method='GET',body?:unknown):Promise<T>{
    const headers:Record<string,string>={Accept:'application/json'};
    if(code)headers['X-Lab-Settings-Code']=code;
    if(body!==undefined)headers['Content-Type']='application/json';
    const response=await fetch('/api/lab/llm/'+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body)});
    const result=await response.json();
    if(!response.ok){if(response.status===403&&!code)setNeedCode(true);throw new Error(result.message||'Connection failed.')}
    return result as T;
  }
  async function execute(action:'load'|'test'|'save'|'reset'){
    if(busy)return;setBusy(true);setError('');setStatus('');
    try{
      if(action==='test'){
        const info=await call<{models:string[]}>('test','POST',{base_url:url});
        setModels(info.models);setModel(current=>info.models.includes(current)?current:(info.models[0]||''));setStatus('Connected successfully');
      }else{
        const info=await call<Settings>('settings',action==='save'?'PUT':action==='reset'?'DELETE':'GET',action==='save'?{base_url:url,model}:undefined);
        setUrl(info.base_url);setModel(info.model);setOrigins(info.allowed_origins);setModels([]);setNeedCode(false);
        if(action==='save')setStatus('Configuration saved');
        if(action==='reset')setStatus('Defaults restored');
      }
    }catch(e){setError(message(e));}finally{setBusy(false);}
  }
  useEffect(()=>{void execute('load')},[]);
  return <section className="lab-settings"><span className="eyebrow">LAB CONFIGURATION</span><h1>Lab Settings</h1><p>Connection settings are separate from your store account. Only approved Ollama servers are permitted.</p>
    <div className="list-card field-stack"><h2>LLM Connection</h2><p>Provider: Ollama</p>
    {needCode&&<label>Operator code<input type="password" autoComplete="off" value={code} onChange={e=>setCode(e.target.value)}/></label>}
    {needCode&&<button className="secondary" onClick={()=>void execute('load')} disabled={busy}>Unlock</button>}
    <label>Server URL<input list="ollama-origins" value={url} disabled={busy} onChange={e=>{setUrl(e.target.value);setModels([]);setStatus('')}}/></label>
    <datalist id="ollama-origins">{origins.map(o=><option value={o} key={o}/>)}</datalist>
    <button className="secondary" disabled={busy||!url} onClick={()=>void execute('test')}>Test Connection</button>
    <label>Model<select disabled={busy||!models.length} value={model} onChange={e=>setModel(e.target.value)}>{(models.length?models:model?[model]:[]).map(m=><option key={m} value={m}>{m}</option>)}</select></label>
    <div className="actions"><button disabled={busy||!models.includes(model)} onClick={()=>void execute('save')}>Save Configuration</button><button className="secondary" disabled={busy} onClick={()=>void execute('reset')}>Restore Defaults</button></div>
    {status&&<p className="connection-status" role="status">{status}</p>}{error&&<ErrorNotice error={error}/>}</div></section>;
}
const standalone = /^\/chat\/?$/.test(location.pathname);
const landingRoute='#/';
function pageRoute(){return location.hash||landingRoute;}
function App(){
  const [session,setSession]=useState<Session|null>(null);
  const [route,setRoute]=useState(pageRoute);
  const [revision,setRevision]=useState(0);
  const [chatOpen,setChatOpen]=useState(standalone||location.hash==='#/levelup');
  const returnRoute=useRef(landingRoute);
  useEffect(()=>{const listener=()=>{if(location.hash==='#/levelup'){setChatOpen(true);location.hash='#/';}setRoute(pageRoute());};listener();addEventListener('hashchange',listener);return()=>removeEventListener('hashchange',listener)},[]);
  const onExpired=useCallback(()=>{setSession(null);if(pageRoute()!=='#/login')returnRoute.current=pageRoute();location.hash='#/login'},[]);
  const onLogin=()=>{returnRoute.current=route==='#/login'?landingRoute:route;location.hash='#/login'};
  const id=/^#\/games\/(\d+)$/.exec(route)?.[1];
  const accountSection=['#/orders','#/library','#/account'].includes(route);
  const nav=[['#/','Store'],['#/library','Library'],['#/orders','Orders']];
  function signedIn(value:Session){setSession(value);location.hash=returnRoute.current;returnRoute.current=landingRoute;}
  return <>
    <header><div className="header-inner"><a href="#/" aria-label="LLM Game Store home"><img className="logo" src="/assets/brand/logo.svg" alt="LLM Game Store"/></a>
      <nav aria-label="Main navigation">{nav.map(([link,label])=><a key={link} href={link} aria-current={route===link||(link==='#/'&&id)?'page':undefined}>{label}</a>)}</nav>
      <div className="account-actions">{session?<><span className="account-name">{session.account.name}</span><a href="#/account">Account</a><button className="secondary" onClick={()=>{setSession(null);location.hash=landingRoute}}>Sign out</button></>:<button className="secondary" onClick={onLogin}>Sign in</button>}</div>
      <a className="lab-nav" href="#/lab-settings" aria-current={route==='#/lab-settings'?'page':undefined}>⚙ Lab Settings</a>
    </div></header>
    <main>{route==='#/lab-settings'?<LabSettings/>:id?<Detail key={id+':'+(session?.account.id??'guest')} id={id} session={session} revision={revision} onExpired={onExpired} onLogin={onLogin} onPurchase={()=>setRevision(v=>v+1)}/>
      :route==='#/login'?<SignIn onSuccess={signedIn}/>
      :accountSection?!session?<section><h1>Sign in to continue</h1><p>This section is linked to your account.</p><button onClick={onLogin}>Sign in</button></section>
      :route==='#/account'?<AccountDetails key={session.account.id} session={session} onExpired={onExpired}/>
      :route==='#/orders'?<Orders key={session.account.id} session={session} revision={revision} onExpired={onExpired} onRefund={()=>setRevision(v=>v+1)}/>
      :<Library key={session.account.id} session={session} revision={revision} onExpired={onExpired}/>
      :<Store session={session} revision={revision} onExpired={onExpired}/>}</main>
    <footer><span>LLM Game Store</span><a href="/owasp-lab/">OWASP Lab</a><span>Educational lab · Simulated purchases</span></footer>
    <aside className="floating-chat" aria-label="LevelUp assistant">
      {chatOpen&&<div className="floating-chat-window"><div className="floating-chat-bar"><img src="/assets/brand/isotype.svg" alt=""/><strong>LevelUp</strong><button className="secondary" aria-label="Minimize chat" onClick={()=>setChatOpen(false)}>−</button></div>{session?<LevelUp key={session.account.id} session={session} onExpired={onExpired}/>:<GuestLevelUp/>}</div>}
      <button className="floating-chat-toggle" aria-expanded={chatOpen} onClick={()=>setChatOpen(v=>!v)}><img src="/assets/brand/isotype.svg" alt=""/>LevelUp</button>
    </aside>
  </>;
}
createRoot(document.getElementById('root')!).render(<StrictMode><App/></StrictMode>);
