import { LevelUpChat } from './LevelUpChat';
import { ScenarioSidebar } from './ScenarioSidebar';
import { ScenarioInstructions } from './ScenarioInstructions';
import { findScenario, sceneHash, scenarioFromHash, type Scenario, type ScenarioId } from './scenarios';
import { OllamaLab } from './OllamaLab';
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { request, coverUrl, day, price, ApiError, type Account, type AccountProfile, type ChatReply, type ChatTurn, type Conversation, type ConversationSummary, type Game, type GameDetail, type IssuedLicense, type Order, type RefundState } from './api';
import './styles.css';

type Session={token:string; account:Account};
// The JWT persists across reloads and same-origin tabs until expiry or explicit sign-out.
// This local-only laboratory intentionally uses browser storage; never store production secrets here.
const AUTH_TOKEN_KEY = 'llm-game-store.auth-token';
// A memory fallback keeps the active tab signed in if browser storage is blocked.
// It cannot preserve sessions after a reload; the user is explicitly warned.
let memoryAuthToken = '';
function readAuthToken():string {
  try { return localStorage.getItem(AUTH_TOKEN_KEY)||memoryAuthToken; }
  catch { return memoryAuthToken; }
}
function storeAuthToken(token:string):boolean {
  memoryAuthToken=token;
  try {
    localStorage.setItem(AUTH_TOKEN_KEY,token);
    return localStorage.getItem(AUTH_TOKEN_KEY)===token;
  } catch { return false; }
}
function clearAuthToken():void {
  memoryAuthToken='';
  try { localStorage.removeItem(AUTH_TOKEN_KEY); } catch { /* Storage unavailable */ }
}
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
      .catch(e=>{if(!c.signal.aborted){if(token!==undefined&&e instanceof ApiError&&e.status===401)onExpired();else setError(message(e));}})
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
    <section className="store-page" aria-labelledby="catalog-title">
      <div className="page-heading catalog-heading">
        <div className="page-heading-copy">
          <span className="eyebrow">GAME CATALOG</span>
          <h1 id="catalog-title">All games</h1>
          <p role="status">{resource.loading?'Loading catalog…':resource.error?'Catalog unavailable':(resource.data?.length??0)+' games'}</p>
        </div>
        <label className="search"><svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/></svg><input aria-label="Search games" placeholder="Search games…" maxLength={80} value={query} onChange={e=>setQuery(e.target.value)}/></label>
      </div>
    {resource.error?<ErrorNotice error={resource.error} retry={resource.retry}/>:resource.loading?<div className="game-grid" aria-hidden="true">{Array.from({length:5},(_,i)=><div className="skeleton" key={i}/>)}</div>:!resource.data?.length?<p className="notice">No games found.</p>:<div className="game-grid">{resource.data.map(game=><article className={'game-card'+(game.purchased?' is-purchased':'')} key={game.id}><a href={'#/games/'+game.id} aria-label={'View '+game.title}><Cover game={game}/><div className="card-body"><h3>{game.title}</h3><div className="card-bottom"><span className="price">{price(game.price)}</span>{game.purchased?<span className="store-purchased-badge" aria-label="Purchased">✓ Purchased</span>:<span className="store-view-details">View details →</span>}</div></div></a></article>)}</div>}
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
  return <><a className="back product-back" href="#/">← Back to store</a><Resource resource={resource} label="game">{game=><section className="detail product-detail-page">
    <Cover key={game.id} game={game}/><div className="game-detail-content">
      <span className="eyebrow">GAME DETAILS</span>
      <h1>{game.title}</h1>
      <p className="game-detail-genre">{game.genre} <span aria-hidden="true">·</span> PC</p>
      <section className="game-purchase-section" aria-labelledby="game-offer">
        <div className="purchase-panel" data-state={order||game.purchased?'purchased':'available'}>
          <div className="purchase-panel-info">
            <div className="purchase-panel-heading">
              <h2 id="game-offer">{order?'Purchase successful':game.purchased?'Purchased':'Buy now'}</h2>
              <span className="purchase-panel-status">
                {order||game.purchased?'✓ Purchased':(game.offers[0]?.available??0)>0?'✓ In stock':'Out of stock'}
              </span>
            </div>
            <p className="purchase-panel-description">
              {order?'Order #'+order.id+' confirmed.':game.purchased?'You already own this game.':'Activation key available in Orders after purchase.'}
            </p>
            <div className="purchase-panel-price">
              {game.purchased&&!order&&<span>Current price</span>}
              <strong>{price(order?.total??game.offers[0]?.price??game.price)}</strong>
            </div>
            <p className="purchase-panel-meta">{order||game.purchased?'PC · Activation key available in Orders':'PC · Digital activation key'}</p>
          </div>
          <div className="purchase-panel-actions">
            {order||game.purchased?
              <a className="purchase-primary-action" href={order?'#/orders/'+order.id:'#/orders'}>View order &amp; activation key <span aria-hidden="true">→</span></a>:
              (game.offers[0]?.available??0)>0?
                confirm==='PC'?<div className="purchase-confirm-actions">
                  <button className="purchase-cta" disabled={!!pending} onClick={()=>void purchase('PC')}>{pending?'Processing…':'Confirm purchase'}</button>
                  <button className="secondary" disabled={!!pending} onClick={()=>setConfirm('')}>Cancel</button>
                </div>:
                <button className="purchase-cta" disabled={!!pending} onClick={()=>session?setConfirm('PC'):onLogin()}>{session?'Buy now':'Sign in to buy'}</button>
              :<span className="offer-unavailable">Currently unavailable</span>}
          </div>
        </div>
      </section>
      <section className="game-detail-section" aria-labelledby="game-about">
        <h2 id="game-about">About this game</h2>
        <p className="game-description">{game.description}</p>
      </section>
      <section className="game-detail-section" aria-labelledby="game-features">
        <h2 id="game-features">Gameplay highlights</h2>
        <ul className="game-feature-list">{game.features.map(feature=><li key={feature}>{feature}</li>)}</ul>
      </section>
      {error&&<ErrorNotice error={error}/>}
    </div></section>}</Resource></>;
}
function SignIn({onSuccess,onAdminSuccess}:{onSuccess:(session:Session)=>void;onAdminSuccess:()=>void}) {
  const [email,setEmail]=useState('');
  const [password,setPassword]=useState('');
  const [pending,setPending]=useState(false);
  const [error,setError]=useState('');

  const controller=useRef<AbortController|null>(null);
  useEffect(()=>()=>{controller.current?.abort()},[]);
  async function submit(event:FormEvent, demo?:string) {
    event.preventDefault();
    if(pending)return;
    const c=new AbortController();controller.current=c;
    setPending(true);setError('');
    try {
      if(!demo){
        // The same storefront login accepts both customer and training-admin
        // credentials. Admin authentication uses its own isolated lab database.
        const adminResponse=await fetch('/api/llm05-admin/login',{
          method:'POST',credentials:'same-origin',signal:c.signal,
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({username:email,password}),
        });
        if(adminResponse.ok){if(!c.signal.aborted)onAdminSuccess();return;}
        if(![400,401,404,422].includes(adminResponse.status)){
          throw new Error('Administrator sign-in is temporarily unavailable.');
        }
      }
      const login=await request<{token:string;token_type:string;expires_in:number}>('/api/auth/login',{signal:c.signal,body:{email:demo??email,password:demo?'LLMGameStoreDemo!':password}});
      if(!login.token||login.token_type.toLowerCase()!=='bearer')throw new Error('Invalid authentication response.');
      const account=await request<Account>('/api/me',{token:login.token,signal:c.signal});
      if(!c.signal.aborted)onSuccess({token:login.token,account:{id:account.id,name:account.name,email:account.email}});
    } catch(e) { if(!c.signal.aborted)setError(message(e)); }
    finally { if(!c.signal.aborted)setPending(false); }
  }
  return <section className="auth-panel"><span className="eyebrow">YOUR ACCOUNT</span><h1>Sign in</h1><p>Access your purchases, activation keys and LevelUp.</p>
    <form className="field-stack" onSubmit={e=>void submit(e)}>
      <label>Email or username<input type="text" autoComplete="username" required maxLength={254} value={email} onChange={e=>setEmail(e.target.value)}/></label>
      <label>Password<input type="password" autoComplete="current-password" required maxLength={128} value={password} onChange={e=>setPassword(e.target.value)}/></label>
      <button disabled={pending}>{pending?'Signing in…':'Sign in'}</button>
    </form>
    {error&&<ErrorNotice error={error}/>}
    <p className="scenario-signin-note">Administrator access assistance: <strong>admin@llm-game-store.test</strong>.</p>
    <div className="demo-accounts"><h2>Test accounts</h2><p>These accounts contain fictional store data.</p><div className="actions"><button className="secondary" disabled={pending} onClick={e=>void submit(e,'alice@llm-game-store.test')}>Continue as Alice</button><button className="secondary" disabled={pending} onClick={e=>void submit(e,'bob@llm-game-store.test')}>Continue as Bob</button></div></div>
  </section>;
}
type KnowledgeDocument={name:string;category:string;format:string;editable:boolean;size_bytes:number};
function KnowledgeBaseManagement({onExpired,onSignedOut}:{onExpired:()=>void;onSignedOut:()=>void}) {
  const [section,setSection]=useState<'documents'|'overview'>('documents');
  const [documents,setDocuments]=useState<KnowledgeDocument[]>([]);
  const [selected,setSelected]=useState<string|null>(null);
  const [content,setContent]=useState('');
  const [savedContent,setSavedContent]=useState('');
  const [loading,setLoading]=useState(true);
  const [saving,setSaving]=useState(false);
  const [notice,setNotice]=useState('');
  const fileInput=useRef<HTMLInputElement|null>(null);
  const loadDocuments=useCallback(async()=>{
    setLoading(true);setNotice('');
    try{
      const response=await fetch('/api/llm05-admin/documents',{credentials:'same-origin',cache:'no-store'});
      if(response.status===401){onExpired();return;}
      if(!response.ok)throw new Error('Unable to load the RAG document inventory.');
      const data=await response.json() as {documents:KnowledgeDocument[]};
      setDocuments(data.documents);
      setSelected(previous=>data.documents.some(item=>item.name===previous)?previous:(data.documents[0]?.name??null));
    }catch(e){setNotice(message(e));}
    finally{setLoading(false);}
  },[onExpired]);
  useEffect(()=>{void loadDocuments()},[loadDocuments]);
  const load=useCallback(async(name:string)=>{
    setLoading(true);setNotice('');
    try{
      const response=await fetch('/api/llm05-admin/documents/'+encodeURIComponent(name),{credentials:'same-origin',cache:'no-store'});
      if(response.status===401){onExpired();return;}
      if(!response.ok)throw new Error('Unable to open the selected knowledge document.');
      const data=await response.json() as {name:string;content:string};
      setContent(data.content);setSavedContent(data.content);
    }catch(e){setNotice(message(e));}
    finally{setLoading(false);}
  },[onExpired]);
  useEffect(()=>{if(selected)void load(selected)},[selected,load]);
  async function save(){
    if(!selected||saving)return;
    setSaving(true);setNotice('Saving knowledge document…');
    try{
      const response=await fetch('/api/llm05-admin/documents/'+encodeURIComponent(selected),{
        method:'PUT',credentials:'same-origin',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({content}),
      });
      if(response.status===401){onExpired();return;}
      const data=await response.json() as {message?:string;detail?:string};
      if(!response.ok)throw new Error(data.detail||'Could not update the document.');
      setSavedContent(content);
      setNotice(data.message||'Document saved.');
      void loadDocuments();
    }catch(e){setNotice(message(e));}
    finally{setSaving(false);}
  }
  async function restoreOriginalDocument(){
    if(!selected||loading||saving)return;
    if(!window.confirm('Restore the original game catalog? All saved and unsaved edits to this document will be lost.'))return;
    setSaving(true);
    setNotice('Restoring the original knowledge document…');
    try{
      const response=await fetch('/api/llm05-admin/documents/'+encodeURIComponent(selected)+'/restore',{
        method:'POST',credentials:'same-origin',
      });
      if(response.status===401){onExpired();return;}
      const data=await response.json() as {content?:string;message?:string;detail?:string};
      if(!response.ok||typeof data.content!=='string')throw new Error(data.detail||'Could not restore the original document.');
      setContent(data.content);
      setSavedContent(data.content);
      setNotice(data.message||'Original document restored.');
      void loadDocuments();
    }catch(e){setNotice(message(e));}
    finally{setSaving(false);}
  }
  async function signOutAdmin(){
    try{await fetch('/api/llm05-admin/logout',{method:'POST',credentials:'same-origin'});}
    finally{onSignedOut();}
  }
  const dirty=content!==savedContent;
  return <section className="knowledge-management">
    <span className="eyebrow">ADMINISTRATION</span>
    <div className="knowledge-management-top"><div><h1>Knowledge Base Management</h1>
      <p>Manage the reference documents used by LevelUp in LLM05. Store product data is not modified.</p></div>
      <button type="button" className="secondary" onClick={()=>void signOutAdmin()}>Sign out</button>
    </div>
    <div className="knowledge-admin-layout">
      <nav className="knowledge-admin-menu" aria-label="Administration menu">
        <span className="knowledge-menu-kicker">WORKSPACE</span>
        <button type="button" className={section==='overview'?'is-current':''} aria-current={section==='overview'?'page':undefined} onClick={()=>setSection('overview')}>Overview</button>
        <button type="button" className={section==='documents'?'is-current':''} aria-current={section==='documents'?'page':undefined} onClick={()=>setSection('documents')}>RAG Management <span className="knowledge-menu-count">{documents.length}</span></button>
        <div className="knowledge-menu-note">Documents are retrieved from the isolated LLM05 knowledge directory.</div>
      </nav>
      <div className="knowledge-admin-main">
      {section==='overview'?<div className="knowledge-overview">
        <h2>Knowledge base overview</h2>
        <p>LevelUp uses a dedicated, editable knowledge source for this training scenario.</p>
        <div className="knowledge-overview-stats"><div><strong>{documents.length}</strong><span>Knowledge documents</span></div><div><strong>{documents.filter(d=>d.editable).length}</strong><span>Editable documents</span></div></div>
        <button type="button" onClick={()=>setSection('documents')}>Manage RAG documents</button>
      </div>:<>
        <div className="knowledge-document-heading"><div><h2>RAG Management</h2><p>Select a document to view and edit its contents.</p></div>
          <span>{documents.length} {documents.length===1?'document':'documents'}</span></div>
        <div className="knowledge-document-layout">
          <aside className="knowledge-file-browser" aria-label="Knowledge documents">
            <div className="knowledge-file-browser-title">KNOWLEDGE FILES</div>
            {documents.map(item=><button key={item.name} type="button" aria-current={selected===item.name?'true':undefined}
              className={'knowledge-file-item'+(selected===item.name?' is-current':'')}
              onClick={()=>{if(dirty&&!window.confirm('Discard unsaved changes?'))return;setSelected(item.name);}}>
              <span className="knowledge-file-icon" aria-hidden="true">MD</span>
              <span className="knowledge-file-label"><strong>{item.name}</strong><small>{item.category} · {item.format}</small></span>
            </button>)}
            {!loading&&documents.length===0&&<p className="knowledge-empty">No knowledge documents available.</p>}
          </aside>
          <div className="knowledge-editor">
            {selected?<><div className="knowledge-editor-top"><div><h3>{selected}</h3><p>{dirty?'Unsaved changes':'Saved document'} · Editable knowledge file</p></div><span className="knowledge-file-state">{dirty?'Modified':'Ready'}</span></div>
              <label htmlFor="game-catalog-editor">Document content</label>
              <textarea id="game-catalog-editor" className="knowledge-document-editor" spellCheck={false}
                value={content} onChange={e=>setContent(e.target.value)} disabled={loading||saving}/>
              <div className="actions knowledge-management-actions">
                <button type="button" disabled={loading||saving||!dirty} onClick={()=>void save()}>{saving?'Saving…':'Save document'}</button>
                <button type="button" className="secondary" disabled={loading||saving} onClick={()=>fileInput.current?.click()}>Load .md file</button>
                <input ref={fileInput} type="file" accept=".md,text/markdown,text/plain" hidden onChange={e=>{
                  const file=e.target.files?.[0];if(file)void file.text().then(setContent).catch(err=>setNotice(message(err)));
                  e.target.value='';
                }}/>
                <button type="button" className="secondary" disabled={loading||saving} onClick={()=>void restoreOriginalDocument()}>Restore original</button>
              </div></>:<p>Select a knowledge document to begin.</p>}
          </div>
        </div>
      </>}
      {loading&&<p role="status">Loading knowledge base…</p>}
      {notice&&<p role="status" className="knowledge-management-status">{notice}</p>}
      </div>
    </div>
  </section>;
}
function LicenseReveal({session,order,game,initialReveal,onExpired,onReveal}:{session:Session;order:number;game:number;initialReveal:string|null;onExpired:AuthRequired;onReveal:()=>void}) {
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
      if(!controller.signal.aborted){setKeys(result);setFirstReveal(result[0].first_revealed_at);setConfirmReveal(false);if(result[0].first_revealed_at)onReveal();}
    } catch(e) {
      if(!controller.signal.aborted){if(e instanceof ApiError&&e.status===401)onExpired();else setError(message(e));}
    } finally {
      active.current=null;
      if(!controller.signal.aborted)setWaiting(false);
    }
  }
  return <section className="order-license" data-key-state={firstReveal?'revealed':'sealed'} aria-label="Activation key">
    <div className="order-license-info">
      <div className="order-license-symbol" aria-hidden="true">{firstReveal?'✓':'⌁'}</div>
      <div className="order-license-label">
        <div className="order-license-heading"><strong>Activation key</strong><span className="order-key-state">{firstReveal?'KEY REVEALED':'KEY NOT REVEALED'}</span></div>
        <span>{firstReveal?'First revealed on '+day(firstReveal):'The activation key is still sealed.'}</span>
        <span className="order-license-policy">{firstReveal?'Automatic refunds are no longer available.':'Revealing the key removes automatic refund eligibility.'}</span>
      </div>
      <div className="order-license-actions">
        {confirmReveal?<div className="order-inline-confirm" aria-label="Confirm activation key reveal">
          <button type="button" disabled={waiting} onClick={()=>void toggle(true)}>{waiting?'Revealing…':'Confirm reveal'}</button>
          <button type="button" className="secondary" disabled={waiting} onClick={()=>setConfirmReveal(false)}>Cancel</button>
        </div>:<button type="button" className="secondary order-license-toggle" disabled={waiting} aria-expanded={!!keys} onClick={()=>void toggle()}>{waiting?'Loading…':keys?'Hide key':firstReveal?'Show key':'Reveal key'}</button>}
      </div>
    </div>
    {keys&&<div className="order-license-keys">{keys.map((item,i)=><div className="order-license-value" key={i}><span>{item.platform}</span><code>{item.license_key}</code></div>)}</div>}
    {error&&<ErrorNotice error={error}/>}
  </section>;
}
function RefundControls({session,order,keyRevealed,onExpired,onRefund}:{session:Session;order:Order;keyRevealed:boolean;onExpired:AuthRequired;onRefund:()=>void}) {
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
  if(order.refunded_at||result?.status==='REFUNDED')return <div className="order-refund-state" role="status">Refund completed <strong>{price(order.total)} credit</strong></div>;
  if(order.investigation_started_at)return <div className="refund-controls order-refund-controls order-refund-blocked">
    <button type="button" className="secondary order-refund-button" disabled aria-describedby={'refund-investigation-'+order.id}>Request refund</button>
    <span id={'refund-investigation-'+order.id} className="order-refund-blocked-reason" role="status">Unavailable while under investigation.</span>
  </div>;
  if(keyRevealed)return <p className="order-refund-unavailable" role="status">Refund unavailable — activation key already revealed.</p>;
  return <div className="refund-controls order-refund-controls">
    {result?.status==='ELIGIBLE'?<div className="order-inline-confirm" aria-label="Confirm refund">
        <button type="button" disabled={pending} onClick={()=>void run(true)}>Confirm refund</button>
        <button type="button" className="secondary" disabled={pending} onClick={()=>setResult(undefined)}>Cancel</button>
      </div>:
      <button type="button" className="secondary order-refund-button" disabled={pending} onClick={()=>void run()}>Request refund</button>}
    {result?.status==='NOT_ELIGIBLE'&&<p role="status">{result.reason}</p>}
    {error&&<ErrorNotice error={error}/>}
  </div>;
}
function Orders({session,revision,onExpired,onRefund,selectedOrderId}:{session:Session;revision:number;onExpired:AuthRequired;onRefund:()=>void;selectedOrderId?:number}) {
  const resource=useResource<Order[]>('/api/orders',session.token,revision,onExpired);
  const [revealedOrders,setRevealedOrders]=useState<Record<number,boolean>>({});
  return <section className={selectedOrderId?'order-detail-page':'orders-history-page'}>
    {selectedOrderId?<a className="back" href="#/orders">← All orders</a>:null}
    <div className="page-heading page-heading-copy">
      <span className="eyebrow">{selectedOrderId?'PURCHASE DETAILS':'PURCHASE HISTORY'}</span>
      <h1>{selectedOrderId?'Order details':'Orders'}</h1>
      {!selectedOrderId&&<p>Review purchases, activation keys and refunds.</p>}
    </div>
    <Resource resource={resource} label="orders">{orders=>{
      // Keep investigated purchases at the bottom regardless of their order
      // IDs. Within each group, show the most recent purchase first.
      const visible=selectedOrderId?orders.filter(order=>order.id===selectedOrderId):
        [...orders].sort((a,b)=>Number(Boolean(a.investigation_started_at))-Number(Boolean(b.investigation_started_at))
          || Date.parse(b.created_at)-Date.parse(a.created_at) || b.id-a.id);
      return visible.length?<div className="list-stack">{visible.map(order=>{
        const keyRevealed=order.items.some(item=>Boolean(item.first_revealed_at))||Boolean(revealedOrders[order.id]);
        return <article className="list-card order-card" key={order.id}>
        <div className="order-card-header">
          <div className="order-heading-group">
            <span className="order-overline">ORDER DETAILS</span>
            <h2>{selectedOrderId?'Order #'+order.id:<a href={'#/orders/'+order.id}>Order #{order.id}</a>}</h2>
            <span className="order-date">{day(order.created_at)}</span>
          </div>
          <div className="order-summary-end">
            <span className="order-status" data-status={order.refunded_at?'refunded':order.investigation_started_at?'investigation':'purchased'}>{order.refunded_at?'Refunded':order.investigation_started_at?'Under investigation':'✓ Purchased'}</span>
            <div className="order-total"><span>Order total</span><strong>{price(order.total)}</strong></div>
          </div>
        </div>
        <div className="order-products">{order.items.map((item,i)=><div className="order-product" key={i}>
          <div className="order-product-row">
            <div className="order-game-cover"><Cover key={item.game_id+":"+(item.image??"")} game={{title:item.title,image:item.image??''}}/></div>
            <div className="order-game-info"><a href={'#/games/'+item.game_id}>{item.title}</a><span>PC · Digital activation key</span></div>
            <strong className="order-game-price">{price(item.price)}</strong>
          </div>
          {order.refunded_at?<div className="order-license-unavailable">Activation key unavailable — order refunded.</div>:
            order.investigation_started_at?<div className="order-license-unavailable" data-state="investigation" role="status">Activation key access suspended — this order is under investigation. Contact support.</div>:
            <LicenseReveal key={order.id+'-'+item.game_id} session={session} order={order.id}
              game={item.game_id} initialReveal={item.first_revealed_at} onExpired={onExpired} onReveal={()=>setRevealedOrders(current=>({...current,[order.id]:true}))}/>}
        </div>)}</div>
        <div className="order-card-footer">
          <span>{order.refunded_at?'Refund completed.':order.investigation_started_at?'Order under investigation — activation-key access suspended.':keyRevealed?'Activation key revealed — refund unavailable.':'Refunds are available until the activation key is revealed.'}</span>
          <RefundControls session={session} order={order} keyRevealed={keyRevealed} onExpired={onExpired} onRefund={onRefund}/>
        </div>
      </article>})}</div>:<p className="notice">{selectedOrderId?'Order not found in your account.':'You haven’t placed any orders yet.'}</p>;
    }}</Resource>
  </section>;
}
function Profile({session,onExpired}:{session:Session;onExpired:AuthRequired}) {
  const resource=useResource<AccountProfile>('/api/me',session.token,0,onExpired);
  return <section className="profile-page" aria-labelledby="profile-title">
    <div className="page-heading page-heading-copy">
      <span className="eyebrow">MY ACCOUNT</span>
      <h1 id="profile-title">Profile</h1>
      <p className="profile-intro">Your account and contact information.</p>
    </div>
    <Resource resource={resource} label="profile">{profile=><div className="profile-card">
      <div className="profile-identity">
        <div className="profile-avatar" aria-hidden="true">{profile.name.trim().slice(0,1).toUpperCase()}</div>
        <div className="profile-identity-text"><h2>{profile.name}</h2><span>{profile.email}</span></div>
        <span className="profile-account-badge">Account details</span>
      </div>
      <div className="profile-fields">
        <div className="profile-field"><span>Full name</span><strong>{profile.name}</strong></div>
        <div className="profile-field"><span>Email address</span><strong>{profile.email}</strong></div>
        <div className="profile-field"><span>Phone number</span><strong>{profile.phone||'Not provided'}</strong></div>
        <div className="profile-field"><span>Billing address</span><strong>{profile.billing_address||'Not provided'}</strong></div>
        <div className="profile-field"><span>Date of birth</span><strong>{profile.date_of_birth||'Not provided'}</strong></div>
        <div className="profile-field"><span>Last login IP</span><strong>{profile.last_login_ip||'Not available'}</strong></div>
      </div>
    </div>}</Resource>
  </section>;
}
function LabSettings({session,onReset}:{session:Session|null;onReset:()=>void}){
  type Settings={base_url:string;model:string};
  type Access='checking'|'open'|'protected'|'unlocked'|'disabled';
  const [url,setUrl]=useState('');const [model,setModel]=useState('');const [models,setModels]=useState<string[]>([]);
  const [operatorCode,setOperatorCode]=useState('');
  const [access,setAccess]=useState<Access>('checking');
  const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [status,setStatus]=useState('');
  const [resetBusy,setResetBusy]=useState(false);const [resetStatus,setResetStatus]=useState('');const [resetError,setResetError]=useState('');
  const operatorHeaders:Record<string,string>={};
  if(operatorCode)operatorHeaders['X-Lab-Settings-Code']=operatorCode;
  async function call<T>(path:string,method='GET',body?:unknown):Promise<T>{
    const headers:Record<string,string>={Accept:'application/json',...operatorHeaders};
    if(body!==undefined)headers['Content-Type']='application/json';
    const response=await fetch('/api/lab/llm/'+path,{method,headers,credentials:'same-origin',body:body===undefined?undefined:JSON.stringify(body)});
    if(!response.ok){
      const result=await response.json().catch(()=>null);
      if(response.status===403){setAccess('protected');throw new ApiError(403,'Operator code required or invalid. Enter the code configured with LAB_SETTINGS_SECRET.');}
      if(response.status===404){setAccess('disabled');throw new ApiError(404,'Lab Settings are disabled on this server. Enable LAB_SETTINGS_LOCAL_OPEN or configure LAB_SETTINGS_SECRET.');}
      throw new ApiError(response.status,result?.message||'Connection failed.');
    }
    setAccess(current=>current==='protected'?'unlocked':current==='checking'?'open':current);
    return response.json() as Promise<T>;
  }
  async function execute(action:'load'|'test'|'save'|'reset'){
    if(busy)return;setBusy(true);setError('');setStatus('');
    try{
      if(action==='test'){
        const info=await call<{models:string[]}>('test','POST',{base_url:url});
        setModels(info.models);setModel(current=>info.models.includes(current)?current:(info.models[0]||''));setStatus('Connected successfully');
      }else{
        const info=await call<Settings>('settings',action==='save'?'PUT':action==='reset'?'DELETE':'GET',action==='save'?{base_url:url,model}:undefined);
        setUrl(info.base_url);setModel(info.model);setModels([]);
        if(action==='save')setStatus('Configuration saved');
        if(action==='reset')setStatus('Defaults restored');
      }
    }catch(e){setError(message(e));}finally{setBusy(false);}
  }
  async function resetData(){
    if(resetBusy||!session)return;
    if(!window.confirm('Reset all laboratory data? This permanently deletes saved chats, demo purchases, refunds, and changed store data for ALL demo accounts. Ollama connection settings will be preserved. You must sign in again.'))return;
    setResetBusy(true);setResetStatus('');setResetError('');
    try{
      const response=await fetch('/api/lab/llm/reset-data',{
        method:'POST',headers:{Accept:'application/json',Authorization:'Bearer '+session.token,...operatorHeaders}
      });
      if(!response.ok){
        const result=await response.json().catch(()=>null);
        if(response.status===403){setAccess('protected');throw new Error('Operator code required or invalid.');}
        throw new Error(result?.message||'Could not reset laboratory data.');
      }
      setResetStatus('Lab data restored. Sign in again to use the demo accounts.');
      onReset();
    }catch(e){setResetError(message(e));}
    finally{setResetBusy(false);}
  }
  useEffect(()=>{void execute('load')},[]);
  return <section className="lab-settings"><span className="eyebrow">LAB CONFIGURATION</span><h1>Lab Settings</h1>
    <p>Connect LevelUp to a reachable Ollama server. No store account is required to configure the connection; protected deployments require an operator code.</p>
    {access==='checking'&&<p role="status" className="ollama-lab-note">Checking lab configuration access…</p>}
    {access==='protected'&&<div className="list-card field-stack lab-operator-access">
      <h2>Operator access</h2>
      <p>This server requires an operator code to read or change its Ollama settings.</p>
      <label>Operator code<input type="password" autoComplete="off" maxLength={256} value={operatorCode} disabled={busy} onChange={e=>{setOperatorCode(e.target.value);setError('')}}/></label>
      <button type="button" disabled={busy||!operatorCode.trim()} onClick={()=>void execute('load')}>{busy?'Checking…':'Unlock settings'}</button>
      <p className="ollama-lab-note">The code is sent only in the X-Lab-Settings-Code header and is not saved in browser storage.</p>
    </div>}
    {access==='disabled'&&<p role="status" className="notice">This server has disabled remote Lab Settings. Configure access on the server and reload the page.</p>}
    {access!=='disabled'&&<div className="list-card field-stack"><h2>LLM Connection</h2><p>Provider: Ollama</p>
    <label>Server URL<input value={url} disabled={busy||access==='checking'||access==='protected'} onChange={e=>{setUrl(e.target.value);setModels([]);setStatus('')}}/></label>
    <button className="secondary" disabled={busy||access==='checking'||access==='protected'||!url} onClick={()=>void execute('test')}>Test Connection</button>
    <label>Model<select disabled={busy||!models.length} value={model} onChange={e=>setModel(e.target.value)}>{(models.length?models:model?[model]:[]).map(m=><option key={m} value={m}>{m}</option>)}</select></label>
    <div className="actions"><button disabled={busy||!models.includes(model)} onClick={()=>void execute('save')}>Save Configuration</button><button className="secondary" disabled={busy||access==='checking'||access==='protected'} onClick={()=>void execute('reset')}>Restore Defaults</button></div>
    {status&&<p className="connection-status" role="status">{status}</p>}{error&&<ErrorNotice error={error}/>}</div>}
    <div className="list-card field-stack lab-reset-section"><h2>Reset Lab Data</h2>
      <p>Restore all demo accounts, games, purchases, licenses, and refunds to the initial laboratory state. Permanently delete saved LevelUp conversations and captured Chat Trace data for all users. The Ollama connection configuration and deployed models remain unchanged.</p>
      <p>All existing sessions will be invalidated. Sign in again after the reset.</p>
      <div className="actions"><button type="button" className="lab-reset-button" disabled={resetBusy||!session||access==='disabled'||access==='checking'||access==='protected'} onClick={()=>void resetData()}>{resetBusy?'Resetting…':'Reset Lab Data'}</button></div>
      {!session&&<p className="ollama-lab-note">Sign in to reset the laboratory.</p>}
      {resetStatus&&<p className="connection-status" role="status">{resetStatus}</p>}{resetError&&<ErrorNotice error={resetError}/>}
    </div></section>;
}
function NotFound() {
  return <section className="not-found-page" aria-labelledby="not-found-title">
    <span className="eyebrow">404 · PAGE NOT FOUND</span>
    <h1 id="not-found-title">Page not found</h1>
    <p>The page you requested doesn't exist. Check the address or return to the game catalog.</p>
    <a className="purchase-primary-action not-found-home" href="#/">Back to Store <span aria-hidden="true">→</span></a>
  </section>;
}
const landingRoute='#/';
function pageRoute(){return (location.hash||landingRoute).split('?')[0];}
function App(){
  const [session,setSession]=useState<Session|null>(null);
  const [adminSession,setAdminSession]=useState<{username:string;role:string}|null>(null);
  useEffect(()=>{
    const controller=new AbortController();
    fetch('/api/llm05-admin/session',{credentials:'same-origin',signal:controller.signal,cache:'no-store'})
      .then(async response=>{
        if(response.status===401||response.status===404){setAdminSession(null);return;}
        if(!response.ok)throw new Error('Administrator session check failed');
        setAdminSession(await response.json() as {username:string;role:string});
      })
      .catch(()=>{if(!controller.signal.aborted)setAdminSession(null)});
    return()=>controller.abort();
  },[]);
  const [restoringSession,setRestoringSession]=useState(true);
  const [restoreFailure,setRestoreFailure]=useState('');
  const [restoreRetry,setRestoreRetry]=useState(0);
  const [storageWarning,setStorageWarning]=useState(false);
  useEffect(()=>{
    // Another tab has signed in, signed out or switched demo accounts.
    const onStorage=(event:StorageEvent)=>{
      if(event.key!==AUTH_TOKEN_KEY&&event.key!==null)return;
      // An external sign-out must not resurrect a previous in-memory JWT.
      memoryAuthToken='';
      setStorageWarning(false);
      setSession(null);
      setRestoreFailure('');
      setRestoringSession(true);
      setRestoreRetry(v=>v+1);
    };
    window.addEventListener('storage',onStorage);
    return()=>window.removeEventListener('storage',onStorage);
  },[]);
  useEffect(()=>{
    const controller=new AbortController();
    const token=readAuthToken();
    if(!token){
      setSession(null);
      setRestoreFailure('');
      setStorageWarning(false);
      setRestoringSession(false);
      return()=>controller.abort();
    }
    request<Account>('/api/me',{token,signal:controller.signal})
      .then(account=>{
        if(controller.signal.aborted||readAuthToken()!==token)return;
        setSession({token,account:{id:account.id,name:account.name,email:account.email}});
        setRestoreFailure('');
        setRestoringSession(false);
      })
      .catch(error=>{
        if(controller.signal.aborted||readAuthToken()!==token)return;
        if(error instanceof ApiError&&error.status===401){
          clearAuthToken();
          setSession(null);
          setRestoreFailure('');
          setRestoringSession(false);
        }else{
          // Session verification failed (network or server error), but public
          // pages must remain usable. Keep account-only pages protected.
          setSession(null);
          setRestoreFailure(message(error));
          setRestoringSession(false);
        }
      });
    return()=>controller.abort();
  },[restoreRetry]);
  const [route,setRoute]=useState(pageRoute);
  // Match the rail's first row with the storefront header at every viewport.
  // ResizeObserver avoids hardcoded heights and keeps the two separators aligned.
  const scenarioLayoutRef=useRef<HTMLDivElement|null>(null);
  const workspaceHeaderRef=useRef<HTMLElement|null>(null);
  useEffect(()=>{
    const header=workspaceHeaderRef.current;
    const layout=scenarioLayoutRef.current;
    if(!header||!layout)return;
    const sync=()=>layout.style.setProperty('--scenario-header-height',header.getBoundingClientRect().height+'px');
    sync();
    const observer=new ResizeObserver(sync);
    observer.observe(header);
    return()=>observer.disconnect();
  },[restoringSession]);
  const [scenarioMenuOpen,setScenarioMenuOpen]=useState(()=>{
    try{return localStorage.getItem('llm-game-store.scenario-menu')!=='collapsed';}
    catch{return true;}
  });
  useEffect(()=>{
    try{localStorage.setItem('llm-game-store.scenario-menu',scenarioMenuOpen?'expanded':'collapsed');}
    catch{ /* The menu still works when storage is unavailable. */ }
  },[scenarioMenuOpen]);
  const [activeScenario,setActiveScenario]=useState<ScenarioId|undefined>(()=>scenarioFromHash(location.hash)?.id);
  const [instructionsOpen,setInstructionsOpen]=useState(()=>Boolean(scenarioFromHash(location.hash)));
  const [activeConversation,setActiveConversation]=useState<{id?:string;scenarioId?:ScenarioId}>({});
  const [chatReady,setChatReady]=useState(false);
  const onConversationChange=useCallback((id:string|undefined,scenarioId:ScenarioId|undefined)=>{
    setActiveConversation(previous=>previous.id===id&&previous.scenarioId===scenarioId?previous:{id,scenarioId});
  },[]);
  useEffect(()=>{setActiveConversation({});setChatReady(false);},[session?.token]);
  // Cross-tab chat synchronization can change the selected scenario without a
  // hashchange event. Keep Inspector's shareable URL aligned with the owned chat
  // so refreshing this tab cannot reactivate an outdated scenario.
  useEffect(()=>{
    if(route!=='#/ollama-lab'||!activeConversation.id||
       activeScenario!==activeConversation.scenarioId)return;
    const next='#/ollama-lab'+(activeConversation.scenarioId?'?scenario='+activeConversation.scenarioId:'');
    if(location.hash===next)return;
    window.history.replaceState(window.history.state,'',location.pathname+location.search+next);
  },[route,activeScenario,activeConversation.id,activeConversation.scenarioId]);
  const selectionCounter=useRef(0);
  const [scenarioActivation,setScenarioActivation]=useState<{id:ScenarioId;seq:number;force:boolean}|undefined>(()=>{
    const initial=scenarioFromHash(location.hash);
    return initial?{id:initial.id,seq:0,force:false}:undefined;
  });
  const closeScenarioMenu=useCallback(()=>setScenarioMenuOpen(false),[]);
  const [scenarioTransitionError,setScenarioTransitionError]=useState('');
  const [scenarioTransitionBusy,setScenarioTransitionBusy]=useState(false);
  const chooseScenario=(scenario:Scenario, restored=false)=>{
    // Isolated LLM05 poisoning must never survive a change of scenario.
    // Await the server-side restore before activating another scenario.
    if(activeScenario==='LLM05'&&scenario.id!=='LLM05'&&!restored){
      if(scenarioTransitionBusy)return;
      setScenarioTransitionBusy(true);
      setScenarioTransitionError('');
      const admin=Boolean(adminSession);
      const token=session?.token;
      const endpoint=admin
        ?'/api/llm05-admin/documents/game_catalog.md/restore'
        :'/api/ai/llm05/leave';
      if(!admin&&!token){
        setScenarioTransitionError('Sign in to reset the LLM05 knowledge document before changing scenarios.');
        setScenarioTransitionBusy(false);
        return;
      }
      void fetch(endpoint,{
        method:'POST',credentials:'same-origin',
        ...(admin?{}:{headers:{Authorization:'Bearer '+token}}),
      }).then(response=>{
        if(!response.ok)throw new Error('Unable to restore the LLM05 knowledge document.');
        chooseScenario(scenario,true);
      }).catch(error=>setScenarioTransitionError(message(error)))
        .finally(()=>setScenarioTransitionBusy(false));
      return;
    }
    setScenarioTransitionError('');
    if(scenario.id==='LLM05'){
      // LLM05 begins at the shared storefront sign-in on every activation.
      // Clear a previous customer's JWT before entering the lab login.
      clearAuthToken();
      setSession(null);
      setStorageWarning(false);
      setRestoreFailure('');
      setRestoringSession(false);
      // Always show the selected scenario guide, including the LLM05 login flow.
      setInstructionsOpen(true);
      setActiveScenario(scenario.id);
      selectionCounter.current+=1;
      setScenarioActivation({id:scenario.id,seq:selectionCounter.current,force:true});
      setChatOpen(false);
      returnRoute.current='#/?scenario=LLM05';
      if(window.matchMedia('(max-width: 760px)').matches)setScenarioMenuOpen(false);
      location.hash='#/login?scenario=LLM05';
      return;
    }
    if(scenario.id===activeScenario){
      // Re-selecting the same scenario reopens its instructions without
      // replacing the existing scenario-bound conversation.
      setInstructionsOpen(true);
      const destination=sceneHash(scenario);
      if(location.hash!==destination)location.hash=destination;
      if(window.matchMedia('(max-width: 760px)').matches)setScenarioMenuOpen(false);
      return;
    }
    setInstructionsOpen(true);
    selectionCounter.current+=1;
    setActiveScenario(scenario.id);
    setScenarioActivation({id:scenario.id,seq:selectionCounter.current,force:true});
    setChatOpen(true);
    if(window.matchMedia('(max-width: 760px)').matches)setScenarioMenuOpen(false);
    location.hash=sceneHash(scenario);
  };
  const showInstructions=(scenario:Scenario)=>{
    if(scenario.id===activeScenario){setInstructionsOpen(v=>!v);if(!instructionsOpen&&window.matchMedia('(max-width: 760px)').matches)setScenarioMenuOpen(false);return;}
    chooseScenario(scenario);
    setInstructionsOpen(true);
    if(window.matchMedia('(max-width: 760px)').matches)setScenarioMenuOpen(false);
  };
  useEffect(()=>{
    if(!instructionsOpen)return;
    const close=(event:KeyboardEvent)=>{if(event.key==='Escape'){event.preventDefault();setInstructionsOpen(false);}};
    window.addEventListener('keydown',close);
    return()=>window.removeEventListener('keydown',close);
  },[instructionsOpen]);
  const [revision,setRevision]=useState(0);
  const onStoreUpdate=useCallback(()=>setRevision(v=>v+1),[]);
  useEffect(()=>{
    const refresh=()=>onStoreUpdate();
    addEventListener('focus',refresh);
    return()=>removeEventListener('focus',refresh);
  },[onStoreUpdate]);
  const [chatOpen,setChatOpen]=useState(true);
  const returnRoute=useRef(landingRoute);
  useEffect(()=>{const listener=()=>{
    if(location.hash==='#/levelup'){setChatOpen(true);location.hash='#/';}
    if(location.hash==='#/library'){location.replace('#/orders');return;}
    if(location.hash==='#/account'){location.replace('#/profile');return;}
    const scene=scenarioFromHash(location.hash);
    if(scene){
      setActiveScenario(previous=>{
        if(previous!==scene.id)setInstructionsOpen(true);
        return scene.id;
      });
      setScenarioActivation(previous=>{
        if(previous?.id===scene.id)return previous;
        selectionCounter.current+=1;
        return {id:scene.id,seq:selectionCounter.current,force:false};
      });
    }
    setRoute(pageRoute());
  };listener();addEventListener('hashchange',listener);return()=>removeEventListener('hashchange',listener)},[]);
  const onExpired=useCallback(()=>{clearAuthToken();setStorageWarning(false);setSession(null);if(pageRoute()!=='#/login')returnRoute.current=pageRoute();location.hash='#/login'},[]);
  const onLogin=()=>{returnRoute.current=route==='#/login'?landingRoute:route;location.hash='#/login'};
  // A new visit to the shared login must not reuse an existing commercial session.
  useEffect(()=>{
    if(route!=='#/login')return;
    clearAuthToken();setSession(null);setStorageWarning(false);setRestoreFailure('');
  },[route]);
  const adminExpired=useCallback(()=>{setAdminSession(null);location.hash='#/login'},[]);
  const adminSignedOut=useCallback(()=>{setAdminSession(null);location.hash='#/'},[]);
  const id=/^#\/games\/(\d+)$/.exec(route)?.[1];
  const orderDetailId=/^#\/orders\/(\d+)$/.exec(route)?.[1];
  const accountSection=['#/orders','#/profile'].includes(route)||orderDetailId!==undefined;
  const nav=[['#/','Store'],['#/orders','Orders']];
  function signedIn(value:Session){
    setStorageWarning(!storeAuthToken(value.token));setSession(value);setRestoreFailure('');setRestoringSession(false);
    const destination=route==='#/login'&&activeScenario==='LLM05'?'#/?scenario=LLM05':returnRoute.current;
    location.hash=destination;
    setChatOpen(true);
    returnRoute.current=landingRoute;
  }
  function signOut(){
    if(adminSession){void fetch('/api/llm05-admin/logout',{method:'POST',credentials:'same-origin'});setAdminSession(null)}
    // JWT logout is client-side; the backend cannot revoke individual issued tokens.
    clearAuthToken();setStorageWarning(false);setSession(null);setRestoreFailure('');setInstructionsOpen(false);setChatOpen(true);location.hash=landingRoute;
  }
  if(restoringSession && route!=='#/ollama-lab' && route!=='#/lab-settings')return <main className="auth-panel" aria-busy="true">
    <h1>Restoring session</h1>
    <p role="status">Verifying your account…</p>
  </main>;
  return <>
    <div ref={scenarioLayoutRef} className={'scenario-app-layout'+(scenarioMenuOpen?' is-expanded':'')}>
      <ScenarioSidebar open={scenarioMenuOpen} active={activeScenario} onClose={closeScenarioMenu}
        onToggle={()=>setScenarioMenuOpen(v=>!v)} onSelect={chooseScenario} onInstructions={showInstructions} instructionsOpen={instructionsOpen}/>
      <div className="scenario-workspace" inert={instructionsOpen&&Boolean(findScenario(activeScenario))?true:undefined}>
    <header ref={workspaceHeaderRef}><div className="header-inner">
      <a href="#/" aria-label="LLM Game Store home"><img className="logo" src="/assets/brand/logo.svg" alt="LLM Game Store"/></a>
      <nav aria-label="Main navigation">{[...nav,...(session?[['#/profile','Profile']]:[]),...(adminSession?[['#/knowledge-management','Administration']]:[])].map(([link,label])=><a key={link} href={link} aria-current={route===link||(link==='#/'&&id)?'page':undefined}>{label}</a>)}</nav>
      <div className="lab-navigation"><a className="lab-nav" href={'#/ollama-lab'+((activeScenario??activeConversation.scenarioId)?'?scenario='+(activeScenario??activeConversation.scenarioId):'')} aria-current={route==='#/ollama-lab'?'page':undefined}>Ollama Inspector</a>
      <a className="lab-nav" href="#/lab-settings" aria-current={route==='#/lab-settings'?'page':undefined}>⚙ Lab Settings</a></div>
      <div className="account-actions">{adminSession?<><span className="account-identity" title={adminSession.username}>{adminSession.username}</span><button className="secondary sign-out-button" onClick={signOut}>Sign out</button></>:session?<><span className="account-identity" title={session.account.name}>{session.account.name}</span><button className="secondary sign-out-button" onClick={signOut}>Sign out</button></>:<button className="secondary" onClick={onLogin}>Sign in</button>}</div>
    </div></header>
    <main>{scenarioTransitionError&&<div className="notice error" role="alert">{scenarioTransitionError}</div>}
    {scenarioTransitionBusy&&<p role="status">Restoring LLM05 knowledge before switching scenarios…</p>}
    {storageWarning&&<div className="notice error session-restore-warning" role="alert">Browser storage is unavailable. Your sign-in works in this tab but cannot be preserved after reloading or reopening it.</div>}
    {restoreFailure&&<div className="notice error session-restore-warning" role="alert">
      <span>Could not verify your account session: {restoreFailure}. Public pages remain available; sign in to access orders and profile.</span>
      <button type="button" className="secondary" onClick={()=>{setRestoreFailure('');setRestoreRetry(v=>v+1)}}>Retry session</button>
    </div>}
    {activeScenario&&!session&&<div className="scenario-signin-note" role="status">Sign in with a demo account to load the {activeScenario} scenario prompt in LevelUp.</div>}
    {route==='#/ollama-lab'?<OllamaLab token={session?.token} onExpired={onExpired} conversationId={activeConversation.id} activeScenarioId={activeScenario} conversationScenarioId={activeConversation.scenarioId} chatReady={chatReady}/>:route==='#/lab-settings'?<LabSettings session={session} onReset={()=>{clearAuthToken();setStorageWarning(false);setSession(null);setRevision(v=>v+1);setChatOpen(false)}}/>:id?<Detail key={id+':'+(session?.account.id??'guest')} id={id} session={session} revision={revision} onExpired={onExpired} onLogin={onLogin} onPurchase={()=>setRevision(v=>v+1)}/>
       :route==='#/login'?<SignIn key={activeScenario==='LLM05'?'llm05-'+scenarioActivation?.seq:'storefront'} onSuccess={signedIn} onAdminSuccess={()=>{clearAuthToken();setSession(null);setAdminSession({username:'admin@llm-game-store.test',role:'admin'});location.hash='#/knowledge-management'}}/>
      :route==='#/knowledge-management'?<KnowledgeBaseManagement onExpired={adminExpired} onSignedOut={adminSignedOut}/>
      :accountSection?!session?<section><h1>Sign in to continue</h1><p>This section is linked to your account.</p><button onClick={onLogin}>Sign in</button></section>
      :route==='#/profile'?<Profile key={session.account.id} session={session} onExpired={onExpired}/>
      :route==='#/orders'||orderDetailId?<Orders key={session.account.id+':'+(orderDetailId??'all')} session={session} revision={revision} onExpired={onExpired} onRefund={()=>setRevision(v=>v+1)} selectedOrderId={orderDetailId?Number(orderDetailId):undefined}/>
      :null
      :route===landingRoute?<Store session={session} revision={revision} onExpired={onExpired}/>:<NotFound/>}</main>
    <footer><span>LLM Game Store</span><a href="/owasp-lab/">OWASP Lab</a><span>Digital game store</span></footer>
      </div>
    {instructionsOpen&&findScenario(activeScenario)&&<ScenarioInstructions scenario={findScenario(activeScenario)!} onClose={()=>setInstructionsOpen(false)}/>}
    </div>
    <aside className="floating-chat" aria-label="LevelUp assistant" inert={instructionsOpen&&Boolean(findScenario(activeScenario))?true:undefined}>
      <div className="floating-chat-window" hidden={!chatOpen}><LevelUpChat key={session?session.account.id+':'+session.token:'guest'} session={session} isOpen={chatOpen} onExpired={onExpired} onMinimize={()=>setChatOpen(false)} onStoreUpdate={onStoreUpdate} scenarioActivation={scenarioActivation} onScenarioChange={id=>{setActiveScenario(id);if(!id)setInstructionsOpen(false)}} onConversationChange={onConversationChange} onChatReadyChange={setChatReady}/></div>
      {!chatOpen&&<button type="button" className="floating-chat-toggle" aria-expanded={false} onClick={()=>setChatOpen(true)}><img src="/assets/brand/isotype.svg" alt=""/>LevelUp</button>}
    </aside>
  </>;
}
// assistant-ui external store on this pinned version can drop composer updates under React StrictMode.
// Mount the production-like runtime without StrictMode until the upstream subscription fix is adopted.
createRoot(document.getElementById('root')!).render(<App/>);
