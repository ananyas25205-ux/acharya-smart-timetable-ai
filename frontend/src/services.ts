import {useQuery,QueryClient} from '@tanstack/react-query';
export type Row=Record<string,any>;
export interface Field {name:string; type:string; optional?:boolean; default?:string|boolean; options?:string[]; ref?:string}
export interface Spec {title:string; sheet:string; fields:Field[]; pk:string}
export const queryClient=new QueryClient({defaultOptions:{queries:{retry:false,staleTime:5000}}});
export let csrf='';
export function setSession(token:string){csrf=token}
export async function api<T=any>(path:string,method='GET',body?:any):Promise<T>{
  const form=body instanceof FormData;
  const res=await fetch('/api/v1/'+path,{method,credentials:'same-origin',headers:{...(!form&&body!==undefined?{'Content-Type':'application/json'}:{}),'X-CSRF-Token':csrf},body:body===undefined?undefined:form?body:JSON.stringify(body)});
  const value=await res.json().catch(()=>({}));
  if(!res.ok){
    if(res.status===401 && !path.startsWith('auth/')){setSession('');queryClient.setQueryData(['auth/me'],null)}
    throw new Error(Array.isArray(value.detail)?value.detail.map((x:any)=>typeof x==='string'?x:x.msg).join('\n'):value.detail||'Request failed ('+res.status+').')
  }
  return value
}
export function useData<T=any>(path:string,enabled=true,interval?:number){
  return useQuery<T>({queryKey:[path],queryFn:()=>api<T>(path),enabled,refetchInterval:interval});
}
export function label(key:string){return key.replaceAll('_',' ').replace(/^./,x=>x.toUpperCase())}
export function shown(v:any):string{return v==null||v===''?'—':Array.isArray(v)?v.join(', '):typeof v==='object'?JSON.stringify(v):String(v)}
export function dateLabel(s:string){return new Date(s.slice(0,10)+'T12:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'})}
export function clock(n:number){return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')}
export const refresh=()=>queryClient.invalidateQueries();
