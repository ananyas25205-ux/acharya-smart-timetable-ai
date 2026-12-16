import {useState} from 'react';
import {Link,useSearchParams} from 'react-router-dom';
import {Play,FileDown,ShieldCheck,Undo2,Redo2,Plus,Printer,Mail,Send,RotateCcw,Trash2} from 'lucide-react';
import {api,useData,Row,refresh,clock,label} from './services';
import {Impact,OfficialTimetableSheets,WeekGrid} from "./views";
import {EmailFacultyModal} from './accounts';
import {Notice,Table,Modal,Empty} from './ui';
import {ResponsiveContainer,BarChart,Bar,XAxis,YAxis,Tooltip,LineChart,Line} from 'recharts';

export function Generate({term,compare=false}:{term:string;compare?:boolean}){
 const [algorithm,algo]=useState(compare?'Compare':'Auto'),[mode]=useState('adjusted'),[seconds,limit]=useState(25),[seed,setSeed]=useState(42),[message,msg]=useState(''),[busy,setBusy]=useState(false);
 const [runs,setRuns]=useState(1);
 const ready=useData('readiness?term='+encodeURIComponent(term)+'&mode='+mode,!!term);
 const jobs=useData<Row[]>('generation-jobs',true,2500);
 async function start(){setBusy(true);try{await api('timetables/generate','POST',{academic_term_id:term,mode,algorithm,seconds,seed,runs});msg('Generation queued.');await refresh()}catch(e){msg(String(e))}finally{setBusy(false)}}
 return <><p className="eyebrow">Timetable management</p><h1>{compare?'Algorithm comparison':'Generate semester timetable'}</h1><div className="panel pad"><h2>Semester timetable generation</h2><p className="muted" style={{marginBottom:'1rem'}}>{compare?'Run all solvers on the same snapshot to compare measured results.':'Schedules all configured semester classes across the remaining working days after subtracting Holidays and Examinations.'}</p>{compare&&<div className="field-grid"><label>Number of seeds<input type="number" min="1" max="10" value={runs} onChange={e=>setRuns(+e.target.value)}/></label><label>Search limit in seconds<input type="number" min="1" max="120" value={seconds} onChange={e=>limit(+e.target.value)}/></label><label>Random seed<input type="number" value={seed} onChange={e=>setSeed(+e.target.value)}/></label></div>}
 <Notice text={ready.error?.message||ready.data?.issues.join('\n')||(!term?'Create and activate an academic semester.':'')}/>{ready.data?.ready&&<p className="ready"><ShieldCheck size={17}/> {ready.data.requirements} requirements ready for scheduling</p>}<button className="primary" disabled={busy||!ready.data?.ready||seconds<1||seconds>120} onClick={start}><Play/> {algorithm==='Compare'?'Run comparison':'Generate timetable'}</button><Notice text={message}/></div>
 <section className="panel"><div className="panel-head"><h2>Generation history</h2><Link to="/semester">View semester timetable</Link></div><Table rows={(jobs.data||[]).filter(j=>j.academic_term_id===term).map(j=>({...j,submitted:new Date(j.created_at).toLocaleString(),result:j.status==='COMPLETED_WITH_VALID_SOLUTION'?'Semester timetable ready':j.diagnostics.map((d:Row)=>d.native_status||d.error).join(', ')}))} columns={['submitted','status','result']} action={r=><div className="inline">{['QUEUED','RUNNING'].includes(r.status)?<button type="button" onClick={async()=>{try{await api('generation-jobs/'+r.id+'/cancel','POST');await refresh()}catch(e){msg(String(e))}}}>Cancel</button>:<>{r.diagnostics[0]?.version&&<Link to={'/semester?v='+r.diagnostics[0].version}>Open draft</Link>}<button type="button" title="Delete run" onClick={async()=>{if(!window.confirm('Delete this generation run and its draft timetable?'))return;try{await api('generation-jobs/'+r.id,'DELETE');msg('Generation run deleted.');await refresh()}catch(e){msg(String(e))}}}><Trash2 size={14}/> Delete</button></>}</div>}/></section>{compare&&<Comparison term={term}/>}</>
}

