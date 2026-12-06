import { StrictMode, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { get, coverUrl, price, type Game, type GameDetail } from './api';
import './styles.css';

function Cover({game}:{game:Game}) {
 const [failed,setFailed]=useState(false);
 const src=coverUrl(game.image);
 return <div className="cover">{src&&!failed?<img src={src} alt={game.title+' cover'} loading="lazy" onError={()=>setFailed(true)}/>:<div className="cover-fallback"><img src="/assets/brand/isotype.svg" alt=""/><span>{game.title}</span></div>}</div>;
}
function App(){
 const [games,setGames]=useState<Game[]>([]);
 const [query,setQuery]=useState('');
 const [loading,setLoading]=useState(true);
 const [error,setError]=useState('');
 const [retry,setRetry]=useState(0);
 const [route,setRoute]=useState(location.hash);
 const [detail,setDetail]=useState<GameDetail|null>(null);
 const [detailError,setDetailError]=useState('');
 const [detailLoading,setDetailLoading]=useState(false);
 useEffect(()=>{const listener=()=>setRoute(location.hash);addEventListener('hashchange',listener);return()=>removeEventListener('hashchange',listener)},[]);
 const id=/^#\/games\/(\d+)$/.exec(route)?.[1];
 useEffect(()=>{const c=new AbortController();setLoading(true);setError('');
 const timer=setTimeout(()=>{const q=query.trim();get<Game[]>('/api/games'+(q?'?q='+encodeURIComponent(q):''),c.signal).then(v=>{if(!c.signal.aborted)setGames(v)}).catch(e=>{if(!c.signal.aborted)setError(e.message)}).finally(()=>{if(!c.signal.aborted)setLoading(false)})},200);
 return()=>{clearTimeout(timer);c.abort()}},[query,retry]);
 useEffect(()=>{setDetail(null);setDetailError('');if(!id){setDetailLoading(false);return}const c=new AbortController();setDetailLoading(true);get<GameDetail>('/api/games/'+id,c.signal).then(v=>{if(!c.signal.aborted)setDetail(v)}).catch(e=>{if(!c.signal.aborted)setDetailError(e.message)}).finally(()=>{if(!c.signal.aborted)setDetailLoading(false)});return()=>c.abort()},[id,retry]);
 return <><header><div className="header-inner"><a href="#/" aria-label="LLM Game Store home"><img className="logo" src="/assets/brand/logo.svg" alt="LLM Game Store"/></a><nav aria-label="Main navigation"><a href="#/" aria-current={!id?'page':undefined}>Store</a></nav><span className="header-tag">Digital game store</span></div></header>
 <main>{id?<><a className="back" href="#/">← Back to store</a>{detailLoading?<p role="status">Loading game…</p>:detailError?<div role="alert">{detailError} <button onClick={()=>setRetry(v=>v+1)}>Retry</button></div>:detail&&<section className="detail"><Cover key={detail.id} game={detail}/><div><span className="eyebrow">GAME DETAILS</span><h1>{detail.title}</h1><p>{detail.description}</p><h2>Available platforms</h2><div className="offers">{detail.offers.map(o=><div className="offer" key={o.platform}><strong>{o.platform}</strong><span>{o.available>0?'In stock':'Out of stock'}</span><strong className="price">{price(o.price)}</strong></div>)}</div><p className="notice">Purchasing will be available when checkout is implemented.</p></div></section>}</>:<>
 <section className="intro"><span className="eyebrow">THE GAME COLLECTION</span><h1>Discover your next game.</h1><p>Explore digital games and find your next adventure.</p></section>
 <section aria-labelledby="catalog-title"><div className="catalog-heading"><div><h2 id="catalog-title">All games</h2><span role="status">{loading?'Loading catalog…':error?'Catalog unavailable':games.length+' games'}</span></div><label className="search"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/></svg><input aria-label="Search games" placeholder="Search games…" maxLength={80} value={query} onChange={e=>setQuery(e.target.value)}/></label></div>
 {error?<div role="alert" className="notice">{error} <button onClick={()=>setRetry(v=>v+1)}>Retry</button></div>:loading?<div className="game-grid" aria-hidden="true">{Array.from({length:5},(_,i)=><div className="skeleton" key={i}/>)}</div>:games.length===0?<p className="notice">No games found.</p>:<div className="game-grid">{games.map(game=><article className="game-card" key={game.id}><a href={'#/games/'+game.id} aria-label={'View '+game.title}><Cover game={game}/><div className="card-body"><h3>{game.title}</h3><div className="card-bottom"><span className="price">{price(game.price)}</span><span>{game.purchased?'Purchased':'View details →'}</span></div></div></a></article>)}</div>}
 </section></>}</main><footer><span>LLM Game Store</span><span>Educational lab · Simulated purchases</span></footer></>;
}
createRoot(document.getElementById('root')!).render(<StrictMode><App/></StrictMode>);
