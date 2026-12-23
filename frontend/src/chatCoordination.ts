/** Same-origin chat coordination. No HTTP polling or third-party service.
 * Web Locks is preferred on secure origins; IndexedDB provides transactional
 * leases on LAN HTTP, where navigator.locks may be unavailable.
 */
const DB_NAME = 'llm-game-store-chat-coordination';
const STORE = 'leases';
const LEASE_MS = 30000;
const RENEW_MS = 5000;
const WAIT_MS = 250;

type Lease = { owner:string; expires:number };
let databasePromise:Promise<IDBDatabase>|undefined;
function database():Promise<IDBDatabase> {
  if(typeof indexedDB==='undefined')return Promise.reject(new Error('Este navegador no admite la coordinación segura del chat entre pestañas.'));
  if(!databasePromise){
    databasePromise=new Promise((resolve,reject)=>{
      const req=indexedDB.open(DB_NAME,1);
      req.onupgradeneeded=()=>{if(!req.result.objectStoreNames.contains(STORE))req.result.createObjectStore(STORE);};
      req.onsuccess=()=>resolve(req.result);
      req.onerror=()=>reject(req.error||new Error('No se pudo abrir el almacenamiento de coordinación del chat.'));
    });
    databasePromise.catch(()=>{databasePromise=undefined;});
  }
  return databasePromise;
}
function leaseChange(key:string,owner:string,action:'acquire'|'renew'|'release'):Promise<boolean>{
  return database().then(db=>new Promise<boolean>((resolve,reject)=>{
    const tx=db.transaction(STORE,'readwrite');
    const store=tx.objectStore(STORE);
    const request=store.get(key);
    let allowed=false;
    request.onsuccess=()=>{
      const existing=request.result as Lease|undefined;
      allowed=action==='acquire'
        ? !existing||existing.expires<Date.now()||existing.owner===owner
        : existing?.owner===owner;
      if(!allowed)return;
      if(action==='release')store.delete(key);
      else store.put({owner,expires:Date.now()+LEASE_MS} satisfies Lease,key);
    };
    tx.oncomplete=()=>resolve(allowed);
    tx.onerror=()=>reject(tx.error||new Error('No se pudo coordinar el chat entre pestañas.'));
    tx.onabort=()=>reject(tx.error||new Error('Se interrumpió la coordinación del chat entre pestañas.'));
  }));
}
function pause(ms:number,signal?:AbortSignal):Promise<void>{
  return new Promise((resolve,reject)=>{
    if(signal?.aborted){reject(new DOMException('Aborted','AbortError'));return;}
    const timer=setTimeout(()=>{signal?.removeEventListener('abort',abort);resolve();},ms);
    const abort=()=>{clearTimeout(timer);reject(new DOMException('Aborted','AbortError'));};
    signal?.addEventListener('abort',abort,{once:true});
  });
}
async function withDatabaseLease<T>(key:string,operation:()=>Promise<T>,signal?:AbortSignal):Promise<T>{
  const owner=String(Date.now())+':'+Math.random();
  while(!(await leaseChange(key,owner,'acquire'))){
    await pause(WAIT_MS,signal);
  }
  let lost=false;
  const heartbeat=setInterval(()=>{
    void leaseChange(key,owner,'renew').then(ok=>{if(!ok)lost=true;}).catch(()=>{lost=true;});
  },RENEW_MS);
  try{
    if(lost)throw new Error('Se perdió el bloqueo de coordinación del chat.');
    return await operation();
  }finally{
    clearInterval(heartbeat);
    await leaseChange(key,owner,'release').catch(()=>{});
  }
}
/** Serialize conversation operations across tabs of the same origin/user. */
export async function withChatLock<T>(user:string,operation:()=>Promise<T>,signal?:AbortSignal):Promise<T>{
  const key='levelup-chat:'+user;
  if(typeof navigator!=='undefined'&&navigator.locks?.request){
    return navigator.locks.request(key,{mode:'exclusive',signal},operation);
  }
  return withDatabaseLease(key,operation,signal);
}

/** A lab reset revokes an entire JWT generation, including its chat state.
 * The untrusted decoded claim only namespaces browser coordination; all
 * authorization still uses the signed JWT on the server.
 */
export function chatScope(userId?:number,token?:string):string{
  if(userId===undefined)return 'guest';
  const account='user:'+userId;
  try{
    const payload=token?.split('.')[1];
    if(payload){
      const claims=JSON.parse(atob(payload.replace(/-/g,'+').replace(/_/g,'/')));
      const generation=claims.lab_generation;
      if(Number.isSafeInteger(generation)&&generation>0)return account+':lab:'+generation;
    }
  }catch{ /* Legacy/opaque tokens use the account namespace. */ }
  return account;
}

const ACTIVE_PREFIX='llm-game-store.levelup.active.';
const VERSION_PREFIX='llm-game-store.levelup.version.';
export function readActive(user:string):string|undefined{
  try{return localStorage.getItem(ACTIVE_PREFIX+user)||undefined;}catch{return undefined;}
}
export function writeActive(user:string,cid?:string):void{
  try{if(cid)localStorage.setItem(ACTIVE_PREFIX+user,cid);else localStorage.removeItem(ACTIVE_PREFIX+user);}catch{}
}
export function readVersion(user:string):number{
  try{const value=Number(localStorage.getItem(VERSION_PREFIX+user));return Number.isSafeInteger(value)&&value>=0?value:0;}catch{return 0;}
}
/** Must only be called while holding the account lock. */
export function nextVersion(user:string):number{
  const version=readVersion(user)+1;
  try{localStorage.setItem(VERSION_PREFIX+user,String(version));}catch{}
  return version;
}
