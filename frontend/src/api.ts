export interface Game { id:number; title:string; price:number; currency:string; image:string; purchased:boolean }
export interface Offer { platform:string; price:number; currency:string; available:number }
export interface GameDetail extends Game { description:string; platform:string; offers:Offer[] }
export async function get<T>(path:string, signal?:AbortSignal):Promise<T>{
  const response=await fetch(path,{signal,headers:{Accept:'application/json'}});
  if(!response.ok) throw new Error('Request failed ('+response.status+'). Please try again.');
  return response.json() as Promise<T>;
}
export function coverUrl(image:string):string {
  const path=image.startsWith('/images/')?image: image.startsWith('images/')?'/'+image:'';
  return path && /^\/images\/[a-zA-Z0-9_.\/-]+$/.test(path) && !path.includes('..') ? path : '';
}
export const price=(value:number)=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(value);
