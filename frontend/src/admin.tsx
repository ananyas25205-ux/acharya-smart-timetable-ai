import {useState} from 'react';
import {Link} from 'react-router-dom';
import {Upload,Download,CheckCircle2,Circle,ArrowRight,ShieldCheck} from 'lucide-react';
import FullCalendar from '@fullcalendar/react';
import dayGrid from '@fullcalendar/daygrid';
import timeGrid from '@fullcalendar/timegrid';
import interaction from '@fullcalendar/interaction';
import {api,useData,Row,label,refresh} from './services';
import {Table,Notice,Empty,Modal} from './ui';
import {Records} from './records';
import {SectionsQuickBuilder,WorkingDaysBuilder,PeriodTimingsBuilder} from './builders';

export function Imports({term}:{term:string}){
 const names=useData<string[]>('templates');
 const [manual,setManual]=useState(false),[scheduleMode,setScheduleMode]=useState('semester');
 const [name,select]=useState('master'),[mode,setMode]=useState('upsert'),[file,setFile]=useState<File>(),[preview,setPreview]=useState<Row|null>(null),[message,msg]=useState(''),[busy,setBusy]=useState(false);
 async function upload(){if(!file)return;setBusy(true);try{const form=new FormData();form.append('file',file);setPreview(await api(manual?'manual-timetables/preview?term='+encodeURIComponent(term)+'&mode='+scheduleMode:'imports/validate?mode='+mode,'POST',form));msg('')}catch(e){msg(String(e))}finally{setBusy(false)}}
 return <><p className="eyebrow">Administration</p><h1>Excel import center</h1><div className="dash-columns"><section className="panel pad"><h2>Download a workbook</h2><label>Template<select value={name} onChange={e=>select(e.target.value)}>{['master',...(names.data||[])].map(n=><option key={n}>{n}</option>)}</select></label><div className="inline wrap">{['blank','sample','current'].map(k=><a className="button" key={k} href={'/api/v1/templates/'+name+'/download?kind='+k}><Download/>{label(k)}</a>)}</div></section><section className="panel pad"><h2>Upload records</h2><label>Workbook type<select value={manual?'manual':'academic'} onChange={e=>{setManual(e.target.value==='manual');setPreview(null)}}><option value="academic">Academic records</option><option value="manual">Existing timetable</option></select></label>{manual&&<><a href="/api/v1/manual-timetables/template">Download existing timetable template</a><label>Timetable mode<select value={scheduleMode} onChange={e=>{setScheduleMode(e.target.value);setPreview(null)}}><option value="semester">Dated semester</option><option value="weekly">Weekly</option></select></label></>}<label>Import mode<select value={mode} onChange={e=>{setMode(e.target.value);setPreview(null)}}><option value="upsert">Add and update</option><option value="add">Add new records</option><option value="update">Update existing records</option></select></label><input aria-label="Excel file" type="file" accept=".xlsx" onChange={e=>{setFile(e.target.files?.[0]);setPreview(null)}}/><button className="primary" disabled={!file||busy} onClick={upload}><Upload/>Validate workbook</button></section></div><Notice text={message}/>{preview&&<section className="panel pad"><h2>Import preview</h2><p>{preview.count} records · {preview.errors.length} errors</p>{preview.errors.length>0&&<><Notice text={preview.errors.join('\n')}/><a href={'/api/v1/imports/'+preview.id+'/errors'}>Download error report</a></>}<Table rows={manual?preview.preview:preview.preview.map((r:Row)=>({sheet:r.sheet,row:r.row,record:Object.values(r.data).slice(0,4).join(' · ')}))}/><button className="primary" disabled={!!preview.errors.length||busy} onClick={async()=>{setBusy(true);try{await api((manual?'manual-timetables/':'imports/')+preview.id+'/confirm','POST');setPreview(null);msg('Workbook imported.');await refresh()}catch(e){msg(String(e))}finally{setBusy(false)}}}>Confirm import</button></section>}</>
}

