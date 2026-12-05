import {useState} from 'react';
import {useForm} from 'react-hook-form';
import {Plus,Search,Upload,FileSpreadsheet} from 'lucide-react';
import {Link} from 'react-router-dom';
import {api,useData,Row,Spec,Field,label,refresh} from './services';
import {Table,Modal,Notice} from './ui';

function Input({field,fm,editing}:{field:Field;fm:any;editing:boolean}){
  const ref=useData<Row[]>(field.ref||'',!!field.ref);
  const props=fm.register(field.name,{required:!field.optional&&field.default===undefined});
  if(field.ref||field.options||field.type==='bool'||field.type==='weekday'){
    const choices=field.ref?(ref.data||[]).map(r=>[Object.values(r)[0],Object.values(r).slice(0,2).join(' · ')]):field.type==='bool'?[['true','Yes'],['false','No']]:field.type==='weekday'?['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map((d,i)=>[i,d]):field.options!.map(o=>[o,o]);
    return <select {...props}><option value="">Select…</option>{choices.map(([v,name])=><option key={String(v)} value={String(v)}>{name}</option>)}</select>
  }
  return <input {...props} readOnly={editing&&field.type==='id'} placeholder={field.type==='list'?'IDs separated by semicolons':''} type={['date','time','email'].includes(field.type)?field.type:['positive','nonnegative'].includes(field.type)?'number':'text'}/>
}
export function Records({resource,category,initialDate}:{resource:string;category?:string;initialDate?:string}){
  const catalog=useData<Record<string,Spec>>('catalog');
  const spec=catalog.data?.[resource];
  const result=useData<Row[]>(resource);
  const [search,setSearch]=useState(''),[item,setItem]=useState<Row|null>(null),[message,msg]=useState('');
  const fm=useForm<Row>();
  if(!spec)return <p>Loading field definitions…</p>;
  const s=spec;
  const rows=(result.data||[]).filter(r=>(!category||r.category===category)&&Object.values(r).join(' ').toLowerCase().includes(search.toLowerCase()));
  const template=category?({'Holiday':'Holidays','Examination':'Examinations','College-event':'College_Events','Faculty-leave':'Faculty_Leave','Room-closure':'Room_Availability','External-reservation':'External_Reservations'}[category]):s.sheet;
  const file=template&&template!=='Calendar_Events'?template:'master';
  function open(r:Row){msg('');setItem(r);fm.reset(Object.fromEntries(s.fields.map(f=>{const v=r[f.name]??(f.name==='category'?category:undefined)??(initialDate&&['start_date','end_date'].includes(f.name)?initialDate:undefined)??f.default??'';return [f.name,Array.isArray(v)?v.join(';'):String(v)]})))}
  async function submit(values:Row){try{const id=item?.[s.pk];await api(resource+(id?'/'+encodeURIComponent(id):''),id?'PATCH':'POST',values);setItem(null);msg('Record saved.');await refresh()}catch(e){msg(String(e))}}
  async function archive(r:Row){if(!window.confirm('Archive or remove '+r[s.pk]+'?'))return;try{await api(resource+'/'+encodeURIComponent(r[s.pk]),'DELETE');msg('Record updated.');await refresh()}catch(e){msg(String(e))}}
  return <><div className="title-row"><div><p className="eyebrow">Academic records</p><h1>{category?label(category.replaceAll('-',' ')):s.title}</h1></div><button className="primary" onClick={()=>open({})}><Plus/> Add record</button></div><section className="panel"><div className="toolbar"><label className="search"><Search/><input aria-label="Search records" placeholder="Search records" value={search} onChange={e=>setSearch(e.target.value)}/></label><Link to="/imports"><Upload/>Import Excel</Link><a href={'/api/v1/templates/'+file+'/download'}><FileSpreadsheet/>Template</a><a href={'/api/v1/templates/'+file+'/download?kind=sample'}>Sample</a><a href={'/api/v1/templates/'+file+'/download?kind=current'}>Export</a></div><Notice text={!item?message||result.error?.message||'':''}/><Table rows={rows} columns={s.fields.slice(0,6).map(f=>f.name)} action={r=><div className="inline"><button onClick={()=>open(r)}>Edit</button><button onClick={()=>archive(r)}>{'status' in r?'Archive':'Remove'}</button></div>}/></section>
  {item&&<Modal title={item[s.pk]?'Edit record':'Add record'} close={()=>setItem(null)}><form onSubmit={fm.handleSubmit(submit,()=>msg('Complete all required fields.'))}><div className="field-grid">{s.fields.map(f=><label key={f.name}>{label(f.name)}{!f.optional&&f.default===undefined?' *':''}<Input field={f} fm={fm} editing={!!item[s.pk]}/></label>)}</div><Notice text={message}/><button className="primary" disabled={fm.formState.isSubmitting}>Save record</button></form></Modal>}</>
}