function Comparison({term}:{term:string}){
 const list=useData<Row[]>('timetables',true,3000),[job,setJob]=useState('');
 const runs=(list.data||[]).filter(v=>v.academic_term_id===term&&!v.parent_id);
 const groups=[...new Set(runs.map(v=>v.job_id))].filter(j=>runs.filter(v=>v.job_id===j).length>1);
 const selected=runs.filter(v=>v.job_id===(job||groups[0]));
 const experiment=selected[0]?.metrics.comparison_group;
 const repetitions=experiment?runs.filter(v=>v.metrics.comparison_group===experiment):selected;
 const summary=[...new Set(repetitions.map(v=>v.algorithm))].map(a=>{const r=repetitions.filter(v=>v.algorithm===a);const p=r.filter(v=>v.metrics.valid).map(v=>v.metrics.soft_penalty).sort((x,y)=>x-y);const mean=p.reduce((a,b)=>a+b,0)/(p.length||1);const mid=Math.floor(p.length/2);return {solver:a,runs:r.length,valid:p.length,mean:p.length?mean.toFixed(1):null,median:p.length?(p[mid]+p[Math.floor((p.length-1)/2)])/2:null,best:p[0],worst:p.at(-1),standard_deviation:p.length>1?Math.sqrt(p.reduce((s,n)=>s+(n-mean)**2,0)/(p.length-1)).toFixed(1):null}});
 const best=[...selected].filter(v=>v.metrics.valid).sort((a,b)=>b.metrics.scheduled_minutes-a.metrics.scheduled_minutes||a.metrics.soft_penalty-b.metrics.soft_penalty)[0];
 const data=selected.map(v=>({solver:v.algorithm,runtime:v.metrics.seconds,penalty:v.metrics.soft_penalty,violations:v.metrics.hard_violations,minutes:v.metrics.scheduled_minutes,seed:v.metrics.seed}));
 return <section className="panel pad"><h2>Measured solver results</h2>{groups.length?<><div className="inline wrap" style={{justifyContent:'space-between',marginBottom:'1rem'}}><label>Comparison run<select value={job||groups[0]} onChange={e=>setJob(e.target.value)}>{groups.map(j=><option key={j}>{j}</option>)}</select></label><a className="button" href={'/api/v1/exports/solver-comparison?term='+encodeURIComponent(term)+'&job_id='+(job||groups[0])}><FileDown/> Export comparison</a></div><ResponsiveContainer width="100%" height={180}><BarChart data={data}><XAxis dataKey="solver"/><YAxis/><Tooltip/><Bar dataKey="runtime" fill="#005A9C"/></BarChart></ResponsiveContainer><Table rows={data}/>{best&&<p className="ready">Lowest-penalty valid candidate for this run · <Link to={'/timetables?v='+best.id}>{best.algorithm} · Revision {best.revision}</Link></p>}<h3>Penalty across seeds</h3><Table rows={summary}/>{selected.filter(v=>v.metrics.convergence.length>0).map(v=><div key={v.id}><h3>{v.algorithm} convergence</h3><ResponsiveContainer width="100%" height={125}><LineChart data={v.metrics.convergence}><XAxis dataKey="generation"/><YAxis/><Tooltip/><Line dataKey="penalty" stroke="#005A9C"/></LineChart></ResponsiveContainer></div>)}</>:<Empty>Run a comparison to measure all three solvers on the same snapshot.</Empty>}</section>
}

function isoWeek(d:string){
 const dt=new Date(d+'T12:00:00Z');
 const day=(dt.getUTCDay()+6)%7;
 dt.setUTCDate(dt.getUTCDate()-day);
 return dt.toISOString().slice(0,10);
}

