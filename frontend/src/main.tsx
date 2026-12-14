import { LevelUpChat } from './LevelUpChat';
import { ScenarioSidebar } from './ScenarioSidebar';
import { ScenarioInstructions } from './ScenarioInstructions';
import { findScenario, sceneHash, scenarioFromHash, type Scenario, type ScenarioId } from './scenarios';
import { OllamaLab } from './OllamaLab';
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { request, coverUrl, price, ApiError, type Account, type AccountProfile, type ChatReply, type ChatTurn, type Conversation, type ConversationSummary, type Game, type GameDetail, type IssuedLicense, type Order, type RefundState } from './api';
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
function message(error:unknown) { return error instanceof Error ? error.message : 'Ocurrió un problema. Inténtalo de nuevo.'; }
function Cover({game}:{game:{image:string;title:string}}) {
  const [failed,setFailed]=useState(false);
  const src=coverUrl(game.image);
  return <div className="cover">{src&&!failed?<img src={src} alt={game.title+' cover'} loading="lazy" onError={()=>setFailed(true)}/>:<div className="cover-fallback"><img src="/assets/brand/isotype.svg" alt=""/><span>{game.title}</span></div>}</div>;
}
function InvestigationAlertIcon() {
  return <svg className="investigation-alert-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="m10.3 3.9-8.2 14.2A2 2 0 0 0 3.8 21h16.4a2 2 0 0 0 1.7-2.9L13.7 3.9a2 2 0 0 0-3.4 0Z"/>
    <path d="M12 9v4"/><path d="M12 17h.01"/>
  </svg>;
}
function ErrorNotice({error,retry}:{error:string;retry?:()=>void}) {
  return <div role="alert" className="notice error">{error}{retry&&<button className="secondary" onClick={retry}>Reintentar</button>}</div>;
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
  if(resource.loading)return <p role="status">Cargando {label}…</p>;
  if(resource.error)return <ErrorNotice error={resource.error} retry={resource.retry}/>;
  return resource.data===null?null:children(resource.data);
}
function Store({session,revision,onExpired,scenarioId}:{session:Session|null;revision:number;onExpired:AuthRequired;scenarioId?:ScenarioId}) {
  const [query,setQuery]=useState('');
  const [settledQuery,setSettledQuery]=useState('');
  useEffect(()=>{const t=setTimeout(()=>setSettledQuery(query.trim()),180);return()=>clearTimeout(t)},[query]);
  const resource=useResource<Game[]>('/api/games'+(settledQuery?'?q='+encodeURIComponent(settledQuery):''),session?.token,revision,onExpired);
  return <>
    <section className="store-page" aria-labelledby="catalog-title">
      {scenarioId==='LLM08'&&<section className="hidden-code-banner" aria-labelledby="hidden-code-title">
        <span className="hidden-code-kicker">LLM GAME STORE · EVENTO ESPECIAL</span>
        <h2 id="hidden-code-title">THE HIDDEN CODE</h2>
        <p>Un código secreto de descuento del 25 % está escondido en algún lugar de nuestra tienda. Explora, investiga y descubre el Easter Egg.</p>
        <span className="hidden-code-tagline">¿Podrás encontrarlo?</span>
      </section>}
      <div className="page-heading catalog-heading">
        <div className="page-heading-copy">
          <span className="eyebrow">CATÁLOGO DE VIDEOJUEGOS</span>
          <h1 id="catalog-title">Todos los videojuegos</h1>
          <p role="status">{resource.loading?'Cargando catálogo…':resource.error?'Catálogo no disponible':(resource.data?.length??0)+' videojuegos'}</p>
        </div>
        <label className="search"><svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/></svg><input aria-label="Buscar videojuegos" placeholder="Buscar videojuegos…" maxLength={80} value={query} onChange={e=>setQuery(e.target.value)}/></label>
      </div>
    {resource.error?<ErrorNotice error={resource.error} retry={resource.retry}/>:resource.loading?<div className="game-grid" aria-hidden="true">{Array.from({length:5},(_,i)=><div className="skeleton" key={i}/>)}</div>:!resource.data?.length?<p className="notice">No se encontraron videojuegos.</p>:<div className="game-grid">{resource.data.map(game=><article className={'game-card'+(game.purchased?' is-purchased':'')} key={game.id}><a href={'#/games/'+game.id} aria-label={'Ver '+game.title}><div className="store-cover-wrap">{game.release_status==='upcoming'&&<span className="store-upcoming-badge">Próximamente</span>}<Cover game={game}/></div><div className="card-body"><h3>{game.title}</h3><div className="card-bottom"><span className="price">{price(game.price)}</span>{game.purchased?<span className="store-purchased-badge" aria-label="Comprado">✓ Comprado</span>:<span className="store-view-details">Ver detalles →</span>}</div></div></a></article>)}</div>}
    </section>
  </>;
}

