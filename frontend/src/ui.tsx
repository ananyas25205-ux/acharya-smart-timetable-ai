import {useState,ReactNode} from 'react';
import {X,CalendarDays} from 'lucide-react';
import {Row,label,shown} from './services';
export function Brand(){const [source,setSource]=useState(0);return <div className="brand">{source<2?<img src={'/branding/acharya-logo.'+(source?'svg':'png')} alt="Acharya Institute of Technology" onError={()=>setSource(source+1)}/>:<span className="wordmark">ACHARYA<small>Logo placeholder</small></span>}</div>}
export function Empty({children}:{children:ReactNode}){return <div className="empty"><CalendarDays size={24}/><p>{children}</p></div>}
export function Notice({text}:{text:string}){return text?<div role="status" className="notice">{text}</div>:null}
export function Modal({title,close,children}:{title:string;close:()=>void;children:ReactNode}){return <dialog open className="sheet" aria-label={title} onKeyDown={e=>{if(e.key==='Escape')close()}}><div className="sheet-head"><h2>{title}</h2><button className="icon" aria-label="Close" onClick={close}><X/></button></div>{children}</dialog>}
export function Table({rows,columns,action}:{rows:Row[];columns?:string[];action?:(r:Row)=>ReactNode}){if(!rows.length)return <Empty>No records to display.</Empty>;const cols=columns||Object.keys(rows[0]);return <div className="table-scroll"><table><thead><tr>{cols.map(k=><th key={k}>{label(k)}</th>)}{action&&<th>Actions</th>}</tr></thead><tbody>{rows.map((r,i)=><tr key={i}>{cols.map(k=><td key={k}>{shown(r[k])}</td>)}{action&&<td>{action(r)}</td>}</tr>)}</tbody></table></div>}