export function CalendarView({data}:{data:Row}){
 const tid=data.term?.academic_term_id||'';
 const overrides=useData<Row[]>('day-overrides',!!tid);
 const [selected,setSelected]=useState(''),[details,setDetails]=useState<Row|null>(null);
 const [showAll,setShowAll]=useState(false);

 const calEvents=(data.events||[]).filter((e:Row)=>['Holiday','Examination'].includes(e.category));
 const eventItems=calEvents.flatMap((e:Row)=>{
   const end=new Date(e.end_date+'T12:00:00Z');
   end.setUTCDate(end.getUTCDate()+1);
   const color=e.category==='Holiday'?'#DC2626':'#B45309';
   const common={id:e.event_id,title:e.event_name+(e.approval==='Draft'?' (Draft)':''),allDay:e.all_day,color};
   if(e.all_day)return [{...common,start:e.start_date,end:end.toISOString().slice(0,10)}];
   const instances=[];
   for(let d=new Date(e.start_date+'T12:00:00Z');d<end;d.setUTCDate(d.getUTCDate()+1)){
     const day=d.toISOString().slice(0,10);
     instances.push({...common,start:day+'T'+e.start_time,end:day+'T'+e.end_time});
   }
   return instances;
 });
 const overrideItems=(overrides.data||[]).filter(o=>o.academic_term_id===tid).map(o=>({
   id:'OVR-'+o.override_id,
   title:(o.is_working_day?'Working override: ':'Off: ')+o.reason,
   allDay:true,
   start:o.date,
   color:o.is_working_day?'#15803D':'#64748B',
 }));
 const dayEvents=calEvents.filter((e:Row)=>selected&&e.start_date<=selected&&selected<=e.end_date);

 return <>
   <div className="title-row">
     <div><p className="eyebrow">Calendar management</p><h1>Academic calendar</h1></div>
     <div className="inline wrap">
       <Link className="button" to="/holidays">Holidays</Link>
       <Link className="button" to="/examinations">Examinations</Link>
       <Link className="button" to="/day-overrides">Special working days</Link>
     </div>
   </div>
   <section className="panel pad">
     <FullCalendar plugins={[dayGrid,timeGrid,interaction]} initialDate={data.term?.first_day} initialView="dayGridMonth" headerToolbar={{left:'prev,next today',center:'title',right:'dayGridMonth,timeGridWeek,timeGridDay'}} height="auto" events={[...eventItems,...overrideItems]} dateClick={a=>{setSelected(a.dateStr.slice(0,10));setShowAll(false)}} eventClick={a=>{const ev=calEvents.find((e:Row)=>e.event_id===a.event.id);if(ev)setDetails(ev)}}/>
   </section>
   {selected&&<Modal title={'Calendar actions for '+selected} close={()=>setSelected('')}>
     {!showAll&&dayEvents.length>0&&<div style={{marginBottom:'1rem'}}><h3>Scheduled on {selected}</h3><Table rows={dayEvents} columns={['event_name','category','approval','affected_section_ids']}/></div>}
     {!showAll&&!dayEvents.length&&<p className="muted" style={{margin:'1rem 0'}}>No holidays or exams on {selected}. Add a holiday or examination directly below.</p>}
     <Records resource="calendar/events" initialDate={selected} term={tid}/>
   </Modal>}
   {details&&<Modal title={details.event_name} close={()=>setDetails(null)}>
     <Table rows={[details]} columns={['category','start_date','end_date','approval','affected_section_ids']}/>
     <div className="inline" style={{marginTop:'1rem'}}>
       {details.approval==='Draft'&&<button className="primary" onClick={async()=>{await api('calendar/events/'+encodeURIComponent(details.event_id),'PATCH',{approval:'Approved'});setDetails(null);await refresh()}}>Approve</button>}
       <Link className="button" to={details.category==='Examination'?'/examinations':'/holidays'}>Manage {details.category==='Examination'?'examinations':'holidays'}</Link>
     </div>
   </Modal>}
 </>;
}

export const steps=[
  ['Institution and department','settings'],
  ['Academic semester','academic-terms'],
  ['Add sections','sections'],
  ['Add faculty','faculty'],
  ['Subjects and teaching requirements','subjects'],
  ['Assign faculty to subjects','faculty-allocations'],
  ['Configure laboratory batches','student-groups'],
  ['Configure working days','working-days'],
  ['Configure period timings','period-timings'],
  ['Academic calendar & events','calendar'],
  ['Review scheduling rules','settings'],
  ['Pre-generation validation','generate'],
  ['Generate first timetable','generate'],
];

