import {useState} from 'react';
import {api,useData,refresh,Row,clock,label} from './services';
import {Empty,Notice,Table} from './ui';
import {Link} from 'react-router-dom';

export function WeekGrid({rows}:{rows:Row[]}){
  const dates=[...new Set(rows.map(r=>r.day as string))].sort();
  const starts=[...new Set(rows.map(r=>r.start_min as number))].sort((a,b)=>a-b);
  if(!dates.length)return <Empty>No sessions match this view.</Empty>;
  return <section className="panel"><div className="table-scroll"><table className="week-grid"><thead><tr><th>Start</th>{dates.map(d=><th key={d}>{new Date(d+'T12:00:00').toLocaleDateString('en-IN',{weekday:'long'})}</th>)}</tr></thead><tbody>{starts.map(t=><tr key={t}><th>{clock(t)}</th>{dates.map(d=><td key={d}>{rows.filter(r=>r.day===d&&r.start_min===t).map(r=><div key={r.session_id} className="meeting"><strong>{r.subject}</strong><small>{r.section} · {r.room}</small><small>{r.faculty} · {r.start}–{r.end}</small></div>)}</td>)}</tr>)}</tbody></table></div></section>
}

export function Impact({id}:{id:string}){
 const q=useData<Row[]>('timetables/'+id+'/impact');
 return <section className="panel pad"><h2>Current calendar impact</h2>{q.error?<Notice text={q.error.message}/>:q.data?.length?<Table rows={q.data}/>:<p>{q.isPending?'Checking calendar…':'All session assignments remain eligible under the current calendar.'}</p>}</section>
}

export function SemesterTools({term}:{term:string}){
 const terms=useData<Row[]>('academic-terms'),proposal=useData('calendar/proposed-last-day?term='+encodeURIComponent(term),!!term);
 const [source,setSource]=useState(''),[target,setTarget]=useState(''),[message,msg]=useState('');
 return <section className="panel pad"><h2>Semester planning</h2>{term&&proposal.data&&!proposal.data.official&&<div className="inline"><p>Proposed last instructional day · {proposal.data.proposed||'No teaching days'}</p><button disabled={!proposal.data.proposed} onClick={async()=>{try{await api('academic-terms/'+term,'PATCH',{last_day:proposal.data.proposed});await refresh();msg('Last instructional day confirmed.')}catch(e){msg(String(e))}}}>Confirm date</button></div>}<div className="field-grid">{[['Copy timing and weekday rules from',source,setSource],['Into semester',target,setTarget]].map(([name,value,setter]:any)=><label key={name}>{name}<select value={value} onChange={e=>setter(e.target.value)}><option value="">Select a semester</option>{terms.data?.map(t=><option key={t.academic_term_id} value={t.academic_term_id}>{t.academic_year} · {t.designation}</option>)}</select></label>)}</div><button disabled={!source||!target||source===target} onClick={async()=>{try{const r=await api('academic-terms/reuse','POST',{source_term:source,target_term:target});msg(r.copied+' rules copied.');await refresh()}catch(e){msg(String(e))}}}>Copy rules and periods</button><Notice text={message}/></section>
}

export function AvailabilityGrid({term}:{term:string}){
 const people=useData<Row[]>('faculty'),rules=useData<Row[]>('faculty-availability'),periods=useData<Row[]>('period-timings');
 const [person,setPerson]=useState(''),[message,msg]=useState('');
 const times=(periods.data||[]).filter(p=>p.academic_term_id===term&&p.teaching_allowed).sort((a,b)=>a.start_time.localeCompare(b.start_time));
 async function update(day:number,p:Row,value:string,old:Row|undefined){
   try{if(old&&value==='AVAILABLE'){await api('faculty-availability/'+old.availability_id,'DELETE')}else if(value!=='AVAILABLE'){
     const data={availability_id:old?.availability_id||'GRID-'+crypto.randomUUID(),academic_term_id:term,faculty_id:person,weekday:day,start_time:p.start_time,end_time:p.end_time,availability_type:value};
     await api('faculty-availability'+(old?'/'+old.availability_id:''),old?'PATCH':'POST',data)
   }await refresh();msg('Weekly availability saved.')}catch(e){msg(String(e))}
 }
 return <section className="panel pad"><h2>Weekly availability grid</h2><label>Faculty member<select value={person} onChange={e=>setPerson(e.target.value)}><option value="">Select faculty</option>{people.data?.filter(p=>p.status==='Active').map(p=><option key={p.faculty_id} value={p.faculty_id}>{p.faculty_name}</option>)}</select></label>{person&&<div className="table-scroll"><table><thead><tr><th>Period</th>{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(d=><th key={d}>{d}</th>)}</tr></thead><tbody>{times.map(p=><tr key={p.period_id}><th>{p.start_time}–{p.end_time}</th>{Array.from({length:7},(_,i)=>{const matching=rules.data?.filter(r=>r.academic_term_id===term&&r.faculty_id===person&&r.weekday===i&&!r.specific_date&&!r.effective_start_date&&!r.effective_end_date&&r.start_time<p.end_time&&r.end_time>p.start_time)||[];const old=matching.find(r=>r.start_time===p.start_time&&r.end_time===p.end_time);if(matching.some(r=>r!==old))return <td key={i}>{matching.map(r=>label(r.availability_type.toLowerCase())).join(', ')}</td>;return <td key={i}><select aria-label={p.period_name+' day '+i} value={old?.availability_type||'AVAILABLE'} onChange={e=>update(i,p,e.target.value,old)}>{['AVAILABLE','UNAVAILABLE','PREFERRED','AVOID'].map(v=><option key={v} value={v}>{label(v.toLowerCase())}</option>)}</select></td>})}</tr>)}</tbody></table></div>}<Notice text={message}/></section>
}
