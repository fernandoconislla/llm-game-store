export interface Game { id:number; title:string; price:number; currency:string; image:string; purchased:boolean; release_status:'released'|'upcoming' }
export interface Offer { platform:string; price:number; currency:string; available:number }
export interface GameDetail extends Game { description:string; genre:string; features:string[]; platform:string; offers:Offer[] }
export interface Account { id:number; name:string; email:string }
export interface AccountProfile extends Account { phone:string|null; billing_address:string|null; date_of_birth:string|null; last_login_ip:string|null }
export interface Order { id:number; total:number; currency:string; created_at:string; refunded_at:string|null; investigation_started_at:string|null; items:{game_id:number;title:string;image?:string|null;price:number;platform:string;first_revealed_at:string|null;release_status:'released'|'upcoming'}[] }
export interface IssuedLicense { platform:string; license_key:string; first_revealed_at:string }
export interface RefundState { order_id:number; status:"ELIGIBLE"|"NOT_ELIGIBLE"|"REFUNDED"; amount_cents:number; reason:string }
export interface OllamaExchange { method:string; path:string; request:unknown; status:number; response:unknown }
export interface ChatReply { assistant:string; message:string; conversation_id:string; kb_used:boolean; sources:string[]; llm_trace?:OllamaExchange[]|null; scenario_id?:string|null }
export interface ChatTurn { role:'user'|'assistant'; content:string }
export interface ConversationSummary { id:string; title:string; created_at:string; scenario_id?:string|null }
export interface Conversation { id:string; messages:ChatTurn[]; scenario_id?:string|null }

export class ApiError extends Error {
  constructor(public status:number, message:string) { super(message); }
}
export async function request<T>(path:string, options:{signal?:AbortSignal;token?:string;body?:unknown}={}):Promise<T> {
  const { signal, token, body } = options;
  const headers:Record<string,string>={Accept:'application/json'};
  if(token) headers.Authorization='Bearer '+token;
  if(body!==undefined) headers['Content-Type']='application/json';
  const response=await fetch(path,{signal,headers,method:body===undefined?'GET':'POST',body:body===undefined?undefined:JSON.stringify(body)});
  if(!response.ok) {
    const data:unknown=await response.json().catch(()=>null);
    const message=data && typeof data==='object' && 'message' in data && typeof data.message==='string'
      ? data.message : 'No se pudo completar la solicitud ('+response.status+'). Inténtalo de nuevo.';
    throw new ApiError(response.status, localizedError(message));
  }
  // A proxy or an overloaded backend may return an HTML error page with
  // HTTP 200. Surface the actual protocol failure instead of a JSON.parse error.
  const contentType=response.headers.get('content-type')||'';
  if(!contentType.toLowerCase().includes('application/json')&&!contentType.toLowerCase().includes('+json'))
    throw new ApiError(response.status,'El servidor devolvió una respuesta que no es JSON ('+
      (contentType||'Content-Type ausente')+'). Consulta los registros de la API o del proxy.');
  try{
    return await response.json() as T;
  }catch{
    throw new ApiError(response.status,'El servidor devolvió un JSON no válido. Consulta los registros de la API o del proxy.');
  }
}
export function coverUrl(image:string):string {
  const path=image.startsWith('/images/')?image:image.startsWith('images/')?'/'+image:'';
  return path && /^\/images\/[a-zA-Z0-9_.\/-]+$/.test(path) && !path.includes('..') ? path : '';
}
export const price=(value:number)=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(value);
export function day(value:string) {
  const date=new Date(value);
  return Number.isNaN(date.valueOf())?value:new Intl.DateTimeFormat('en-US',{dateStyle:'medium'}).format(date);
}

// Keep API error codes and payloads unchanged; translate known display text.
const errorTranslations: Record<string,string> = {
  "Invalid request data":"Datos de solicitud no válidos",
  "Sign in to continue":"Inicia sesión para continuar",
  "You already own this game.":"Ya tienes este videojuego.",
  "Invalid lab settings code":"Código de configuración del laboratorio no válido",
  "Invalid model name.":"Nombre de modelo no válido.",
  "Select a model installed on this Ollama server.":"Selecciona un modelo instalado en este servidor Ollama.",
  "LevelUp is processing another request.":"LevelUp está procesando otra solicitud.",
  "LevelUp took too long to respond.":"LevelUp tardó demasiado en responder.",
  "The license key has already been revealed.":"La clave de activación ya fue revelada."
};
function localizedError(value:string):string {return errorTranslations[value] ?? value;}