export function Timetables({term,view='timetables',user,sem}:{term:string;view?:string;user?:Row;sem?:number|null}){
 const [params,setParams]=useSearchParams();
 const all=useData<Row[]>('timetables',true,3500);
 const role=user?.role||'admin';
 const versions=(all.data||[]).filter(v=>v.academic_term_id===term&&v.mode!=='weekly'&&(role!=='faculty'||v.status==='Published'));
 const id=params.get('v')||versions[0]?.id||'';
 const selected=useData('timetables/'+id,!!id);
 const reqs=useData<Row[]>('teaching-requirements');
 const sections=useData<Row[]>('sections');
 const subjects=useData<Row[]>('subjects');
 const rooms=useData<Row[]>('rooms');
 const faculty=useData<Row[]>('faculty');
 const periods=useData<Row[]>('period-timings');
 const [filter,setFilter]=useState(role==='faculty'&&user?.faculty_id?user.faculty_id:''),[week,setWeek]=useState(''),[message,msg]=useState(''),[edit,setEdit]=useState<Row|null>(null);
 const [addRec,setAddRec]=useState<Row|null>(null);
 const [emailOpen,setEmailOpen]=useState(false);
 const [undoStack,setUndoStack]=useState<string[]>([]),[redoStack,setRedoStack]=useState<string[]>([]);

 const r=selected.data;
 const kind=view==='faculty-timetable'?'faculty':view==='room-timetable'?'room':'section';
 const subMap=Object.fromEntries((subjects.data||[]).map(s=>[s.subject_code,s.subject_name]));
 const secMap=Object.fromEntries((sections.data||[]).map(s=>[s.section_id,s.section_name]));
 const facMap=Object.fromEntries((faculty.data||[]).map(f=>[f.faculty_id,f.faculty_name]));
 const roomMap=Object.fromEntries((rooms.data||[]).map(rm=>[rm.room_id,rm.room_name]));
 const optionLabel=(key:string)=>kind==='section'?(secMap[key]||key):kind==='faculty'?(facMap[key]||key):(roomMap[key]||key);
 const data=(r?.sessions||[]).map((s:Row)=>{
   const req=reqs.data?.find(q=>q.requirement_id===s.requirement_id);
   const scode=req?.subject_code||'';
   const secId=req?.section_id||'';
   return {...s,section:secId,section_name:secMap[secId]||secId,subject:scode,subject_name:subMap[scode]||'',start:clock(s.start_min),end:clock(s.end_min),faculty:s.faculty_ids.map((f:string)=>facMap[f]||f).join(', '),room:s.room_id,room_name:roomMap[s.room_id]||s.room_id};
 });
 const options=[...new Set<string>(data.flatMap((s:Row)=>kind==='faculty'?s.faculty_ids:[s[kind]]))].sort();
 const show=data.filter((s:Row)=>!filter||(kind==='faculty'?s.faculty_ids.includes(filter):s[kind]===filter));
 const weeks=[...new Set<string>(show.map((s:Row)=>isoWeek(s.day)))].sort();
 const activeWeek=week&&weeks.includes(week)?week:weeks[0]||'';
 const gridRows=show.filter((s:Row)=>!activeWeek||isoWeek(s.day)===activeWeek);
 const termPeriods=(periods.data||[]).filter(p=>p.academic_term_id===term&&p.timing_template_id==='Standard');
 const activeRooms=(rooms.data||[]).filter(rm=>rm.status==='Active');
 const activeFaculty=(faculty.data||[]).filter(f=>f.status==='Active');

 async function action(path:string,method='POST',body?:any){
   try{
     const out=await api('timetables/'+id+'/'+path,method,body);
     if(out.id&&['entries','swap','recovery-session'].includes(path)){
       setUndoStack(prev=>[...prev,id]);
       setRedoStack([]);
       setParams({v:out.id});
       setEdit(null);
       setAddRec(null);
     }
     msg(out.errors?.length?out.errors.join('\n'):out.status||'Timetable validated.');
     await refresh();
   }catch(e){msg(String(e))}
 }

 function undo(){
   if(!undoStack.length)return;
   const prev=undoStack[undoStack.length-1];
   setUndoStack(undoStack.slice(0,-1));
   setRedoStack([...redoStack,id]);
   setParams({v:prev});
   msg('Reverted to previous draft revision.');
 }

 function redo(){
   if(!redoStack.length)return;
   const next=redoStack[redoStack.length-1];
   setRedoStack(redoStack.slice(0,-1));
   setUndoStack([...undoStack,id]);
   setParams({v:next});
   msg('Restored draft revision.');
 }

 const showOfficial=['weekly','semester','faculty-timetable'].includes(view);
 const showGrid=['editor','room-timetable'].includes(view);
 const pdfArgs='?version_id='+id+(view==='faculty-timetable'?'&view=faculty':'')+(filter?'&'+kind+'='+encodeURIComponent(filter):'')+(showGrid&&activeWeek?'&week='+encodeURIComponent(activeWeek):'');

 return <>
   <div className="title-row">
     <div><p className="eyebrow">Timetable management</p><h1>{({timetables:'Timetable history',weekly:'Semester timetable',semester:'Semester timetable',editor:'Timetable editor',reports:'Reports and exports',recovery:'Recovery classes','faculty-timetable':'Faculty timetable','room-timetable':'Room and lab timetable'} as Record<string,string>)[view]}</h1></div>
     <button type="button" onClick={()=>window.print()}><Printer/> Print view</button>
   </div>
   {versions.length?<>
     <section className="panel pad">
       <div className="field-grid">
         <label>Timetable revision<select value={id} onChange={e=>{setParams({v:e.target.value});msg('')}}>{versions.map(v=><option value={v.id} key={v.id}>Revision {v.revision} · {v.mode} · {v.status}</option>)}</select></label>
         <label>Filter by {kind}<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="">All records</option>{options.map(key=><option key={key} value={key}>{optionLabel(key)}</option>)}</select></label>
         {showGrid&&weeks.length>1&&<label>Week starting<select value={activeWeek} onChange={e=>setWeek(e.target.value)}>{weeks.map(w=><option key={w} value={w}>Week of {w}</option>)}</select></label>}
       </div>
       {r&&<>
         <div className="inline wrap">
           <button onClick={()=>action('validate')}><ShieldCheck/>Validate</button>
           {role==='admin'&&r.status==='Draft'&&<button onClick={()=>action('submit-approval')}><Send/>Submit for HOD approval</button>}
           {role==='hod'&&r.status==='Pending Approval'&&<button className="primary" onClick={()=>{const note=window.prompt('Optional approval note for Coordinator:','');if(note!==null)action('approve','POST',{note})}}>Approve timetable</button>}
           {(role==='admin'||role==='hod')&&r.status==='Pending Approval'&&<button onClick={()=>{const note=window.prompt('Optional remarks for Timetable Coordinator:','');if(note!==null)action('reject','POST',{note})}}><RotateCcw/>Return for changes</button>}
           {role==='admin'&&r.status!=='Pending Approval'&&<button className={r.status==='HOD Approved'?'primary':''} onClick={()=>action('publish')}>{r.status==='HOD Approved'?'Publish & distribute':'Publish revision'}</button>}
           {role==='admin'&&<button onClick={()=>action('reschedule')}>Generate recovery draft</button>}
           {role==='admin'&&view==='faculty-timetable'&&<button className={r.status==='Published'?'primary':''} onClick={()=>setEmailOpen(true)}><Mail/> Email timetables to faculty</button>}
           {role==='admin'&&view==='editor'&&<>
             <button type="button" disabled={!undoStack.length} onClick={undo}><Undo2/> Undo</button>
             <button type="button" disabled={!redoStack.length} onClick={redo}><Redo2/> Redo</button>
             <button type="button" onClick={()=>{setAddRec({requirement_id:(reqs.data||[]).find(q=>q.academic_term_id===term)?.requirement_id||'',day:activeWeek||'',start_min:540,room_id:activeRooms[0]?.room_id||'',faculty_ids:[]});msg('')}}><Plus/> Add recovery session</button>
           </>}
           {role==='admin'&&r.status!=='Published'&&<button type="button" onClick={async()=>{if(!window.confirm(`Delete Revision ${r.revision} (${r.status})?`))return;try{await api('timetables/'+id,'DELETE');setParams({});msg('Revision deleted.');await refresh()}catch(e){msg(String(e))}}}><Trash2 size={14}/> Delete draft</button>}
           {['pdf','excel',...(r.mode==='weekly'?[]:['ics'])].map(f=><a className="button" key={f} href={'/api/v1/exports/timetable/'+f+(f==='pdf'?pdfArgs:'?version_id='+id+(filter?'&'+kind+'='+encodeURIComponent(filter):''))}><FileDown/>{f.toUpperCase()}</a>)}
         </div>
         <p className="muted" style={{marginTop:'.75rem'}}>{r.status}{r.approved_by?` (Approved by ${r.approved_by})`:''}{r.approval_note?` · "${r.approval_note}"`:''} · {r.metrics.scheduled_sessions} sessions · {r.metrics.hard_violations===0?'Clash-free':`${r.metrics.hard_violations} conflicts`}</p>
         {role==='hod'&&r.status==='HOD Approved'&&<div className="setup-prompt" style={{marginTop:'.6rem'}}><span>Approved by you. The Timetable Coordinator has been notified to publish and send it to faculty and students.</span></div>}
         {role==='admin'&&r.status==='Pending Approval'&&<div className="setup-prompt" style={{marginTop:'.6rem'}}><span>Submitted to HOD. Waiting for HOD approval before publishing to faculty and students.</span></div>}
         {role==='admin'&&r.status==='HOD Approved'&&<div className="setup-prompt" style={{marginTop:'.6rem',borderLeft:'4px solid var(--success)'}}><span><strong>HOD Approved:</strong> Click <strong>Publish &amp; distribute</strong>, then send PDFs to faculty and students.</span></div>}
       </>}
       <Notice text={message||selected.error?.message||''}/>
     </section>
     {showOfficial&&r&&<OfficialTimetableSheets termId={term} version={r} sessions={show} mode={view==='faculty-timetable'?'faculty':'section'} filter={filter} periods={termPeriods}/>}
     {showGrid&&<WeekGrid
       rows={gridRows}
       periods={termPeriods}
       editable={view==='editor'}
       onDropSlot={(session,day,startMin)=>action('entries','PATCH',{session_id:session.session_id,day,start_min:startMin})}
       onDropSwap={(a,b)=>action('swap','POST',{session_a:a.session_id,session_b:b.session_id,swap_rooms:true})}
       onSelectSession={view==='editor'?s=>{setEdit({...s});msg('')}:undefined}
     />}
     {view==='recovery'&&<><Impact id={id}/>{r?.metrics?.changes?.length>0&&<section className="panel pad"><h2>Proposed changes</h2><Table rows={r.metrics.changes.map((x:Row)=>({session:x.session,previous:x.before?x.before.day+' '+clock(x.before.start_min)+' '+x.before.room_id:'—',proposed:x.after?x.after.day+' '+clock(x.after.start_min)+' '+x.after.room_id:'Unscheduled'}))}/></section>}</>}
     <section className="panel">
       <Table rows={view==='recovery'?show.filter((s:Row)=>s.recovery):show} columns={['day','start','end','section_name','subject','faculty','room_name','locked','completed']} action={role==='admin'?(s=><button onClick={()=>{setEdit({...s,faculty:s.faculty_ids.join(', ')});msg('')}}>Edit</button>):undefined}/>
     </section>
     {emailOpen&&<EmailFacultyModal term={term} versionId={id} close={()=>setEmailOpen(false)}/>}
   </>:<Empty>Generate a timetable for this semester to view revisions. <Link to="/generate">Open generation</Link></Empty>}

   {edit&&<Modal title="Edit teaching session" close={()=>setEdit(null)}>
     <form onSubmit={e=>{
       e.preventDefault();
       const [h,m]=edit.start.split(':').map(Number);
       const values=edit.locked||data.find((s:Row)=>s.session_id===edit.session_id)?.locked?{locked:edit.locked}:{room_id:edit.room,faculty_ids:edit.faculty.split(',').map((v:string)=>v.trim()).filter(Boolean),day:edit.day,start_min:h*60+m,locked:edit.locked,completed:edit.completed};
       action('entries','PATCH',{session_id:edit.session_id,...values});
     }}>
       <div className="field-grid">
         <label>Day<input required type="date" value={edit.day} onChange={e=>setEdit({...edit,day:e.target.value})}/></label>
         <label>Start<input required type="time" value={edit.start} onChange={e=>setEdit({...edit,start:e.target.value})}/></label>
         <label>Room<select value={edit.room} onChange={e=>setEdit({...edit,room:e.target.value})}>{!activeRooms.some(rm=>rm.room_id===edit.room)&&<option value={edit.room}>{edit.room}</option>}{activeRooms.map(rm=><option key={rm.room_id} value={rm.room_id}>{rm.room_name} ({rm.room_type} · Cap {rm.capacity})</option>)}</select></label>
         <label>Faculty<input required type="text" value={edit.faculty} onChange={e=>setEdit({...edit,faculty:e.target.value})}/></label>
         {['locked','completed'].map(k=><label key={k}><input type="checkbox" checked={edit[k]} onChange={e=>setEdit({...edit,[k]:e.target.checked})}/>{label(k)}</label>)}
       </div>
       <div className="chip-grid" style={{marginBottom:'1rem'}}>
         {activeFaculty.map(f=>{
           const cur=edit.faculty.split(',').map((v:string)=>v.trim()).filter(Boolean);
           const on=cur.includes(f.faculty_id);
           return <button type="button" key={f.faculty_id} className={'chip'+(on?' on':'')} onClick={()=>{
             const next=on?cur.filter((x:string)=>x!==f.faculty_id):[...cur,f.faculty_id];
             setEdit({...edit,faculty:next.join(', ')});
           }}>{on?'✓ ':''}{f.faculty_name}</button>;
         })}
       </div>
       <Notice text={message}/>
       <button className="primary">Validate and save draft</button>
     </form>
   </Modal>}

   {addRec&&<Modal title="Add recovery session" close={()=>setAddRec(null)}>
     <form onSubmit={e=>{
       e.preventDefault();
       action('recovery-session','POST',addRec);
     }}>
       <div className="field-grid">
         <label>Requirement<select value={addRec.requirement_id} onChange={e=>setAddRec({...addRec,requirement_id:e.target.value})}>{(reqs.data||[]).filter(q=>q.academic_term_id===term).map(q=><option key={q.requirement_id} value={q.requirement_id}>{secMap[q.section_id]||q.section_id} · {q.subject_code} ({q.session_type})</option>)}</select></label>
         <label>Date<input required type="date" value={addRec.day} onChange={e=>setAddRec({...addRec,day:e.target.value})}/></label>
         <label>Start time<input required type="time" value={clock(addRec.start_min)} onChange={e=>{const [h,m]=e.target.value.split(':').map(Number);setAddRec({...addRec,start_min:h*60+m})}}/></label>
         <label>Room<select value={addRec.room_id} onChange={e=>setAddRec({...addRec,room_id:e.target.value})}>{activeRooms.map(rm=><option key={rm.room_id} value={rm.room_id}>{rm.room_name} ({rm.room_type})</option>)}</select></label>
       </div>
       <div className="chip-grid" style={{marginBottom:'1rem'}}>
         {activeFaculty.map(f=>{
           const on=addRec.faculty_ids.includes(f.faculty_id);
           return <button type="button" key={f.faculty_id} className={'chip'+(on?' on':'')} onClick={()=>{
             const next=on?addRec.faculty_ids.filter((x:string)=>x!==f.faculty_id):[...addRec.faculty_ids,f.faculty_id];
             setAddRec({...addRec,faculty_ids:next});
           }}>{on?'✓ ':''}{f.faculty_name}</button>;
         })}
       </div>
       <Notice text={message}/>
       <button className="primary" disabled={!addRec.requirement_id||!addRec.day||!addRec.faculty_ids.length}>Validate and add recovery</button>
     </form>
   </Modal>}
 </>;
}