export function Setup(){
  const q=useData('settings');
  const dash=useData('dashboard');
  const terms=useData<Row[]>('academic-terms');
  const reqs=useData<Row[]>('teaching-requirements');
  const allocs=useData<Row[]>('faculty-allocations');
  const wdays=useData<Row[]>('working-days');
  const periods=useData<Row[]>('period-timings');
  const d=dash.data;
  const tid=d?.term?.academic_term_id||'';
  const ready=useData('readiness?term='+encodeURIComponent(tid)+'&mode=adjusted',!!tid);
  const [msg,setMsg]=useState('');
  const [activeStep,setActiveStep]=useState<number|null>(null);

  const i=q.data?.setup_step||0;
  const c=d?.counts||{};
  const termReqs=(reqs.data||[]).filter(r=>r.academic_term_id===tid);
  const termAllocs=(allocs.data||[]).filter(a=>a.status==='Active'&&termReqs.some(r=>r.requirement_id===a.requirement_id));
  const termWdays=(wdays.data||[]).filter(w=>w.academic_term_id===tid);
  const termPeriods=(periods.data||[]).filter(p=>p.academic_term_id===tid);

  const checks:{done:boolean;summary:string}[]=[
    {done:!!q.data?.institution,summary:q.data?.institution?`${q.data.institution} (${q.data.timezone})`:'Not configured'},
    {done:!!d?.term,summary:d?.term?`${d.term.academic_year} · ${d.term.designation} (${d.term.status})`:`${(terms.data||[]).length} draft terms; activate one`},
    {done:(c.sections||0)>0,summary:`${c.sections||0} active sections`},
    {done:(c.faculty||0)>0,summary:`${c.faculty||0} active faculty`},
    {done:termReqs.length>0,summary:`${c.subjects||0} subjects · ${termReqs.length} requirements`},
    {done:termAllocs.length>0,summary:`${termAllocs.length} faculty allocations`},
    {done:(c['student-groups']||0)>0,summary:`${c['student-groups']||0} lab batches (optional)`},
    {done:termWdays.length>0,summary:`${termWdays.length} working weekday rules`},
    {done:termPeriods.length>0,summary:`${termPeriods.length} configured time slots`},
    {done:(d?.events?.length||0)>0,summary:`${d?.events?.length||0} calendar events (optional)`},
    {done:i>=11,summary:'Default weights & hard constraints active'},
    {done:!!ready.data?.ready,summary:ready.data?.ready?'All pre-generation checks passed':(ready.data?.issues?.length?`${ready.data.issues.length} issue(s) to resolve`:'Pending semester activation')},
    {done:(d?.versions?.length||0)>0,summary:`${d?.versions?.length||0} timetable revision(s) generated`},
  ];
  const completedCount=checks.filter(x=>x.done).length;
  const shownStep=activeStep??Math.min(i,steps.length-1);

  return <>
    <p className="eyebrow">Administration</p>
    <h1>Interactive semester setup</h1>
    <div className="dash-columns">
      <section className="panel pad">
        <div className="panel-head" style={{padding:0,border:0,marginBottom:'.75rem'}}>
          <h2>{completedCount} of {steps.length} configured</h2>
          <span className="badge">Step {shownStep+1} / {steps.length}</span>
        </div>
        <progress max={steps.length} value={Math.max(i,completedCount)}/>
        <div style={{marginTop:'1rem'}}>
          {steps.map(([name,url],n)=>{
            const st=checks[n];
            return <div className="setup-row" key={name} style={{background:shownStep===n?'var(--light)':'transparent',padding:'.55rem .65rem',borderRadius:'6px'}}>
              <span style={{color:st.done?'var(--success)':'var(--muted)',width:'auto'}}>{st.done?<CheckCircle2 size={17}/>:<Circle size={17}/>}</span>
              <div style={{flex:1}}>
                <button type="button" className="icon" style={{padding:0,fontWeight:600,color:'var(--ink)'}} onClick={()=>setActiveStep(n)}>{n+1}. {name}</button>
                <br/><small className="muted">{st.summary}</small>
              </div>
              <Link to={'/'+url}>Open <ArrowRight size={14}/></Link>
              {n===i&&<button onClick={async()=>{try{await api('settings','PATCH',{setup_step:n+1});setActiveStep(Math.min(steps.length-1,n+1));await refresh()}catch(e){setMsg(String(e))}}}>Mark reviewed</button>}
            </div>;
          })}
        </div>
        <Notice text={msg}/>
      </section>
      <section className="panel pad">
        <h2>Step {shownStep+1}: {steps[shownStep][0]}</h2>
        <p className="muted" style={{marginBottom:'1rem'}}>{checks[shownStep].summary}</p>
        {shownStep===0&&<form onSubmit={async e=>{e.preventDefault();const f=Object.fromEntries(new FormData(e.currentTarget));try{await api('settings','PATCH',f);setMsg('Institution saved.');await refresh()}catch(err){setMsg(String(err))}}}><div className="field-grid"><label>Institution<input name="institution" defaultValue={q.data?.institution} required/></label><label>Department<input name="department" defaultValue={q.data?.department} required/></label><label>Time zone<input name="timezone" defaultValue={q.data?.timezone} required/></label></div><button className="primary">Save institution</button></form>}
        {shownStep===2&&tid&&<SectionsQuickBuilder term={tid}/>}
        {steps[shownStep][1]==='working-days'&&tid&&<WorkingDaysBuilder term={tid}/>}
        {steps[shownStep][1]==='period-timings'&&tid&&<PeriodTimingsBuilder term={tid}/>}
        {shownStep===steps.length-2&&tid&&<div>
          {ready.data?.ready?<p className="ready"><ShieldCheck size={17}/> All {ready.data.requirements} requirements passed pre-generation validation!</p>:<Notice text={ready.data?.issues?.join('\n')||'Activate a semester to run validation.'}/>}
        </div>}
        <div className="inline wrap" style={{marginTop:'1.2rem'}}>
          <Link className="primary" to={'/'+steps[shownStep][1]}>Go to {steps[shownStep][0]}</Link>
          {shownStep<steps.length-1&&<button type="button" onClick={async()=>{if(shownStep>=i)await api('settings','PATCH',{setup_step:shownStep+1});setActiveStep(shownStep+1);await refresh()}}>Next step</button>}
        </div>
      </section>
    </div>
  </>;
}

