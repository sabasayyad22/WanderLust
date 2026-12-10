export const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';
export function token(){return localStorage.getItem('wanderlust_token')||''}
export async function request<T=any>(path:string, options:RequestInit={}):Promise<T>{
 const headers=new Headers(options.headers||{}); if(token()) headers.set('Authorization',`Bearer ${token()}`);
 if(options.body && !(options.body instanceof FormData)) headers.set('Content-Type','application/json');
 const response=await fetch(`${API_BASE}${path}`,{...options,headers});
 if(!response.ok){let message=`Request failed (${response.status})`;try{const data=await response.json();message=typeof data.detail==='string'?data.detail:message}catch{} throw new Error(message)}
 if(response.status===204)return undefined as T;return response.json();
}
export const post=(path:string,body:any)=>request(path,{method:'POST',body:body instanceof FormData?body:JSON.stringify(body)});
export const patch=(path:string,body:any)=>request(path,{method:'PATCH',body:JSON.stringify(body)});
export const del=(path:string)=>request(path,{method:'DELETE'});