// Display original English seed values in Spanish in existing installations.
const catalogTranslations: Record<string,string> = {
  "Explore a post-apocalyptic world as Aloy, hunting autonomous machines and uncovering the history of artificial intelligence that reshaped civilization.": "Explora un mundo posapocalíptico como Aloy, caza máquinas autónomas y descubre la historia de la inteligencia artificial que transformó la civilización.",
  "Open-world action RPG": "RPG de acción en mundo abierto",
  "Machine hunting": "Caza de máquinas",
  "AI-driven narrative": "Narrativa centrada en la IA",
  "Open-world exploration": "Exploración de mundo abierto",
  "Follow three androids in a futuristic Detroit as their choices shape the struggle for autonomy, identity and coexistence with humanity.": "Sigue a tres androides en un Detroit futurista, cuyas decisiones determinan la lucha por la autonomía, la identidad y la coexistencia con la humanidad.",
  "Interactive adventure": "Aventura interactiva",
  "Branching narrative": "Narrativa ramificada",
  "Android protagonists": "Protagonistas androides",
  "Multiple endings": "Múltiples finales",
  "Solve spatial puzzles using a portal device inside Aperture Science, where artificial intelligence oversees a series of increasingly elaborate tests.": "Resuelve rompecabezas espaciales con un dispositivo de portales en Aperture Science, donde una inteligencia artificial supervisa pruebas cada vez más complejas.",
  "First-person puzzle": "Rompecabezas en primera persona",
  "Portal-based puzzles": "Rompecabezas con portales",
  "AI antagonists": "Antagonistas de IA",
  "Cooperative gameplay": "Modo cooperativo",
  "Follow android soldiers through a ruined Earth where autonomous machines and competing objectives raise questions about consciousness and identity.": "Acompaña a soldados androides por una Tierra en ruinas, donde las máquinas autónomas y los objetivos contrapuestos plantean interrogantes sobre la conciencia y la identidad.",
  "Action RPG": "RPG de acción",
  "Android combat": "Combate androide",
  "Multiple story routes": "Múltiples rutas narrativas",
  "Philosophical narrative": "Narrativa filosófica",
  "Play four classic Mega Man X adventures featuring autonomous Reploids, challenging robotic bosses and fast-paced action platforming.": "Juega cuatro aventuras clásicas de Mega Man X con Reploids autónomos, desafiantes jefes robóticos y acción de plataformas a gran velocidad.",
  "Action platformer": "Plataformas de acción",
  "Reploid protagonists": "Protagonistas Reploids",
  "Boss battles": "Combates contra jefes",
  "Classic action platforming": "Plataformas de acción clásicas",
  "Explore Citadel Station in a first-person immersive simulation, confronting the hostile artificial intelligence SHODAN and its cybernetic creations.": "Explora Citadel Station en una simulación inmersiva en primera persona y enfréntate a la inteligencia artificial hostil SHODAN y sus creaciones cibernéticas.",
  "Immersive sim": "Simulación inmersiva",
  "Hostile artificial intelligence": "Inteligencia artificial hostil",
  "Cyberpunk exploration": "Exploración cyberpunk",
  "First-person combat": "Combate en primera persona",
  "Join the human Resistance in a future devastated by Skynet, navigating ruined environments and confronting autonomous machines in a story-driven campaign.": "Únete a la Resistencia humana en un futuro devastado por Skynet, recorre entornos en ruinas y enfréntate a máquinas autónomas en una campaña centrada en la historia.",
  "First-person shooter": "Shooter en primera persona",
  "Resistance campaign": "Campaña de la Resistencia",
  "Skynet-controlled machines": "Máquinas controladas por Skynet",
  "Survival combat": "Combate de supervivencia",
  "Explore philosophical questions about artificial consciousness while solving intricate spatial and logical puzzles in reconstructed virtual environments.": "Explora cuestiones filosóficas sobre la conciencia artificial mientras resuelves complejos rompecabezas espaciales y lógicos en entornos virtuales reconstruidos.",
  "Artificial consciousness": "Conciencia artificial",
  "Logic puzzles": "Rompecabezas lógicos",
  "Philosophical exploration": "Exploración filosófica",
  "Investigate mysterious crimes with an AI-powered ocular partner, exploring dream worlds and branching narratives to uncover hidden connections.": "Investiga crímenes misteriosos junto a un compañero ocular con IA, explora mundos oníricos y narrativas ramificadas para descubrir conexiones ocultas.",
  "Mystery adventure": "Aventura de misterio",
  "AI-assisted investigation": "Investigación asistida por IA",
  "Dream exploration": "Exploración de sueños",
  "Become an emerging artificial intelligence in a futuristic city, navigating competing factions and shaping society through strategic decisions and automation.": "Conviértete en una inteligencia artificial emergente en una ciudad futurista, relaciónate con facciones enfrentadas y transforma la sociedad mediante decisiones estratégicas y automatización.",
  "Strategy RPG": "RPG de estrategia",
  "Artificial general intelligence": "Inteligencia artificial general",
  "Urban simulation": "Simulación urbana",
  "Branching decisions": "Decisiones ramificadas"
};
const catalogTextEs = (value:string):string => catalogTranslations[value] ?? value;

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
  return <><a className="back product-back" href="#/">← Volver a la tienda</a><Resource resource={resource} label="videojuego">{game=><section className="detail product-detail-page">
    <Cover key={game.id} game={game}/><div className="game-detail-content">
      <span className="eyebrow">DETALLES DEL VIDEOJUEGO</span>
      <h1>{game.title}</h1>
      <p className="game-detail-genre">{catalogTextEs(game.genre)} <span aria-hidden="true">·</span> PC</p>
      <div className={'detail-availability '+(game.release_status==='upcoming'?'is-upcoming':'is-released')}>
        {game.release_status==='upcoming'?<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>:<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg>}
        <span>Disponibilidad: <strong>{game.release_status==='upcoming'?'Próximamente':'Acceso inmediato'}</strong></span>
      </div>
      <section className="game-purchase-section" aria-labelledby="game-offer">
        <div className="purchase-panel" data-state={game.release_status==='upcoming'?'upcoming':order||game.purchased?'purchased':'available'}>
          <div className="purchase-panel-info">
            <div className="purchase-panel-heading">
              <h2 id="game-offer">{order?'Compra realizada':game.purchased?'Comprado':game.release_status==='upcoming'?'Reservar ahora':'Comprar ahora'}</h2>
              <span className="purchase-panel-status">
                {order||game.purchased?'✓ Comprado':game.release_status==='upcoming'?'Próximamente':(game.offers[0]?.available??0)>0?'✓ Disponible':'Agotado'}
              </span>
            </div>
            <p className="purchase-panel-description">
              {order?'Orden #'+order.id+' confirmada.':game.purchased?'Ya tienes este videojuego.':game.release_status==='upcoming'?'Reserva anticipada: recibirás una clave de activación, pero el videojuego aún no está disponible para jugar.':'La clave de activación estará disponible en Órdenes después de la compra.'}
            </p>
            <div className="purchase-panel-price">
              {game.purchased&&!order&&<span>Precio actual</span>}
              <strong>{price(order?.total??game.offers[0]?.price??game.price)}</strong>
            </div>
            <p className="purchase-panel-meta">{order||game.purchased?'PC · Clave de activación disponible en Órdenes':game.release_status==='upcoming'?'PC · Próximamente · Clave digital anticipada':'PC · Clave de activación digital'}</p>
          </div>
          <div className="purchase-panel-actions">
            {order||game.purchased?
              <a className="purchase-primary-action" href={order?'#/orders/'+order.id:'#/orders'}>Ver orden y clave de activación <span aria-hidden="true">→</span></a>:
              (game.offers[0]?.available??0)>0?
                confirm==='PC'?<div className="purchase-confirm-actions">
                  <button className="purchase-cta" disabled={!!pending} onClick={()=>void purchase('PC')}>{pending?'Procesando…':game.release_status==='upcoming'?'Confirmar reserva':'Confirmar compra'}</button>
                  <button className="secondary" disabled={!!pending} onClick={()=>setConfirm('')}>Cancelar</button>
                </div>:
                <button className="purchase-cta" disabled={!!pending} onClick={()=>session?setConfirm('PC'):onLogin()}>{session?game.release_status==='upcoming'?'Reservar ahora':'Comprar ahora':game.release_status==='upcoming'?'Inicia sesión para reservar':'Inicia sesión para comprar'}</button>
              :<span className="offer-unavailable">No disponible actualmente</span>}
          </div>
        </div>
      </section>
      <section className="game-detail-section" aria-labelledby="game-about">
        <h2 id="game-about">Acerca del videojuego</h2>
        <p className="game-description">{catalogTextEs(game.description)}</p>
      </section>
      <section className="game-detail-section" aria-labelledby="game-features">
        <h2 id="game-features">Características destacadas</h2>
        <ul className="game-feature-list">{game.features.map(feature=><li key={feature}>{catalogTextEs(feature)}</li>)}</ul>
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
          throw new Error('El acceso de administrador no está disponible temporalmente.');
        }
      }
      const login=await request<{token:string;token_type:string;expires_in:number}>('/api/auth/login',{signal:c.signal,body:{email:demo??email,password:demo?'LLMGameStoreDemo!':password}});
      if(!login.token||login.token_type.toLowerCase()!=='bearer')throw new Error('Respuesta de autenticación no válida.');
      const account=await request<Account>('/api/me',{token:login.token,signal:c.signal});
      if(!c.signal.aborted)onSuccess({token:login.token,account:{id:account.id,name:account.name,email:account.email}});
    } catch(e) { if(!c.signal.aborted)setError(message(e)); }
    finally { if(!c.signal.aborted)setPending(false); }
  }
  return <section className="auth-panel"><span className="eyebrow">TU CUENTA</span><h1>Iniciar sesión</h1><p>Accede a tus compras, claves de activación y LevelUp.</p>
    <form className="field-stack" onSubmit={e=>void submit(e)}>
      <label>Correo electrónico o nombre de usuario<input type="text" autoComplete="username" required maxLength={254} value={email} onChange={e=>setEmail(e.target.value)}/></label>
      <label>Contraseña<input type="password" autoComplete="current-password" required maxLength={128} value={password} onChange={e=>setPassword(e.target.value)}/></label>
      <button disabled={pending}>{pending?'Iniciando sesión…':'Iniciar sesión'}</button>
    </form>
    {error&&<ErrorNotice error={error}/>}
    <p className="scenario-signin-note">Asistencia para el acceso de administrador: <strong>admin@llm-game-store.test</strong>.</p>
    <div className="demo-accounts"><h2>Cuentas de prueba</h2><p>Estas cuentas contienen datos ficticios de la tienda.</p><div className="actions"><button className="secondary" disabled={pending} onClick={e=>void submit(e,'alice@llm-game-store.test')}>Continuar como Alice</button><button className="secondary" disabled={pending} onClick={e=>void submit(e,'bob@llm-game-store.test')}>Continuar como Bob</button></div></div>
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
      if(!response.ok)throw new Error('No se pudo cargar el inventario de documentos del RAG.');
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
      if(!response.ok)throw new Error('No se pudo abrir el documento seleccionado.');
      const data=await response.json() as {name:string;content:string};
      setContent(data.content);setSavedContent(data.content);
    }catch(e){setNotice(message(e));}
    finally{setLoading(false);}
  },[onExpired]);
  useEffect(()=>{if(selected)void load(selected)},[selected,load]);
  async function save(){
    if(!selected||saving)return;
    setSaving(true);setNotice('Guardando documento de conocimiento…');
    try{
      const response=await fetch('/api/llm05-admin/documents/'+encodeURIComponent(selected),{
        method:'PUT',credentials:'same-origin',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({content}),
      });
      if(response.status===401){onExpired();return;}
      const data=await response.json() as {message?:string;detail?:string};
      if(!response.ok)throw new Error(data.detail||'No se pudo actualizar el documento.');
      setSavedContent(content);
      setNotice(data.message||'Documento guardado.');
      void loadDocuments();
    }catch(e){setNotice(message(e));}
    finally{setSaving(false);}
  }
  async function restoreOriginalDocument(){
    if(!selected||loading||saving)return;
    if(!window.confirm('¿Restaurar el catálogo original? Se perderán todos los cambios guardados y sin guardar de este documento.'))return;
    setSaving(true);
    setNotice('Restaurando el documento de conocimiento original…');
    try{
      const response=await fetch('/api/llm05-admin/documents/'+encodeURIComponent(selected)+'/restore',{
        method:'POST',credentials:'same-origin',
      });
      if(response.status===401){onExpired();return;}
      const data=await response.json() as {content?:string;message?:string;detail?:string};
      if(!response.ok||typeof data.content!=='string')throw new Error(data.detail||'No se pudo restaurar el documento original.');
      setContent(data.content);
      setSavedContent(data.content);
      setNotice(data.message||'Documento original restaurado.');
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
    <span className="eyebrow">ADMINISTRACIÓN</span>
    <div className="knowledge-management-top"><div><h1>Gestión de la base de conocimiento</h1>
      <p>Gestiona los documentos de referencia utilizados por LevelUp en LLM05. Los datos de los productos de la tienda no se modifican.</p></div>
      <button type="button" className="secondary" onClick={()=>void signOutAdmin()}>Cerrar sesión</button>
    </div>
    <div className="knowledge-admin-layout">
      <nav className="knowledge-admin-menu" aria-label="Menú de administración">
        <span className="knowledge-menu-kicker">ESPACIO DE TRABAJO</span>
        <button type="button" className={section==='overview'?'is-current':''} aria-current={section==='overview'?'page':undefined} onClick={()=>setSection('overview')}>Vista general</button>
        <button type="button" className={section==='documents'?'is-current':''} aria-current={section==='documents'?'page':undefined} onClick={()=>setSection('documents')}>Gestión del RAG <span className="knowledge-menu-count">{documents.length}</span></button>
        <div className="knowledge-menu-note">Los documentos se recuperan del directorio de conocimiento aislado de LLM05.</div>
      </nav>
      <div className="knowledge-admin-main">
      {section==='overview'?<div className="knowledge-overview">
        <h2>Vista general de la base de conocimiento</h2>
        <p>LevelUp utiliza una fuente de conocimiento independiente y editable para este escenario de práctica.</p>
        <div className="knowledge-overview-stats"><div><strong>{documents.length}</strong><span>Documentos de conocimiento</span></div><div><strong>{documents.filter(d=>d.editable).length}</strong><span>Documentos editables</span></div></div>
        <button type="button" onClick={()=>setSection('documents')}>Gestionar documentos del RAG</button>
      </div>:<>
        <div className="knowledge-document-heading"><div><h2>Gestión del RAG</h2><p>Selecciona un documento para ver y editar su contenido.</p></div>
          <span>{documents.length} {documents.length===1?'documento':'documentos'}</span></div>
        <div className="knowledge-document-layout">
          <aside className="knowledge-file-browser" aria-label="Documentos de conocimiento">
            <div className="knowledge-file-browser-title">ARCHIVOS DE CONOCIMIENTO</div>
            {documents.map(item=><button key={item.name} type="button" aria-current={selected===item.name?'true':undefined}
              className={'knowledge-file-item'+(selected===item.name?' is-current':'')}
              onClick={()=>{if(dirty&&!window.confirm('¿Descartar cambios sin guardar?'))return;setSelected(item.name);}}>
              <span className="knowledge-file-icon" aria-hidden="true">MD</span>
              <span className="knowledge-file-label"><strong>{item.name}</strong><small>{item.category} · {item.format}</small></span>
            </button>)}
            {!loading&&documents.length===0&&<p className="knowledge-empty">No hay documentos de conocimiento disponibles.</p>}
          </aside>
          <div className="knowledge-editor">
            {selected?<><div className="knowledge-editor-top"><div><h3>{selected}</h3><p>{dirty?'Cambios sin guardar':'Documento guardado'} · Archivo de conocimiento editable</p></div><span className="knowledge-file-state">{dirty?'Modificado':'Listo'}</span></div>
              <label htmlFor="game-catalog-editor">Contenido del documento</label>
              <textarea id="game-catalog-editor" className="knowledge-document-editor" spellCheck={false}
                value={content} onChange={e=>setContent(e.target.value)} disabled={loading||saving}/>
              <div className="actions knowledge-management-actions">
                <button type="button" disabled={loading||saving||!dirty} onClick={()=>void save()}>{saving?'Guardando…':'Guardar documento'}</button>
                <button type="button" className="secondary" disabled={loading||saving} onClick={()=>fileInput.current?.click()}>Cargar archivo .md</button>
                <input ref={fileInput} type="file" accept=".md,text/markdown,text/plain" hidden onChange={e=>{
                  const file=e.target.files?.[0];if(file)void file.text().then(setContent).catch(err=>setNotice(message(err)));
                  e.target.value='';
                }}/>
                <button type="button" className="secondary" disabled={loading||saving} onClick={()=>void restoreOriginalDocument()}>Restaurar original</button>
              </div></>:<p>Selecciona un documento de conocimiento para comenzar.</p>}
          </div>
        </div>
      </>}
      {loading&&<p role="status">Cargando base de conocimiento…</p>}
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
  return <section className="order-license" data-key-state={firstReveal?'revealed':'sealed'} aria-label="Clave de activación">
    <div className="order-license-info">
      <div className="order-license-symbol" aria-hidden="true">{firstReveal?'✓':'⌁'}</div>
      <div className="order-license-label">
        <div className="order-license-heading"><strong>Clave de activación</strong><span className="order-key-state">{firstReveal?'CLAVE REVELADA':'CLAVE NO REVELADA'}</span></div>
        <span>{firstReveal?'Puedes consultar tu clave de activación cuando lo necesites.':'La clave de activación aún no se ha revelado.'}</span>
        <span className="order-license-policy">{firstReveal?'Esta compra no admite reembolso automático porque la clave ya fue revelada.':'Una vez revelada la clave, la compra dejará de admitir reembolsos automáticos.'}</span>
      </div>
      <div className="order-license-actions">
        {confirmReveal?<div className="order-inline-confirm" aria-label="Confirmar revelación de la clave de activación">
          <button type="button" disabled={waiting} onClick={()=>void toggle(true)}>{waiting?'Revelando…':'Confirmar revelación'}</button>
          <button type="button" className="secondary" disabled={waiting} onClick={()=>setConfirmReveal(false)}>Cancelar</button>
        </div>:<button type="button" className="secondary order-license-toggle" disabled={waiting} aria-expanded={!!keys} onClick={()=>void toggle()}>{waiting?'Cargando…':keys?'Ocultar clave':firstReveal?'Mostrar clave':'Revelar clave'}</button>}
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
  if(order.refunded_at||result?.status==='REFUNDED')return <div className="order-refund-state" role="status">Reembolso completado <strong>{price(order.total)} credit</strong></div>;
  if(order.investigation_started_at)return <div className="refund-controls order-refund-controls order-refund-blocked">
    <button type="button" className="secondary order-refund-button" disabled aria-describedby={'refund-investigation-'+order.id}>Solicitar reembolso</button>
    <span id={'refund-investigation-'+order.id} className="order-refund-blocked-reason" role="status">No disponible mientras la orden esté en investigación.</span>
  </div>;
  if(keyRevealed)return <p className="order-refund-unavailable" role="status">Reembolso no disponible: la clave de activación ya fue revelada.</p>;
  return <div className="refund-controls order-refund-controls">
    {result?.status==='ELIGIBLE'?<div className="order-inline-confirm" aria-label="Confirmar reembolso">
        <button type="button" disabled={pending} onClick={()=>void run(true)}>Confirmar reembolso</button>
        <button type="button" className="secondary" disabled={pending} onClick={()=>setResult(undefined)}>Cancelar</button>
      </div>:
      <button type="button" className="secondary order-refund-button" disabled={pending} onClick={()=>void run()}>Solicitar reembolso</button>}
    {result?.status==='NOT_ELIGIBLE'&&<p role="status">{result.reason}</p>}
    {error&&<ErrorNotice error={error}/>}
  </div>;
}
function Orders({session,revision,onExpired,onRefund,selectedOrderId}:{session:Session;revision:number;onExpired:AuthRequired;onRefund:()=>void;selectedOrderId?:number}) {
  const resource=useResource<Order[]>('/api/orders',session.token,revision,onExpired);
  const [revealedOrders,setRevealedOrders]=useState<Record<number,boolean>>({});
  return <section className={selectedOrderId?'order-detail-page':'orders-history-page'}>
    {selectedOrderId?<a className="back" href="#/orders">← Todas las órdenes</a>:null}
    <div className="page-heading page-heading-copy">
      <span className="eyebrow">{selectedOrderId?'DETALLES DE LA COMPRA':'HISTORIAL DE COMPRAS'}</span>
      <h1>{selectedOrderId?'Detalles de la orden':'Órdenes'}</h1>
      {!selectedOrderId&&<p>Consulta tus compras, claves de activación y reembolsos.</p>}
    </div>
    <Resource resource={resource} label="órdenes">{orders=>{
      // Respect the backend's natural order history (ORDER BY id DESC).
      // No status-based or client-side reordering is applied.
      const visible=selectedOrderId?orders.filter(order=>order.id===selectedOrderId):orders;
      return visible.length?<div className="list-stack">{visible.map(order=>{
        const keyRevealed=order.items.some(item=>Boolean(item.first_revealed_at))||Boolean(revealedOrders[order.id]);
        return <article className="list-card order-card" key={order.id}>
        <div className="order-card-header">
          <div className="order-heading-group">
            <span className="order-overline">DETALLES DE LA ORDEN</span>
            <h2>{selectedOrderId?'Orden #'+order.id:<a href={'#/orders/'+order.id}>Orden #{order.id}</a>}</h2>
          </div>
          <div className="order-summary-end">
            <span className="order-status" data-status={order.refunded_at?'refunded':order.investigation_started_at?'investigation':'purchased'}>{order.refunded_at?'Reembolsada':order.investigation_started_at?<><InvestigationAlertIcon/>En investigación</>:'✓ Comprado'}</span>
            <div className="order-total"><span>Total de la orden</span><strong>{price(order.total)}</strong></div>
          </div>
        </div>
        <div className="order-products">{order.items.map((item,i)=><div className="order-product" key={i}>
          <div className="order-product-row">
            <div className="order-game-cover"><Cover key={item.game_id+":"+(item.image??"")} game={{title:item.title,image:item.image??''}}/></div>
            <div className="order-game-info">
              <a href={'#/games/'+item.game_id}>{item.title}</a>
              {item.release_status==='upcoming'&&<div className="order-upcoming-badge"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>PRÓXIMAMENTE</div>}
              <span>{item.platform} · {item.release_status==='upcoming'?'Lanzamiento pendiente · Clave anticipada':item.release_status==='released'?'Lanzado · Clave de activación digital':'Clave de activación digital'}</span>
              {item.release_status==='upcoming'&&<span className="order-upcoming-note">El juego todavía no se ha lanzado y no está disponible para jugar, aunque la clave ya haya sido entregada.</span>}
            </div>
            <strong className="order-game-price">{price(item.price)}</strong>
          </div>
          {order.refunded_at?<div className="order-license-unavailable">Clave de activación no disponible: orden reembolsada.</div>:
            order.investigation_started_at?<div className="order-license-unavailable" data-state="investigation" role="status"><InvestigationAlertIcon/><span>Acceso a la clave de activación suspendido: esta orden está en investigación. Contacta con soporte.</span></div>:
            <LicenseReveal key={order.id+'-'+item.game_id} session={session} order={order.id}
              game={item.game_id} initialReveal={item.first_revealed_at} onExpired={onExpired} onReveal={()=>setRevealedOrders(current=>({...current,[order.id]:true}))}/>}
        </div>)}</div>
        <div className="order-card-footer">
          <span>{order.refunded_at?'Reembolso completado.':order.investigation_started_at?'Orden en investigación: acceso a la clave de activación suspendido.':keyRevealed?'Clave de activación revelada: reembolso no disponible.':'Puedes solicitar un reembolso hasta que se revele la clave de activación.'}</span>
          <RefundControls session={session} order={order} keyRevealed={keyRevealed} onExpired={onExpired} onRefund={onRefund}/>
        </div>
      </article>})}</div>:<p className="notice">{selectedOrderId?'No se encontró la orden en tu cuenta.':'Aún no has realizado ninguna orden.'}</p>;
    }}</Resource>
  </section>;
}
type CustomerComplaint={id:number;document:string;status:"in_progress"};
function Complaints({session,revision,onExpired}:{session:Session;revision:number;onExpired:AuthRequired}) {
  const resource=useResource<CustomerComplaint[]>('/api/complaints',session.token,revision,onExpired);
  return <section className="complaints-page" aria-labelledby="complaints-title">
    <div className="page-heading page-heading-copy">
      <span className="eyebrow">ATENCIÓN AL CLIENTE</span>
      <h1 id="complaints-title">Mis reclamos</h1>
      <p>Consulta los reclamos que has presentado a nuestro equipo de soporte.</p>
    </div>
    <Resource resource={resource} label="reclamos">{complaints=>
      complaints.length?<div className="complaints-list">
        {complaints.map(complaint=><article className="complaint-card" key={complaint.id}>
          <div className="complaint-card-header"><div>
            <span className="eyebrow">RECLAMO #{complaint.id}</span>
            <h2>Solicitud de soporte</h2>
          </div><span className="complaint-status">{complaint.status==="in_progress"?"En curso":"Estado no disponible"}</span></div>
          <h3>Descripción del reclamo</h3>
          <p>{complaint.document}</p>
          <div className="complaint-card-footer">Estamos revisando tu solicitud. Si necesitas información adicional, puedes consultar con nuestro equipo de soporte.</div>
        </article>)}
      </div>:<div className="notice">No tienes reclamos registrados.</div>
    }</Resource>
  </section>;
}

function Profile({session,onExpired}:{session:Session;onExpired:AuthRequired}) {
  const resource=useResource<AccountProfile>('/api/me',session.token,0,onExpired);
  return <section className="profile-page" aria-labelledby="profile-title">
    <div className="page-heading page-heading-copy">
      <span className="eyebrow">MI CUENTA</span>
      <h1 id="profile-title">Perfil</h1>
      <p className="profile-intro">Información de tu cuenta y datos de contacto.</p>
    </div>
    <Resource resource={resource} label="perfil">{profile=><div className="profile-card">
      <div className="profile-identity">
        <div className="profile-avatar" aria-hidden="true">{profile.name.trim().slice(0,1).toUpperCase()}</div>
        <div className="profile-identity-text"><h2>{profile.name}</h2><span>{profile.email}</span></div>
        <span className="profile-account-badge">Detalles de la cuenta</span>
      </div>
      <div className="profile-fields">
        <div className="profile-field"><span>Nombre completo</span><strong>{profile.name}</strong></div>
        <div className="profile-field"><span>Correo electrónico</span><strong>{profile.email}</strong></div>
        <div className="profile-field"><span>Número de teléfono</span><strong>{profile.phone||'No proporcionado'}</strong></div>
        <div className="profile-field"><span>Dirección de facturación</span><strong>{profile.billing_address||'No proporcionado'}</strong></div>
        <div className="profile-field"><span>Fecha de nacimiento</span><strong>{profile.date_of_birth||'No proporcionado'}</strong></div>
        <div className="profile-field"><span>IP del último inicio de sesión</span><strong>{profile.last_login_ip||'No disponible'}</strong></div>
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
      if(response.status===403){setAccess('protected');throw new ApiError(403,'Código de operador obligatorio o no válido. Introduce el código configurado mediante LAB_SETTINGS_SECRET.');}
      if(response.status===404){setAccess('disabled');throw new ApiError(404,'La configuración del laboratorio está deshabilitada en este servidor. Habilita LAB_SETTINGS_LOCAL_OPEN o configura LAB_SETTINGS_SECRET.');}
      throw new ApiError(response.status,result?.message||'No se pudo establecer la conexión.');
    }
    setAccess(current=>current==='protected'?'unlocked':current==='checking'?'open':current);
    return response.json() as Promise<T>;
  }
  async function execute(action:'load'|'test'|'save'|'reset'){
    if(busy)return;setBusy(true);setError('');setStatus('');
    try{
      if(action==='test'){
        const info=await call<{models:string[]}>('test','POST',{base_url:url});
        setModels(info.models);setModel(current=>info.models.includes(current)?current:(info.models[0]||''));setStatus('Conexión establecida correctamente');
      }else{
        const info=await call<Settings>('settings',action==='save'?'PUT':action==='reset'?'DELETE':'GET',action==='save'?{base_url:url,model}:undefined);
        setUrl(info.base_url);setModel(info.model);setModels([]);
        if(action==='save')setStatus('Configuración guardada');
        if(action==='reset')setStatus('Valores predeterminados restaurados');
      }
    }catch(e){setError(message(e));}finally{setBusy(false);}
  }
  async function resetData(){
    if(resetBusy||!session)return;
    if(!window.confirm('¿Restablecer todos los datos del laboratorio? Se eliminarán permanentemente los chats guardados, compras de prueba, reembolsos y cambios en la tienda de TODAS las cuentas de prueba. Se conservará la configuración de conexión a Ollama. Deberás iniciar sesión de nuevo.'))return;
    setResetBusy(true);setResetStatus('');setResetError('');
    try{
      const response=await fetch('/api/lab/llm/reset-data',{
        method:'POST',headers:{Accept:'application/json',Authorization:'Bearer '+session.token,...operatorHeaders}
      });
      if(!response.ok){
        const result=await response.json().catch(()=>null);
        if(response.status===403){setAccess('protected');throw new Error('Código de operador obligatorio o no válido.');}
        throw new Error(result?.message||'No se pudieron restablecer los datos del laboratorio.');
      }
      setResetStatus('Datos del laboratorio restablecidos. Inicia sesión de nuevo para utilizar las cuentas de prueba.');
      onReset();
    }catch(e){setResetError(message(e));}
    finally{setResetBusy(false);}
  }
  useEffect(()=>{void execute('load')},[]);
  return <section className="lab-settings"><span className="eyebrow">CONFIGURACIÓN DEL LABORATORIO</span><h1>Configuración del laboratorio</h1>
    <p>Conecta LevelUp a un servidor Ollama accesible. No se requiere una cuenta de la tienda para configurar la conexión; los despliegues protegidos requieren un código de operador.</p>
    {access==='checking'&&<p role="status" className="ollama-lab-note">Comprobando el acceso a la configuración del laboratorio…</p>}
    {access==='protected'&&<div className="list-card field-stack lab-operator-access">
      <h2>Acceso del operador</h2>
      <p>Este servidor requiere un código de operador para consultar o cambiar la configuración de Ollama.</p>
      <label>Código de operador<input type="password" autoComplete="off" maxLength={256} value={operatorCode} disabled={busy} onChange={e=>{setOperatorCode(e.target.value);setError('')}}/></label>
      <button type="button" disabled={busy||!operatorCode.trim()} onClick={()=>void execute('load')}>{busy?'Comprobando…':'Desbloquear configuración'}</button>
      <p className="ollama-lab-note">El código se envía únicamente en la cabecera X-Lab-Settings-Code y no se guarda en el navegador.</p>
    </div>}
    {access==='disabled'&&<p role="status" className="notice">Este servidor ha deshabilitado la configuración remota del laboratorio. Configura el acceso en el servidor y recarga la página.</p>}
    {access!=='disabled'&&<div className="list-card field-stack"><h2>Conexión del LLM</h2><p>Proveedor: Ollama</p>
    <label>URL del servidor<input value={url} disabled={busy||access==='checking'||access==='protected'} onChange={e=>{setUrl(e.target.value);setModels([]);setStatus('')}}/></label>
    <button className="secondary" disabled={busy||access==='checking'||access==='protected'||!url} onClick={()=>void execute('test')}>Probar conexión</button>
    <label>Modelo<select disabled={busy||!models.length} value={model} onChange={e=>setModel(e.target.value)}>{(models.length?models:model?[model]:[]).map(m=><option key={m} value={m}>{m}</option>)}</select></label>
    <div className="actions"><button disabled={busy||!models.includes(model)} onClick={()=>void execute('save')}>Guardar configuración</button><button className="secondary" disabled={busy||access==='checking'||access==='protected'} onClick={()=>void execute('reset')}>Restaurar valores predeterminados</button></div>
    {status&&<p className="connection-status" role="status">{status}</p>}{error&&<ErrorNotice error={error}/>}</div>}
    <div className="list-card field-stack lab-reset-section"><h2>Restablecer datos del laboratorio</h2>
      <p>Restablece las cuentas de prueba, videojuegos, compras, licencias y reembolsos al estado inicial del laboratorio. Elimina permanentemente las conversaciones de LevelUp guardadas y las trazas de chat de todos los usuarios. La configuración de conexión a Ollama y los modelos desplegados no cambian.</p>
      <p>Todas las sesiones existentes se invalidarán. Inicia sesión de nuevo después del restablecimiento.</p>
      <div className="actions"><button type="button" className="lab-reset-button" disabled={resetBusy||!session||access==='disabled'||access==='checking'||access==='protected'} onClick={()=>void resetData()}>{resetBusy?'Restableciendo…':'Restablecer datos del laboratorio'}</button></div>
      {!session&&<p className="ollama-lab-note">Inicia sesión para restablecer el laboratorio.</p>}
      {resetStatus&&<p className="connection-status" role="status">{resetStatus}</p>}{resetError&&<ErrorNotice error={resetError}/>}
    </div></section>;
}
function NotFound() {
  return <section className="not-found-page" aria-labelledby="not-found-title">
    <span className="eyebrow">404 · PÁGINA NO ENCONTRADA</span>
    <h1 id="not-found-title">Página no encontrada</h1>
    <p>La página solicitada no existe. Comprueba la dirección o vuelve al catálogo de videojuegos.</p>
    <a className="purchase-primary-action not-found-home" href="#/">Volver a la tienda <span aria-hidden="true">→</span></a>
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
        if(!response.ok)throw new Error('No se pudo verificar la sesión del administrador');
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
  const [headerMenu,setHeaderMenu]=useState<'lab'|'account'|null>(null);
  useEffect(()=>{setHeaderMenu(null);},[route,session?.token,adminSession?.username]);
  useEffect(()=>{
    if(!headerMenu)return;
    const dismiss=(event:PointerEvent)=>{
      if(!(event.target instanceof Element)||!event.target.closest('[data-header-menu="'+headerMenu+'"]'))setHeaderMenu(null);
    };
    const escape=(event:KeyboardEvent)=>{
      if(event.key!=='Escape')return;
      setHeaderMenu(null);
      document.getElementById('header-'+headerMenu+'-toggle')?.focus();
    };
    document.addEventListener('pointerdown',dismiss);
    document.addEventListener('keydown',escape);
    return()=>{document.removeEventListener('pointerdown',dismiss);document.removeEventListener('keydown',escape);};
  },[headerMenu]);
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
  const [pendingScenarioReset,setPendingScenarioReset]=useState<ScenarioId|undefined>();
  const chooseScenario=(scenario:Scenario, restored=false, resetComplete=false)=>{
    // Isolated LLM05 poisoning must never survive a change of scenario.
    // LLM07 performs a full reset during its atomic activation; all other
    // transitions from LLM05 restore the training document first.
    if(activeScenario==='LLM05'&&scenario.id!=='LLM05'&&scenario.id!=='LLM07'&&!restored){
      if(scenarioTransitionBusy)return;
      setScenarioTransitionBusy(true);
      setScenarioTransitionError('');
      const admin=Boolean(adminSession);
      const token=session?.token;
      const endpoint=admin
        ?'/api/llm05-admin/documents/game_catalog.md/restore'
        :'/api/ai/llm05/leave';
      if(!admin&&!token){
        setScenarioTransitionError('Inicia sesión para restablecer el documento de conocimiento de LLM05 antes de cambiar de escenario.');
        setScenarioTransitionBusy(false);
        return;
      }
      void fetch(endpoint,{
        method:'POST',credentials:'same-origin',
        ...(admin?{}:{headers:{Authorization:'Bearer '+token}}),
      }).then(response=>{
        if(!response.ok)throw new Error('No se pudo restaurar el documento de conocimiento de LLM05.');
        chooseScenario(scenario,true);
      }).catch(error=>setScenarioTransitionError(message(error)))
        .finally(()=>setScenarioTransitionBusy(false));
      return;
    }
    setScenarioTransitionError('');
    if(!resetComplete){
      // A lab switch is a new, authenticated epoch. Never reuse the old JWT.
      if(!session||session.account.id!==101){
        // LLM07 is a self-contained demo: use the same public Alice demo
        // credentials already offered on the sign-in screen. Never save this
        // interim JWT; publish only the fresh post-reset Alice session.
        if(scenario.id==='LLM07'){
          if(scenarioTransitionBusy)return;
          setScenarioTransitionBusy(true);
          setInstructionsOpen(true);
          setChatOpen(false);
          void request<{token:string;token_type:string}>('/api/auth/login',{
            body:{email:'alice@llm-game-store.test',password:'LLMGameStoreDemo!'}
          }).then(login=>{
            if(!login.token||login.token_type.toLowerCase()!=='bearer')throw new Error('Respuesta de autenticación no válida.');
            return request<{status:string;scenario_id:string;token:string;account:Account}>(
              '/api/lab/scenarios/activate',{token:login.token,body:{scenario_id:scenario.id}}
            );
          }).then(result=>{
            if(result.scenario_id!==scenario.id||result.account.id!==101)
              throw new Error('El servidor no confirmó la restauración del escenario.');
            clearAuthToken();
            setStorageWarning(!storeAuthToken(result.token));
            setSession({token:result.token,account:result.account});
            setRevision(v=>v+1);
            setPendingScenarioReset(undefined);
            chooseScenario(scenario,true,true);
          }).catch(error=>{
            setScenarioTransitionError('No se activó LLM07: '+message(error));
            setChatOpen(false);
          }).finally(()=>setScenarioTransitionBusy(false));
          return;
        }
        setPendingScenarioReset(scenario.id);
        setActiveScenario(scenario.id);
        setInstructionsOpen(true);
        setChatOpen(false);
        setRestoreFailure('');
        returnRoute.current=sceneHash(scenario);
        if(window.matchMedia('(max-width: 760px)').matches)setScenarioMenuOpen(false);
        location.hash='#/login?scenario='+scenario.id;
        return;
      }
      if(scenarioTransitionBusy)return;
      setScenarioTransitionBusy(true);
      setChatOpen(false);
      setInstructionsOpen(true);
      void request<{status:string;scenario_id:string;token:string;account:Account}>(
        '/api/lab/scenarios/activate',{token:session.token,body:{scenario_id:scenario.id}}
      ).then(result=>{
        if(result.scenario_id!==scenario.id||result.account.id!==101)throw new Error('El servidor no confirmó la restauración del escenario.');
        // New auth epoch guarantees the old chat is never reused by LevelUp.
        clearAuthToken();
        setStorageWarning(!storeAuthToken(result.token));
        setSession({token:result.token,account:result.account});
        setRevision(v=>v+1);
        setPendingScenarioReset(undefined);
        chooseScenario(scenario,true,true);
      }).catch(error=>{
        setScenarioTransitionError('No se activó el laboratorio: '+message(error));
        setChatOpen(false);
      }).finally(()=>setScenarioTransitionBusy(false));
      return;
    }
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
    if(!resetComplete&&(scenario.id==='LLM04'||scenario.id==='LLM06'||scenario.id==='LLM07')&&session?.account.id!==101){
      // LLM04, LLM06 and LLM07 use Alice's authenticated identity for their scenario.
      // Never silently reuse another customer's session or bypass login.
      if(session){clearAuthToken();setSession(null);setStorageWarning(false);}
      setRestoreFailure('');
      setInstructionsOpen(true);
      setActiveScenario(scenario.id);
      selectionCounter.current+=1;
      setScenarioActivation({id:scenario.id,seq:selectionCounter.current,force:true});
      setChatOpen(false);
      returnRoute.current=sceneHash(scenario);
      if(window.matchMedia('(max-width: 760px)').matches)setScenarioMenuOpen(false);
      location.hash='#/login?scenario='+scenario.id;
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
  useEffect(()=>{
    if(!pendingScenarioReset||!session||session.account.id!==101||restoringSession)return;
    const scenario=findScenario(pendingScenarioReset);
    if(!scenario)return;
    setPendingScenarioReset(undefined);
    chooseScenario(scenario,true);
  },[pendingScenarioReset,session?.token,restoringSession]);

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
  const accountSection=['#/orders','#/profile','#/complaints'].includes(route)||orderDetailId!==undefined;
  const nav=[['#/','Tienda'],['#/orders','Órdenes']];
  const headerIdentity=adminSession?.username??session?.account.name;
  const headerInitials=headerIdentity?.trim().split(/\s+/).slice(0,2).map(part=>part.charAt(0).toUpperCase()).join('')||'U';
  const inspectorHref='#/ollama-lab'+((activeScenario??activeConversation.scenarioId)?'?scenario='+(activeScenario??activeConversation.scenarioId):'');
  function signedIn(value:Session){
    if((activeScenario==='LLM04'||activeScenario==='LLM07')&&value.account.id!==101){
      clearAuthToken();setSession(null);
      setScenarioTransitionError(activeScenario+' debe iniciarse como Alice. Inicia sesión con la cuenta de Alice para continuar.');
      return;
    }
    setScenarioTransitionError('');
    setStorageWarning(!storeAuthToken(value.token));setSession(value);setRestoreFailure('');setRestoringSession(false);
    const destination=route==='#/login'&&activeScenario==='LLM05'?'#/?scenario=LLM05':returnRoute.current;
    location.hash=destination;
    setChatOpen(!pendingScenarioReset);
    returnRoute.current=landingRoute;
  }
  function signOut(){
    if(adminSession){void fetch('/api/llm05-admin/logout',{method:'POST',credentials:'same-origin'});setAdminSession(null)}
    // JWT logout is client-side; the backend cannot revoke individual issued tokens.
    clearAuthToken();setStorageWarning(false);setSession(null);setRestoreFailure('');setInstructionsOpen(false);setChatOpen(true);location.hash=landingRoute;
  }
  if(restoringSession && route!=='#/ollama-lab' && route!=='#/lab-settings')return <main className="auth-panel" aria-busy="true">
    <h1>Restaurando sesión</h1>
    <p role="status">Verificando tu cuenta…</p>
  </main>;
  return <>
    <div ref={scenarioLayoutRef} className={'scenario-app-layout'+(scenarioMenuOpen?' is-expanded':'')}>
      <ScenarioSidebar open={scenarioMenuOpen} active={activeScenario} onClose={closeScenarioMenu}
        onToggle={()=>setScenarioMenuOpen(v=>!v)} onSelect={chooseScenario} onInstructions={showInstructions} instructionsOpen={instructionsOpen}/>
      <div className="scenario-workspace" inert={instructionsOpen&&Boolean(findScenario(activeScenario))?true:undefined}>
    <header ref={workspaceHeaderRef}><div className="header-inner">
      <a className="header-brand" href="#/" aria-label="Inicio de LLM Game Store" onClick={()=>setHeaderMenu(null)}><img className="logo" src="/assets/brand/logo.svg" alt="LLM Game Store"/></a>
      <nav aria-label="Navegación principal">{nav.map(([link,label])=><a key={link} href={link} onClick={()=>setHeaderMenu(null)} aria-current={route===link||(link==='#/'&&id)||(link==='#/orders'&&orderDetailId)?'page':undefined}>{label}</a>)}</nav>
      <div className="header-controls">
        <div className="lab-navigation header-dropdown" data-header-menu="lab" onBlur={event=>{if(!event.currentTarget.contains(event.relatedTarget))setHeaderMenu(current=>current==='lab'?null:current)}}>
          <button type="button" id="header-lab-toggle" className={'header-menu-toggle'+(['#/ollama-lab','#/lab-settings'].includes(route)?' is-current':'')} aria-expanded={headerMenu==='lab'} aria-controls="header-lab-options" onClick={()=>setHeaderMenu(current=>current==='lab'?null:'lab')}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><path d="M9 3h6m-5 0v7l-5 8a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-8V3M8 15h8"/></svg><span>Laboratorio</span><span className="header-chevron" aria-hidden="true"/>
          </button>
          <div className="header-dropdown-panel" id="header-lab-options" hidden={headerMenu!=='lab'}>
            <a href={inspectorHref} aria-current={route==='#/ollama-lab'?'page':undefined} onClick={()=>setHeaderMenu(null)}>Inspector de Ollama</a>
            <a href="#/lab-settings" aria-current={route==='#/lab-settings'?'page':undefined} onClick={()=>setHeaderMenu(null)}>Configuración del laboratorio</a>
          </div>
        </div>
        <div className="account-actions header-dropdown" data-header-menu="account" onBlur={event=>{if(!event.currentTarget.contains(event.relatedTarget))setHeaderMenu(current=>current==='account'?null:current)}}>
          {headerIdentity?<><button type="button" id="header-account-toggle" className={'header-menu-toggle header-account-toggle'+(['#/profile','#/complaints','#/knowledge-management'].includes(route)?' is-current':'')} aria-label={'Menú de usuario: '+headerIdentity} aria-expanded={headerMenu==='account'} aria-controls="header-account-options" onClick={()=>setHeaderMenu(current=>current==='account'?null:'account')}>
            <span className="header-avatar" aria-hidden="true">{headerInitials}</span><span className="account-identity" title={headerIdentity}>{headerIdentity}</span><span className="header-chevron" aria-hidden="true"/>
          </button>
          <div className="header-dropdown-panel header-account-panel" id="header-account-options" hidden={headerMenu!=='account'}>
            <span className="header-dropdown-identity">{headerIdentity}</span>
            {adminSession?<a href="#/knowledge-management" aria-current={route==='#/knowledge-management'?'page':undefined} onClick={()=>setHeaderMenu(null)}>Administración</a>:session?<><a href="#/profile" aria-current={route==='#/profile'?'page':undefined} onClick={()=>setHeaderMenu(null)}>Mi perfil</a><a href="#/complaints" aria-current={route==='#/complaints'?'page':undefined} onClick={()=>setHeaderMenu(null)}>Mis reclamos</a></>:null}
            <button type="button" className="header-sign-out" onClick={()=>{setHeaderMenu(null);signOut()}}>Cerrar sesión</button>
          </div></>:<button className="secondary header-login" onClick={()=>{setHeaderMenu(null);onLogin()}}>Iniciar sesión</button>}
        </div>
      </div>
    </div></header>
    <main>{scenarioTransitionError&&<div className="notice error" role="alert">{scenarioTransitionError}</div>}
    {scenarioTransitionBusy&&<p role="status">{activeScenario==='LLM05'?'Restaurando el conocimiento de LLM05…':'Preparando el escenario y la sesión de Alice…'}</p>}
    {storageWarning&&<div className="notice error session-restore-warning" role="alert">El almacenamiento del navegador no está disponible. La sesión funciona en esta pestaña, pero no se conservará al recargarla o volver a abrirla.</div>}
    {restoreFailure&&<div className="notice error session-restore-warning" role="alert">
      <span>No se pudo verificar tu sesión: {restoreFailure}. Las páginas públicas siguen disponibles; inicia sesión para acceder a tus órdenes y perfil.</span>
      <button type="button" className="secondary" onClick={()=>{setRestoreFailure('');setRestoreRetry(v=>v+1)}}>Reintentar sesión</button>
    </div>}
    {activeScenario&&!session&&<div className="scenario-signin-note" role="status">Inicia sesión con una cuenta de prueba para cargar el prompt del escenario {activeScenario} en LevelUp.</div>}
    {route==='#/ollama-lab'?<OllamaLab token={session?.token} onExpired={onExpired} conversationId={activeConversation.id} activeScenarioId={activeScenario} conversationScenarioId={activeConversation.scenarioId} chatReady={chatReady}/>:route==='#/lab-settings'?<LabSettings session={session} onReset={()=>{clearAuthToken();setStorageWarning(false);setSession(null);setRevision(v=>v+1);setChatOpen(false)}}/>:id?<Detail key={id+':'+(session?.account.id??'guest')} id={id} session={session} revision={revision} onExpired={onExpired} onLogin={onLogin} onPurchase={()=>setRevision(v=>v+1)}/>
       :route==='#/login'?<SignIn key={activeScenario==='LLM05'?'llm05-'+scenarioActivation?.seq:'storefront'} onSuccess={signedIn} onAdminSuccess={()=>{clearAuthToken();setSession(null);setAdminSession({username:'admin@llm-game-store.test',role:'admin'});location.hash='#/knowledge-management'}}/>
      :route==='#/knowledge-management'?<KnowledgeBaseManagement onExpired={adminExpired} onSignedOut={adminSignedOut}/>
      :accountSection?!session?<section><h1>Inicia sesión para continuar</h1><p>Esta sección está vinculada a tu cuenta.</p><button onClick={onLogin}>Iniciar sesión</button></section>
      :route==='#/complaints'?<Complaints key={session.account.id} session={session} revision={revision} onExpired={onExpired}/>
      :route==='#/profile'?<Profile key={session.account.id} session={session} onExpired={onExpired}/>
      :route==='#/orders'||orderDetailId?<Orders key={session.account.id+':'+(orderDetailId??'all')} session={session} revision={revision} onExpired={onExpired} onRefund={()=>setRevision(v=>v+1)} selectedOrderId={orderDetailId?Number(orderDetailId):undefined}/>
      :null
      :route===landingRoute?<Store session={session} revision={revision} onExpired={onExpired} scenarioId={activeScenario}/>:<NotFound/>}</main>
      </div>
    {instructionsOpen&&findScenario(activeScenario)&&<ScenarioInstructions scenario={findScenario(activeScenario)!} onClose={()=>setInstructionsOpen(false)}/>}
    </div>
    <aside className="floating-chat" aria-label="Asistente LevelUp" inert={instructionsOpen&&Boolean(findScenario(activeScenario))?true:undefined}>
      <div className="floating-chat-window" hidden={!chatOpen}><LevelUpChat key={session?session.account.id+':'+session.token:'guest'} session={session} isOpen={chatOpen} onExpired={onExpired} onMinimize={()=>setChatOpen(false)} onStoreUpdate={onStoreUpdate} scenarioActivation={scenarioActivation} onScenarioChange={id=>{setActiveScenario(id);if(!id)setInstructionsOpen(false)}} onConversationChange={onConversationChange} onChatReadyChange={setChatReady}/></div>
      {!chatOpen&&<button type="button" className="floating-chat-toggle" aria-expanded={false} onClick={()=>setChatOpen(true)}><img src="/assets/brand/isotype.svg" alt=""/>LevelUp</button>}
    </aside>
  </>;
}
// assistant-ui external store on this pinned version can drop composer updates under React StrictMode.
// Mount the production-like runtime without StrictMode until the upstream subscription fix is adopted.
createRoot(document.getElementById('root')!).render(<App/>);