export function Settings({constraints=false}:{constraints?:boolean}){
 const q=useData('settings');const [msg,setMsg]=useState('');
 if(!q.data)return <p>Loading settings…</p>;
 async function save(e:React.FormEvent<HTMLFormElement>){e.preventDefault();const fields=Object.fromEntries(new FormData(e.currentTarget));try{await api('settings','PATCH',constraints?{weights:Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,Number(v)]))}:fields);setMsg('Settings saved.');await refresh()}catch(e){setMsg(String(e))}}
 return <><p className="eyebrow">{constraints?'Optimization':'Administration'}</p><h1>{constraints?'Scheduling constraints':'Application settings'}</h1><section className="panel pad"><h2>{constraints?'Soft penalty weights':'Institution and department'}</h2><form onSubmit={save}><div className="field-grid">{Object.entries(constraints?q.data.weights:{institution:q.data.institution,affiliation:q.data.affiliation||'',department:q.data.department,document_code:q.data.document_code||'AIT/IQAC/CTT',timezone:q.data.timezone}).map(([k,v])=><label key={k}>{label(k)}<input name={k} required type={constraints?'number':'text'} min={0} max={10000} defaultValue={String(v)}/></label>)}</div><button className="primary">Save settings</button></form><Notice text={msg}/></section>{constraints?<section className="panel pad"><h2>Mandatory rules</h2><p>Faculty, student groups and rooms must be available for the full session. Every assignment must meet its allocation, capacity, equipment, continuous duration and workload requirements. Publication checks all required sessions and protected entries.</p></section>:<section className="panel pad"><h2>Change password</h2><form onSubmit={async e=>{e.preventDefault();try{await api('auth/change-password','POST',Object.fromEntries(new FormData(e.currentTarget)));location.reload()}catch(e){setMsg(String(e))}}}><div className="field-grid"><label>Current password<input name="current_password" type="password" required autoComplete="current-password"/></label><label>New password<input name="new_password" type="password" minLength={12} required autoComplete="new-password"/></label></div><button>Change password</button></form></section>}</>
}
