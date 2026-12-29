import {useState} from 'react';
import {Link} from 'react-router-dom';
import {BookOpen,CalendarDays,CheckCircle2,Clock3,FileDown,Lock,Mail,Printer,RotateCcw,ShieldCheck} from 'lucide-react';
import {api,useData,refresh,Row,clock,label} from './services';
import {Brand,Empty,Notice,Table} from './ui';
import {EmailFacultyModal} from './accounts';

const DAY_NAMES=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];

function clock12(min:number){
  let h=Math.floor(min/60);
  const m=min%60;
  if(h>12)h-=12;
  return `${h}:${String(m).padStart(2,'0')}`;
}

function fmtDate(iso?:string){
  if(!iso)return '—';
  const [y,m,d]=iso.slice(0,10).split('-');
  return `${d}/${m}/${y}`;
}

const COMMON_SHORTS:[string,string][]=[
  ['software engineering','SE'],
  ['theory of computation','TOC'],
  ['environmental studies','EVS'],
  ['research methodology','RMIPR'],
  ['web technology','WEB LAB'],
  ['mini project','MINI PROJECT'],
  ['soft skill','SOFT SKILL'],
  ['forum','FORUM'],
];

function shortTitle(name:string,code:string,sessionType=''){
  if(!name)return code;
  const lower=name.toLowerCase();
  const suffix=lower.includes('(online)')?' (Online)':lower.includes('(offline)')?' (Offline)':'';
  const base=name.replace(/\((online|offline)\)/ig,'').trim();
  const baseLower=base.toLowerCase();
  const m=base.match(/\(([^)]{2,8})\)\s*$/);
  if(m){
    let s=m[1].trim().toUpperCase();
    if(sessionType==='Laboratory'&&!s.includes('LAB'))s+=' LAB';
    return s+suffix;
  }
  for(const [k,v] of COMMON_SHORTS){
    if(baseLower.includes(k)){
      let s=v;
      if(sessionType==='Laboratory'&&!s.includes('LAB'))s+=' LAB';
      return s+suffix;
    }
  }
  const isLab=baseLower.includes('lab')||sessionType==='Laboratory';
  const words=base.replaceAll('&',' ').split(/\s+/).filter(w=>w.length>2||w===w.toUpperCase());
  let s=base.length<=14?(base.length<=8?base.toUpperCase():base):(words.length>=2?(words.filter(w=>!['lab','laboratory','training','activity'].includes(w.toLowerCase())).slice(0,4).map(w=>w[0].toUpperCase()).join('')||words.slice(0,4).map(w=>w[0].toUpperCase()).join('')):code);
  if(isLab&&!s.toUpperCase().includes('LAB'))s+=' LAB';
  return s+suffix;
}

export function SolverSettings(){
 const q=useData('settings');const [message,msg]=useState('');
 if(!q.data)return <p>Loading solver settings…</p>;
 return <><p className="eyebrow">Optimization</p><h1>Solver settings</h1><section className="panel pad"><form onSubmit={async e=>{e.preventDefault();const f=new FormData(e.currentTarget);const cfg=Object.fromEntries(Object.entries(q.data.solver).map(([k,v])=>[k,typeof v==='boolean'?f.get(k)==='on':Number(f.get(k))]));try{await api('settings','PATCH',{solver:cfg});msg('Search configuration saved for future jobs.');await refresh()}catch(e){msg(String(e))}}}><div className="field-grid">{Object.entries(q.data.solver).map(([k,v])=><label key={k}>{label(k)}{typeof v==='boolean'?<input type="checkbox" name={k} defaultChecked={v}/>:<input name={k} type="number" step="any" required defaultValue={String(v)}/>}</label>)}</div><button className="primary">Save solver settings</button></form><Notice text={message}/></section></>
}

export function WeekGrid({
  rows,
  periods=[],
  editable=false,
  isFaculty=false,
  homeRoomId='',
  onDropSlot,
  onDropSwap,
  onSelectSession,
}:{
  rows:Row[];
  periods?:Row[];
  editable?:boolean;
  isFaculty?:boolean;
  homeRoomId?:string;
  onDropSlot?:(session:Row,day:string,startMin:number)=>void;
  onDropSwap?:(dragged:Row,target:Row)=>void;
  onSelectSession?:(session:Row)=>void;
}){
  const [dragged,setDragged]=useState<Row|null>(null);
  const dates=[...new Set(rows.map(r=>r.day as string))].sort();

  const slots=periods.length
    ?[...periods].sort((a,b)=>a.start_time.localeCompare(b.start_time)).map(p=>{
      const [h,m]=p.start_time.split(':').map(Number);
      const [eh,em]=p.end_time.split(':').map(Number);
      return {start:h*60+m,end:eh*60+em,name:p.period_name,teaching:Boolean(p.teaching_allowed)};
    })
    :[...new Map(rows.map(r=>[r.start_min,{start:r.start_min as number,end:r.end_min as number,name:clock12(r.start_min)+'-'+clock12(r.end_min),teaching:true}])).values()].sort((a,b)=>a.start-b.start);

  if(!dates.length&&!slots.length)return <Empty>No sessions match this view.</Empty>;
  const dayList=dates.length?dates:[];
  if(!dayList.length)return <Empty>No sessions match this view.</Empty>;

  return <div className="official-grid-wrap">
    {editable&&<div className="toolbar" style={{fontSize:'.83rem',color:'var(--muted)'}}>Drag a session card onto an empty time slot to move it, or drop it onto another session to swap. Click any card to edit.</div>}
    <div className="table-scroll">
      <table className="official-grid">
        <thead>
          <tr>
            <th>Time / Day</th>
            {slots.map(sl=><th key={sl.start}>{clock12(sl.start)}–{clock12(sl.end)}</th>)}
          </tr>
        </thead>
        <tbody>
          {dayList.map((d,di)=>{
            const isCanonical=d.startsWith('WEEKDAY-');
            const dayName=isCanonical?(DAY_NAMES[Number(d.slice(8))]||d):new Date(d+'T12:00:00').toLocaleDateString('en-IN',{weekday:'long'});
            const dayRows=rows.filter(r=>r.day===d);
            const cells=[];
            let ci=0;
            while(ci<slots.length){
              const sl=slots[ci];
              if(!sl.teaching){
                if(di===0){
                  cells.push(<td key={sl.start} rowSpan={dayList.length} className="break-col"><span>{sl.name}</span></td>);
                }
                ci+=1;
                continue;
              }
              const starting=dayRows.filter(r=>r.start_min===sl.start);
              if(!starting.length){
                cells.push(<td
                  key={sl.start}
                  onDragOver={editable?e=>e.preventDefault():undefined}
                  onDrop={editable?e=>{
                    e.preventDefault();
                    if(dragged&&onDropSlot)onDropSlot(dragged,d,sl.start);
                    setDragged(null);
                  }:undefined}
                />);
                ci+=1;
                continue;
              }
              const maxEnd=Math.max(...starting.map(s=>s.end_min as number));
              let spanCnt=1;
              while(ci+spanCnt<slots.length&&slots[ci+spanCnt].teaching&&slots[ci+spanCnt].end<=maxEnd){
                spanCnt+=1;
              }
              cells.push(<td key={sl.start} colSpan={spanCnt}>
                {starting.map(r=>{
                  const short=shortTitle(r.subject_name,r.subject,r.session_type);
                  const mainLabel=isFaculty
                    ?`${r.section_name||r.section} · ${r.batch_name?r.batch_name+' ':''}${short} (${r.room_name||r.room})`
                    :`${r.batch_name?r.batch_name+' ':''}${short}${r.room&&r.room!==homeRoomId?' ('+(r.room_name||r.room)+')':''}`;
                  return <div
                    key={r.session_id}
                    className={'cell-entry'+(spanCnt>1?' is-span':'')+(r.recovery?' recovery':'')+(r.locked?' is-locked':'')+(r.completed?' is-done':'')}
                    draggable={editable&&!r.locked&&!r.completed}
                    onDragStart={editable?()=>setDragged(r):undefined}
                    onDragOver={editable?e=>e.preventDefault():undefined}
                    onDrop={editable?e=>{
                      e.preventDefault();
                      e.stopPropagation();
                      if(dragged&&dragged.session_id!==r.session_id&&onDropSwap)onDropSwap(dragged,r);
                      setDragged(null);
                    }:undefined}
                    onClick={onSelectSession?()=>onSelectSession(r):undefined}
                    style={onSelectSession?{cursor:'pointer'}:undefined}
                  >
                    <div className="inline" style={{justifyContent:'center',gap:'.25rem'}}>
                      <strong>{spanCnt>1?`← ${mainLabel} →`:mainLabel}</strong>
                      {r.locked&&<Lock size={11}/>}
                      {r.completed&&<CheckCircle2 size={11} color="var(--success)"/>}
                    </div>
                    {editable&&<small className="muted">{r.section_name||r.section} · {r.faculty}</small>}
                  </div>;
                })}
              </td>);
              ci+=spanCnt;
            }
            return <tr key={d}>
              <th>{dayName}{!isCanonical&&<><br/><small className="muted" style={{fontWeight:400,fontSize:'.72rem'}}>{fmtDate(d)}</small></>}</th>
              {cells}
            </tr>;
          })}
        </tbody>
      </table>
    </div>
  </div>;
}

export function OfficialTimetableSheets({
  termId,
  version,
  sessions,
  mode,
  filter,
  periods,
}: {
  termId:string;
  version:Row;
  sessions:Row[];
  mode:'section'|'faculty';
  filter:string;
  periods:Row[];
}){
  const terms=useData<Row[]>('academic-terms');
  const sections=useData<Row[]>('sections');
  const faculty=useData<Row[]>('faculty');
  const subjects=useData<Row[]>('subjects');
  const rooms=useData<Row[]>('rooms');
  const groups=useData<Row[]>('student-groups');
  const reqs=useData<Row[]>('teaching-requirements');
  const allocs=useData<Row[]>('faculty-allocations');
  const events=useData<Row[]>('calendar/events');
  const cfg=useData<Row>('settings');

  const term=(terms.data||[]).find(t=>t.academic_term_id===termId);
  const subMap=Object.fromEntries((subjects.data||[]).map(s=>[s.subject_code,s]));
  const secMap=Object.fromEntries((sections.data||[]).map(s=>[s.section_id,s]));
  const facMap=Object.fromEntries((faculty.data||[]).map(f=>[f.faculty_id,f]));
  const roomMap=Object.fromEntries((rooms.data||[]).map(r=>[r.room_id,r]));
  const grpMap=Object.fromEntries((groups.data||[]).map(g=>[g.group_id,g]));
  const termReqs=(reqs.data||[]).filter(r=>r.academic_term_id===termId);
  const reqMap=Object.fromEntries(termReqs.map(r=>[r.requirement_id,r]));
  const activeAllocs=(allocs.data||[]).filter(a=>a.status==='Active');

  const wp=version?.metrics?.weekly_preferences as Record<string,[number,number,string,string[]][]>|undefined;
  let masterSessions:Row[]=sessions;
  if(wp&&!version?.parent_id&&Object.keys(wp).length>0){
    const built:Row[]=[];
    let seq=0;
    for(const [rid,slots] of Object.entries(wp)){
      const req=reqMap[rid];
      if(!req)continue;
      const dur=Number(req.session_duration_minutes)||55;
      for(const [wd,startMin,roomId,fids] of slots){
        seq+=1;
        built.push({
          session_id:`master-${rid}-${seq}`,
          requirement_id:rid,
          day:`WEEKDAY-${wd}`,
          start_min:startMin,
          end_min:startMin+dur,
          room_id:roomId,
          faculty_ids:fids||[],
          locked:false,
          completed:false,
          recovery:false,
        });
      }
    }
    if(built.length)masterSessions=built;
  }else if(sessions.length){
    const byWeek=new Map<string,Row[]>();
    for(const s of sessions){
      const dt=new Date(String(s.day)+'T12:00:00Z');
      const diff=(dt.getUTCDay()+6)%7;
      dt.setUTCDate(dt.getUTCDate()-diff);
      const wk=dt.toISOString().slice(0,10);
      byWeek.set(wk,[...(byWeek.get(wk)||[]),s]);
    }
    const best=[...byWeek.entries()].sort((a,b)=>b[1].length-a[1].length||a[0].localeCompare(b[0]))[0]?.[1]||sessions;
    masterSessions=best.map(s=>({...s,day:`WEEKDAY-${(new Date(String(s.day)+'T12:00:00Z').getUTCDay()+6)%7}`}));
  }

  const enriched:Row[]=masterSessions.map(s=>{
    const r=reqMap[s.requirement_id]||{};
    const sub=subMap[r.subject_code]||{};
    const grp=grpMap[r.student_group_id||''];
    const rm=roomMap[s.room_id];
    return {
      ...s,
      section:r.section_id||'',
      section_name:secMap[r.section_id||'']?.section_name||r.section_id||'',
      subject:r.subject_code||'',
      subject_name:sub.subject_name||r.subject_code||'',
      session_type:r.session_type||'',
      batch_name:grp?.batch_name||'',
      room:s.room_id,
      room_name:rm?.room_name||s.room_id,
      faculty:s.faculty_ids.join(', '),
    };
  });

  const scheduleDates=[
    ['Commencement of semester',fmtDate(term?.commencement||term?.first_day)],
    ...(events.data||[]).filter(e=>e.academic_term_id===termId&&e.category==='Examination'&&e.approval==='Approved').sort((a,b)=>a.start_date.localeCompare(b.start_date)).slice(0,4).map(e=>[e.event_name,fmtDate(e.start_date)]),
    ['Last working day',fmtDate(term?.last_day||term?.teaching_cutoff||term?.end_date)],
  ];

  const institution=cfg.data?.institution||'Acharya Institute of Technology';
  const affiliation=cfg.data?.affiliation||'Affiliated to VTU, approved by AICTE, Accredited by NAAC and NBA';
  const department=cfg.data?.department||'Department of Computer Science and Engineering';
  const docCode=`${cfg.data?.document_code||'AIT/IQAC/CTT'}/${term?.academic_year||''}/V${version?.revision||1}`;
  const effFrom=fmtDate(term?.first_day||term?.commencement);

  if(mode==='faculty'){
    const activeFids=new Set<string>([...enriched.flatMap(s=>s.faculty_ids||[]),...activeAllocs.map(a=>a.faculty_id)]);
    const targetFaculty=(faculty.data||[]).filter(f=>f.status==='Active'&&(filter?f.faculty_id===filter:(!activeFids.size||activeFids.has(f.faculty_id))));
    if(!targetFaculty.length)return <Empty>No active faculty match this filter.</Empty>;
    return <div className="official-sheets">
      {targetFaculty.map(fac=>{
        const fid=fac.faculty_id;
        const fSess=enriched.filter(s=>s.faculty_ids.includes(fid));
        const totalHrs=(fSess.reduce((acc,s)=>acc+(s.end_min-s.start_min),0)/60).toFixed(1);
        const pairMap=new Map<string,Row[]>();
        for(const s of fSess){
          const key=s.subject+'::'+s.section;
          pairMap.set(key,[...(pairMap.get(key)||[]),s]);
        }
        for(const a of activeAllocs){
          if(a.faculty_id===fid&&reqMap[a.requirement_id]){
            const r=reqMap[a.requirement_id];
            const key=r.subject_code+'::'+r.section_id;
            if(!pairMap.has(key))pairMap.set(key,[]);
          }
        }
        const legend=[...pairMap.entries()].sort((a,b)=>a[0].localeCompare(b[0]));

        return <section key={fid} className="panel official-sheet">
          <div className="sheet-header">
            <div className="sheet-logo"><Brand/></div>
            <div className="sheet-titles">
              <h2>{institution.toUpperCase()}</h2>
              <p className="muted">{affiliation}</p>
              <h3>{department.toUpperCase()}</h3>
              <p>Faculty Timetable for AY {term?.academic_year} ({term?.designation} Semester)</p>
            </div>
            <div className="sheet-ref">
              <span>{docCode}</span>
              <strong>With Effect From: {effFrom}</strong>
            </div>
          </div>
          <div className="sheet-meta">
            <span><strong>Faculty:</strong> {fac.faculty_name}</span>
            <span><strong>Designation:</strong> {fac.designation||'Faculty'} · {fac.department_code}</span>
            <span><strong>Weekly Load:</strong> {totalHrs} hrs · {fac.email||'—'}</span>
          </div>
          <WeekGrid rows={fSess} periods={periods} isFaculty={true}/>
          <div className="sheet-bottom">
            <div className="table-scroll"><table className="legend-table">
              <thead><tr><th>S.N.</th><th>Course Code</th><th>Course Title</th><th>Class / Section</th><th>Type</th><th>Room(s)</th><th>Weekly Hrs</th></tr></thead>
              <tbody>
                {legend.length?legend.map(([key,list],i)=>{
                  const [scode,secId]=key.split('::');
                  const sub=subMap[scode]||{};
                  const rms=[...new Set(list.map(x=>x.room_name))].join(', ')||'—';
                  const hrs=(list.reduce((acc,x)=>acc+(x.end_min-x.start_min),0)/60).toFixed(1);
                  return <tr key={key}><td>{i+1}</td><td>{scode}</td><td>{sub.subject_name||scode}</td><td>{secMap[secId]?.section_name||secId}</td><td>{sub.subject_type||'Theory'}</td><td>{rms}</td><td>{hrs}h</td></tr>;
                }):<tr><td colSpan={7}>No subjects assigned in this timetable.</td></tr>}
              </tbody>
            </table></div>
            <div className="table-scroll"><table className="legend-table schedule-table">
              <thead><tr><th>Schedule</th><th>Date</th></tr></thead>
              <tbody>{scheduleDates.map(([k,dt])=><tr key={k}><td>{k}</td><td>{dt}</td></tr>)}</tbody>
            </table></div>
          </div>
          <div className="sheet-signatures"><span>TTO</span><span>HOD</span><span>DEAN-ACADEMICS</span><span>PRINCIPAL</span></div>
        </section>;
      })}
    </div>;
  }

  const targetSections=(sections.data||[]).filter(s=>s.academic_term_id===termId&&s.status==='Active'&&(!filter||s.section_id===filter));
  if(!targetSections.length)return <Empty>No active sections match this filter.</Empty>;

  return <div className="official-sheets">
    {targetSections.map(sec=>{
      const sid=sec.section_id;
      const sSess=enriched.filter(s=>s.section===sid);
      const coord=facMap[sec.class_incharge_id||'']?.faculty_name||'—';
      const homeRoomId=sec.preferred_room_id||'';
      const homeRoom=roomMap[homeRoomId]?.room_name||homeRoomId||'—';
      const secReqs=termReqs.filter(r=>r.section_id===sid&&subMap[r.subject_code]?.subject_type!=='NSS');
      const bySub=new Map<string,Row[]>();
      for(const r of secReqs)bySub.set(r.subject_code,[...(bySub.get(r.subject_code)||[]),r]);
      const subs=[...bySub.entries()].sort((a,b)=>a[0].localeCompare(b[0]));
      const nssSubs=(subjects.data||[]).filter(s=>s.status==='Active'&&Number(s.semester_number)===Number(sec.semester_number)&&s.subject_type==='NSS'&&!bySub.has(s.subject_code)).sort((a,b)=>a.subject_code.localeCompare(b.subject_code));

      return <section key={sid} className="panel official-sheet">
        <div className="sheet-header">
          <div className="sheet-logo"><Brand/></div>
          <div className="sheet-titles">
            <h2>{institution.toUpperCase()}</h2>
            <p className="muted">{affiliation}</p>
            <h3>{department.toUpperCase()}</h3>
            <p>Class Timetable for AY {term?.academic_year} ({term?.designation} Semester)</p>
          </div>
          <div className="sheet-ref">
            <span>{docCode}</span>
            <strong>With Effect From: {effFrom}</strong>
          </div>
        </div>
        <div className="sheet-meta">
          <span><strong>Sem &amp; Section:</strong> {sec.section_name}</span>
          <span><strong>Class Coordinator:</strong> {coord}</span>
          <span><strong>Room Number:</strong> {homeRoom}</span>
        </div>
        <WeekGrid rows={sSess} periods={periods} homeRoomId={homeRoomId}/>
        <div className="sheet-bottom">
          <div className="table-scroll"><table className="legend-table">
            <thead><tr><th>S.N.</th><th>Course Code</th><th>Course Title</th><th>L-T-P</th><th>Credits</th><th>Course Instructor</th><th>Email Address</th></tr></thead>
            <tbody>
              {subs.map(([scode,list],i)=>{
                const sub=subMap[scode]||{};
                const l=list.filter(r=>r.session_type==='Theory').reduce((a,r)=>a+r.sessions_per_week,0);
                const t=list.filter(r=>r.session_type==='Tutorial').reduce((a,r)=>a+r.sessions_per_week,0);
                const p=list.filter(r=>r.session_type==='Laboratory').reduce((a,r)=>a+Math.floor((r.sessions_per_week*r.session_duration_minutes)/55),0);
                const instLines:string[]=[];
                const emails:string[]=[];
                for(const r of list){
                  const names:string[]=[];
                  for(const a of activeAllocs.filter(x=>x.requirement_id===r.requirement_id)){
                    const f=facMap[a.faculty_id];
                    if(f?.faculty_name)names.push(f.faculty_name);
                    if(f?.email&&!emails.includes(f.email))emails.push(f.email);
                  }
                  if(names.length){
                    if(r.student_group_id){
                      const bn=grpMap[r.student_group_id]?.batch_name||r.student_group_id;
                      instLines.push(`${bn}: ${names.join(', ')}`);
                    }else if(r.session_type==='Laboratory'&&list.length>1){
                      instLines.push(`Lab: ${names.join(', ')}`);
                    }else{
                      instLines.push(names.join(', '));
                    }
                  }
                }
                return <tr key={scode}>
                  <td>{i+1}</td>
                  <td>{scode}</td>
                  <td>{sub.subject_name||scode}</td>
                  <td>{`${l}+${t}+${p}`}</td>
                  <td>{sub.credits??'—'}</td>
                  <td>{[...new Set(instLines)].join(' · ')||'—'}</td>
                  <td>{emails.join(', ')||'—'}</td>
                </tr>;
              })}
              {nssSubs.map((sub,j)=>{
                const qualFac=(faculty.data||[]).filter(f=>f.status==='Active'&&Array.isArray(f.qualified_subjects)&&(f.qualified_subjects.includes(sub.subject_code)||f.qualified_subjects.some((q:string)=>q.startsWith(sub.subject_code+':'))));
                return <tr key={sub.subject_code}>
                  <td>{subs.length+j+1}</td>
                  <td>{sub.subject_code}</td>
                  <td>{sub.subject_name||sub.subject_code}</td>
                  <td>0+0+2</td>
                  <td>{sub.credits??0}</td>
                  <td>{qualFac.map(f=>f.faculty_name).join(', ')||'—'}</td>
                  <td>{qualFac.map(f=>f.email).filter(Boolean).join(', ')||'—'}</td>
                </tr>;
              })}
            </tbody>
          </table></div>
          <div className="table-scroll"><table className="legend-table schedule-table">
            <thead><tr><th>Schedule</th><th>Date</th></tr></thead>
            <tbody>{scheduleDates.map(([k,dt])=><tr key={k}><td>{k}</td><td>{dt}</td></tr>)}</tbody>
          </table></div>
        </div>
        <div className="sheet-signatures"><span>TTO</span><span>HOD</span><span>DEAN-ACADEMICS</span><span>PRINCIPAL</span></div>
      </section>;
    })}
  </div>;
}

export function Impact({id}:{id:string}){
 const q=useData<Row[]>('timetables/'+id+'/impact');
 const [release,setRelease]=useState<string[]>([]),[msg,setMsg]=useState('');
 return <section className="panel pad"><h2>Current calendar impact</h2>{q.error?<Notice text={q.error.message}/>:q.data?.length?<><Table rows={q.data} action={r=>r.locked&&!r.completed?<label><input type="checkbox" checked={release.includes(r.session)} onChange={e=>setRelease(e.target.checked?[...release,r.session]:release.filter(v=>v!==r.session))}/>Release for draft</label>:null}/>{release.length>0&&<button onClick={async()=>{if(!window.confirm('Authorize these lock releases for a recovery draft?'))return;try{const job=await api('timetables/'+id+'/reschedule','POST',{release_locked:release});setMsg('Recovery job queued · '+job.id.slice(0,8));await refresh()}catch(e){setMsg(String(e))}}}>Generate with selected releases</button>}<Notice text={msg}/></>:<p>{q.isPending?'Checking calendar…':'All session assignments remain eligible under the current calendar.'}</p>}</section>
}

export function SemesterTools({term}:{term:string}){
 const terms=useData<Row[]>('academic-terms'),proposal=useData('calendar/proposed-last-day?term='+encodeURIComponent(term),!!term);
 const [source,setSource]=useState(''),[target,setTarget]=useState(''),[message,msg]=useState('');
 return <section className="panel pad"><h2>Semester planning</h2>{term&&proposal.data&&!proposal.data.official&&<div className="inline"><p>Proposed last instructional day · {proposal.data.proposed||'No teaching days'}</p><button disabled={!proposal.data.proposed} onClick={async()=>{try{await api('academic-terms/'+term,'PATCH',{last_day:proposal.data.proposed});await refresh();msg('Last instructional day confirmed.')}catch(e){msg(String(e))}}}>Confirm date</button></div>}<div className="field-grid">{[['Copy timing and weekday rules from',source,setSource],['Into semester',target,setTarget]].map(([name,value,setter]:any)=><label key={name}>{name}<select value={value} onChange={e=>setter(e.target.value)}><option value="">Select a semester</option>{terms.data?.map(t=><option key={t.academic_term_id} value={t.academic_term_id}>{t.academic_year} · {t.designation}</option>)}</select></label>)}</div><button disabled={!source||!target||source===target} onClick={async()=>{try{const r=await api('academic-terms/reuse','POST',{source_term:source,target_term:target});msg(r.copied+' rules copied.');await refresh()}catch(e){msg(String(e))}}}>Copy rules and periods</button><Notice text={message}/></section>
}

export function AvailabilityGrid({term}:{term:string}){
 const people=useData<Row[]>('faculty'),rules=useData<Row[]>('faculty-availability'),periods=useData<Row[]>('period-timings');
 const [person,setPerson]=useState(''),[message,msg]=useState('');
 const [leaveFaculty,setLeaveFaculty]=useState(''),[leaveStart,setLeaveStart]=useState(''),[leaveEnd,setLeaveEnd]=useState(''),[leaveRemarks,setLeaveRemarks]=useState(''),[leaveMsg,setLeaveMsg]=useState('');
 const activePeople=(people.data||[]).filter(p=>p.status==='Active');
 const facNames=Object.fromEntries((people.data||[]).map(p=>[p.faculty_id,p.faculty_name]));
 const times=(periods.data||[]).filter(p=>p.academic_term_id===term&&p.teaching_allowed).sort((a,b)=>a.start_time.localeCompare(b.start_time));
 const dateLeaves=(rules.data||[]).filter(r=>r.academic_term_id===term&&(r.effective_start_date||r.specific_date)).sort((a,b)=>String(a.effective_start_date||a.specific_date).localeCompare(String(b.effective_start_date||b.specific_date)));
 async function addLongLeave(e:React.FormEvent){
   e.preventDefault();
   const fid=leaveFaculty||person;
   if(!fid||!leaveStart){setLeaveMsg('Select a faculty member and leave start date.');return}
   const end=leaveEnd&&leaveEnd>=leaveStart?leaveEnd:leaveStart;
   try{
     await api('faculty-availability','POST',{
       availability_id:'LEAVE-'+crypto.randomUUID().slice(0,8).toUpperCase(),
       academic_term_id:term,
       faculty_id:fid,
       effective_start_date:leaveStart,
       effective_end_date:end,
       availability_type:'UNAVAILABLE',
       remarks:leaveRemarks.trim()||'Full-day leave',
     });
     setLeaveStart('');setLeaveEnd('');setLeaveRemarks('');
     setLeaveMsg(`Full-day leave saved (${fmtDate(leaveStart)} – ${fmtDate(end)}). Timetable generation will avoid all slots on these dates.`);
     await refresh();
   }catch(err){setLeaveMsg(String(err))}
 }
 async function removeLeave(id:string){
   try{await api('faculty-availability/'+encodeURIComponent(id),'DELETE');setLeaveMsg('Leave entry removed.');await refresh()}catch(err){setLeaveMsg(String(err))}
 }
 async function update(day:number,p:Row,value:string,old:Row|undefined){
   try{if(old&&value==='AVAILABLE'){await api('faculty-availability/'+old.availability_id,'DELETE')}else if(value!=='AVAILABLE'){
     const data={availability_id:old?.availability_id||'GRID-'+crypto.randomUUID(),academic_term_id:term,faculty_id:person,weekday:day,start_time:p.start_time,end_time:p.end_time,availability_type:value};
     await api('faculty-availability'+(old?'/'+old.availability_id:''),old?'PATCH':'POST',data)
   }await refresh();msg('Weekly availability saved.')}catch(e){msg(String(e))}
 }
 return <>
   <section className="panel pad">
     <h2>Long &amp; full-day faculty leave (considered before generation)</h2>
     <p className="muted" style={{marginBottom:'.9rem'}}>Add multi-day or week-long faculty leaves without selecting a specific time. Every date in the range is blocked as a full day off during semester timetable generation.</p>
     <form onSubmit={addLongLeave}>
       <div className="field-grid">
         <label>Faculty member *<select required value={leaveFaculty||person} onChange={e=>setLeaveFaculty(e.target.value)}><option value="">Select faculty…</option>{activePeople.map(p=><option key={p.faculty_id} value={p.faculty_id}>{p.faculty_name} ({p.faculty_id})</option>)}</select></label>
         <label>Leave start date *<input type="date" required value={leaveStart} onChange={e=>{setLeaveStart(e.target.value);if(!leaveEnd||leaveEnd<e.target.value)setLeaveEnd(e.target.value)}}/></label>
         <label>Leave end date *<input type="date" required min={leaveStart||undefined} value={leaveEnd} onChange={e=>setLeaveEnd(e.target.value)}/></label>
         <label>Remarks (optional)<input placeholder="e.g. Week-long medical leave, FDP" value={leaveRemarks} onChange={e=>setLeaveRemarks(e.target.value)}/></label>
       </div>
       <button className="primary">Add full-day leave</button>
     </form>
     <Notice text={leaveMsg}/>
     {dateLeaves.length>0&&<div className="table-scroll" style={{marginTop:'1rem'}}><table><thead><tr><th>Faculty</th><th>Dates</th><th>Scope</th><th>Remarks</th><th></th></tr></thead><tbody>{dateLeaves.map(r=>{const start=r.effective_start_date||r.specific_date;const end=r.effective_end_date||r.specific_date;const fullDay=r.start_time==='00:00'&&r.end_time==='23:59';return <tr key={r.availability_id}><td>{facNames[r.faculty_id]||r.faculty_id}</td><td>{fmtDate(start)}{end&&end!==start?` – ${fmtDate(end)}`:''}</td><td><span className="pill">{fullDay?'Full day off':`${r.start_time}–${r.end_time}`} · {label(String(r.availability_type||'UNAVAILABLE').toLowerCase())}</span></td><td>{r.remarks||'—'}</td><td><button type="button" onClick={()=>removeLeave(r.availability_id)}>Remove</button></td></tr>})}</tbody></table></div>}
   </section>
   <section className="panel pad"><h2>Weekly availability grid</h2><label>Faculty member<select value={person} onChange={e=>setPerson(e.target.value)}><option value="">Select faculty</option>{activePeople.map(p=><option key={p.faculty_id} value={p.faculty_id}>{p.faculty_name}</option>)}</select></label>{person&&<div className="table-scroll"><table><thead><tr><th>Period</th>{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(d=><th key={d}>{d}</th>)}</tr></thead><tbody>{times.map(p=><tr key={p.period_id}><th>{p.start_time}–{p.end_time}</th>{Array.from({length:7},(_,i)=>{const matching=rules.data?.filter(r=>r.academic_term_id===term&&r.faculty_id===person&&r.weekday===i&&!r.specific_date&&!r.effective_start_date&&!r.effective_end_date&&r.start_time<p.end_time&&r.end_time>p.start_time)||[];const old=matching.find(r=>r.start_time===p.start_time&&r.end_time===p.end_time);if(matching.some(r=>r!==old))return <td key={i}>{matching.map(r=>label(r.availability_type.toLowerCase())).join(', ')}</td>;return <td key={i}><select aria-label={p.period_name+' day '+i} value={old?.availability_type||'AVAILABLE'} onChange={e=>update(i,p,e.target.value,old)}>{['AVAILABLE','UNAVAILABLE','PREFERRED','AVOID'].map(v=><option key={v} value={v}>{label(v.toLowerCase())}</option>)}</select></td>})}</tr>)}</tbody></table></div>}<Notice text={message}/></section>
 </>;
}

export function CoverageTracker({term,sem}:{term:string;sem?:number|null}){
  const versions=useData<Row[]>('timetables',!!term);
  const sections=useData<Row[]>('sections',!!term);
  const faculty=useData<Row[]>('faculty',!!term);
  const rooms=useData<Row[]>('rooms',!!term);
  const groups=useData<Row[]>('student-groups',!!term);
  const termVersions=(versions.data||[]).filter(v=>v.academic_term_id===term);
  const preferred=termVersions.find(v=>v.status==='Published'&&v.mode!=='weekly')||termVersions.find(v=>v.mode!=='weekly')||termVersions[0];
  const [vid,setVid]=useState('');
  const activeVid=vid||preferred?.id||'';
  const cov=useData('teaching-coverage?version_id='+encodeURIComponent(activeVid),!!activeVid);
  const [reqFilter,setReqFilter]=useState('');
  const [msg,setMsg]=useState('');

  async function toggleComplete(sessionId:string,completed:boolean){
    try{
      await api('sessions/'+encodeURIComponent(sessionId)+'/complete?version_id='+encodeURIComponent(activeVid)+'&completed='+completed,'POST');
      setMsg(`Updated ${sessionId}.`);
      await refresh();
    }catch(e){setMsg(String(e))}
  }

  async function markPastCompleted(){
    const today=new Date().toISOString().slice(0,10);
    const ids=(cov.data?.sessions||[]).filter((s:Row)=>!s.completed&&s.day<=today).map((s:Row)=>s.session_id);
    if(!ids.length){setMsg('No uncompleted sessions dated on or before today.');return}
    try{
      await api('sessions/complete-batch','POST',{version_id:activeVid,session_ids:ids,completed:true});
      setMsg(`Marked ${ids.length} session(s) completed.`);
      await refresh();
    }catch(e){setMsg(String(e))}
  }

  if(!termVersions.length)return <><p className="eyebrow">Timetable management</p><h1>Teaching hour tracker</h1><Empty>Generate a timetable to view semester attendance totals and VTU scheme hours.</Empty></>;
  const semSecIds=sem?new Set((sections.data||[]).filter(s=>s.academic_term_id===term&&Number(s.semester_number)===sem).map(s=>s.section_id)):null;
  const secMap=Object.fromEntries((sections.data||[]).map(s=>[s.section_id,s.section_name]));
  const facMap=Object.fromEntries((faculty.data||[]).map(f=>[f.faculty_id,f.faculty_name]));
  const roomMap=Object.fromEntries((rooms.data||[]).map(r=>[r.room_id,r.room_name]));
  const grpMap=Object.fromEntries((groups.data||[]).map(g=>[g.group_id,g.batch_name]));
  const rows:Row[]=(cov.data?.rows||[]).filter((r:Row)=>!semSecIds||semSecIds.has(r.section));
  const rowIds=new Set(rows.map(r=>r.requirement));
  const rowMap=Object.fromEntries(rows.map(r=>[r.requirement,r]));
  const strictHours=!!cov.data?.enforce_semester_hours;
  const sessions:Row[]=(cov.data?.sessions||[]).filter((s:Row)=>rowIds.has(s.requirement_id)&&(!reqFilter||s.requirement_id===reqFilter));

  return <>
    <div className="title-row">
      <div><p className="eyebrow">Timetable management</p><h1>Teaching hour &amp; attendance tracker</h1></div>
      <div className="inline wrap">
        <button onClick={markPastCompleted}><CheckCircle2/> Confirm sessions up to today</button>
        <a className="button" href={'/api/v1/exports/teaching-coverage?version_id='+activeVid}><FileDown/> Export attendance &amp; coverage</a>
      </div>
    </div>
    <section className="panel pad">
      {!strictHours&&<div className="callout-orange"><strong>VTU Weekly Pattern + Calendar Projection:</strong> Classes follow the VTU weekly timetable and automatically skip holidays, examinations, events, and faculty leaves. <strong>Scheduled classes</strong> &amp; <strong>Working days</strong> give the conducted totals for manual attendance at semester end (VTU scheme hours are shown for reference only).</div>}
      <div className="field-grid">
        <label>Timetable revision<select value={activeVid} onChange={e=>setVid(e.target.value)}>{termVersions.map(v=><option key={v.id} value={v.id}>Revision {v.revision} · {v.mode} · {v.status}</option>)}</select></label>
        <label>Filter sessions by requirement<select value={reqFilter} onChange={e=>setReqFilter(e.target.value)}><option value="">All requirements</option>{rows.map(r=><option key={r.requirement} value={r.requirement}>{secMap[r.section]||r.section} · {r.subject_name}</option>)}</select></label>
      </div>
      <Notice text={msg}/>
      <div className="table-scroll">
        <table>
          <thead><tr><th>Subject &amp; section</th><th>Weekly</th><th>Working days</th><th>Scheduled (Attendance)</th><th>Completed</th><th>VTU target (Ref.)</th><th>Status</th></tr></thead>
          <tbody>
            {rows.map(r=>{const skipped=Math.max(0,(r.vtu_target_sessions||0)-(r.scheduled_sessions||0));return <tr key={r.requirement}>
              <td><strong>{secMap[r.section]||r.section} · {r.subject_name}</strong><br/><small className="muted">{r.subject}{r.student_group?' · '+(grpMap[r.student_group]||r.student_group):''}</small></td>
              <td>{r.weekly_sessions}/wk</td>
              <td>{r.working_days??'—'} days</td>
              <td><strong>{r.scheduled_sessions??0} classes</strong><br/><small className="muted">{(r.scheduled_minutes/60).toFixed(1)}h</small></td>
              <td>{r.completed_sessions??0} classes<br/><small className="muted">{(r.completed_minutes/60).toFixed(1)}h</small></td>
              <td>{r.vtu_target_sessions??'—'} classes<br/><small className="muted">{(r.required_minutes/60).toFixed(1)}h</small></td>
              <td>{strictHours?(r.shortage_minutes>0?<span className="pill warn">{(r.shortage_minutes/60).toFixed(1)}h short</span>:<span className="pill ok">Covered</span>):<span className={skipped?'pill':'pill ok'}>{skipped?`${skipped} skipped (holidays/leaves)`:'On schedule'}</span>}</td>
            </tr>})}
          </tbody>
        </table>
      </div>
    </section>
    <section className="panel pad">
      <h2>Session completion log</h2>
      <p className="muted" style={{marginBottom:'.8rem'}}>Confirm taught sessions directly in the app. Future scheduled sessions remain unconfirmed until marked complete.</p>
      <Table rows={sessions.map(s=>{const rq=rowMap[s.requirement_id];return {section:rq?(secMap[rq.section]||rq.section):'—',subject:rq?rq.subject_name:'—',date:s.day,time:clock(s.start_min)+'–'+clock(s.end_min),room:roomMap[s.room_id]||s.room_id,faculty:s.faculty_ids.map((f:string)=>facMap[f]||f).join(', '),recovery:s.recovery,completed:s.completed,_raw:s}})} columns={['section','subject','date','time','room','faculty','recovery','completed']} action={r=><button onClick={()=>toggleComplete(r._raw.session_id,!r._raw.completed)}>{r._raw.completed?<><RotateCcw/> Undo</>:<><CheckCircle2/> Mark completed</>}</button>}/>
    </section>
  </>;
}

export function ReportsCenter({term,user,sem}:{term:string;user?:Row;sem?:number|null}){
  const versions=useData<Row[]>('timetables',!!term);
  const sections=useData<Row[]>('sections',!!term);
  const faculty=useData<Row[]>('faculty',!!term);
  const subjects=useData<Row[]>('subjects',!!term);
  const allocs=useData<Row[]>('faculty-allocations',!!term);
  const reqs=useData<Row[]>('teaching-requirements',!!term);
  const rooms=useData<Row[]>('rooms',!!term);
  const termVersions=(versions.data||[]).filter(v=>v.academic_term_id===term);
  const [vid,setVid]=useState('');
  const [section,setSection]=useState('');
  const [fac,setFac]=useState('');
  const [room,setRoom]=useState('');
  const [emailOpen,setEmailOpen]=useState(false);
  const activeVid=vid||termVersions[0]?.id||'';
  const current=termVersions.find(v=>v.id===activeVid);
  const query='version_id='+encodeURIComponent(activeVid)+(section?'&section='+encodeURIComponent(section):'')+(fac?'&faculty='+encodeURIComponent(fac):'')+(room?'&room='+encodeURIComponent(room):'');
  const termSecs=(sections.data||[]).filter(s=>s.academic_term_id===term&&(!sem||Number(s.semester_number)===sem));
  const semSubCodes=sem?new Set((subjects.data||[]).filter(s=>Number(s.semester_number)===sem).map(s=>s.subject_code)):null;
  const secIds=new Set(termSecs.map(s=>s.section_id));
  const termReqIds=new Set((reqs.data||[]).filter(r=>r.academic_term_id===term&&(secIds.has(r.section_id)||!sem||semSubCodes?.has(r.subject_code))).map(r=>r.requirement_id));
  const semAllocFids=new Set((allocs.data||[]).filter(a=>a.status==='Active'&&termReqIds.has(a.requirement_id)).map(a=>a.faculty_id));
  const scopedFaculty=(faculty.data||[]).filter(f=>f.status==='Active'&&(!sem||semAllocFids.has(f.faculty_id)||(f.qualified_subjects||[]).some((q:string)=>semSubCodes?.has(String(q).split(':')[0]))));

  if(!termVersions.length)return <><p className="eyebrow">Administration</p><h1>Reports and exports</h1><Empty>Generate a timetable for this semester before exporting reports. <Link to="/generate">Open generation</Link></Empty></>;

  return <>
    <div className="title-row">
      <div><p className="eyebrow">Administration</p><h1>Reports and exports</h1></div>
      <button onClick={()=>window.print()}><Printer/> Print view</button>
    </div>
    <section className="panel pad">
      <h2>Official timetables &amp; filtered exports</h2>
      <div className="field-grid">
        <label>Timetable revision<select value={activeVid} onChange={e=>setVid(e.target.value)}>{termVersions.map(v=><option key={v.id} value={v.id}>Revision {v.revision} · {v.mode} · {v.status}</option>)}</select></label>
        <label>Filter by section (Students)<select value={section} onChange={e=>setSection(e.target.value)}><option value="">All sections</option>{termSecs.map(s=><option key={s.section_id} value={s.section_id}>{s.section_name}</option>)}</select></label>
        <label>Filter by faculty (Teachers)<select value={fac} onChange={e=>setFac(e.target.value)}><option value="">All faculty</option>{scopedFaculty.map(f=><option key={f.faculty_id} value={f.faculty_id}>{f.faculty_name}</option>)}</select></label>
        <label>Filter by room<select value={room} onChange={e=>setRoom(e.target.value)}><option value="">All rooms</option>{(rooms.data||[]).filter(r=>r.status==='Active').map(r=><option key={r.room_id} value={r.room_id}>{r.room_name}</option>)}</select></label>
      </div>
      <div className="inline wrap">
        <a className="primary" href={'/api/v1/exports/timetable/pdf?view=section&version_id='+encodeURIComponent(activeVid)+(section?'&section='+encodeURIComponent(section):'')}><FileDown/> Class timetable PDF (Students)</a>
        <a className="primary" href={'/api/v1/exports/timetable/pdf?view=faculty&version_id='+encodeURIComponent(activeVid)+(fac?'&faculty='+encodeURIComponent(fac):'')}><FileDown/> Faculty timetable PDF (Teachers)</a>
        {user?.role==='admin'&&<button type="button" onClick={()=>setEmailOpen(true)}><Mail/> Email PDFs to faculty</button>}
        <a className="button" href={'/api/v1/exports/timetable/excel?'+query}><FileDown/> Excel workbook</a>
        {current?.mode!=='weekly'&&<a className="button" href={'/api/v1/exports/timetable/ics?'+query}><FileDown/> ICS calendar</a>}
      </div>
    </section>
    {emailOpen&&<EmailFacultyModal term={term} versionId={activeVid} close={()=>setEmailOpen(false)}/>}
    <div className="dash-columns">
      <section className="panel pad">
        <h2>Department analytical reports</h2>
        <p className="muted" style={{marginBottom:'1rem'}}>Export structured Excel reports for institutional review.</p>
        <div className="inline wrap">
          <a className="button" href={'/api/v1/exports/workload?version_id='+activeVid}><FileDown/> Faculty workload (.xlsx)</a>
          <a className="button" href={'/api/v1/exports/teaching-coverage?version_id='+activeVid}><FileDown/> Attendance &amp; coverage (.xlsx)</a>
          <Link className="button" to="/course-allotment">Course allotment sheet</Link>
          <a className="button" href={'/api/v1/exports/course-allotment/pdf?term='+encodeURIComponent(term)+(sem?'&sem='+sem:'')}><FileDown/> Course allotment PDF</a>
        </div>
      </section>
      <section className="panel pad">
        <h2>Revision summary</h2>
        {current&&<p className="muted">Revision {current.revision} ({current.status}) · {current.metrics.scheduled_sessions} sessions · {current.metrics.hard_violations===0?'Clash-free':`${current.metrics.hard_violations} conflicts`}.</p>}
      </section>
    </div>
  </>;
}

export function CourseAllotment({term,sem}:{term:string;sem?:number|null}){
  const q=useData('planning/course-allotment?term='+encodeURIComponent(term)+(sem?'&sem='+sem:''),!!term);
  const [hideEmpty,setHideEmpty]=useState(false);

  if(!term)return <Empty>Select an active academic semester to view the course allotment sheet.</Empty>;
  if(q.isPending)return <p>Building course allotment sheet…</p>;
  if(q.error)return <Notice text={q.error.message}/>;
  const data=q.data;
  const allRows:Row[]=data?.rows||[];
  const rows=hideEmpty?allRows.filter(r=>r.teaching_hours>0||r.class_teacher):allRows;
  const pending:Row[]=data?.pending||[];

  return <>
    <div className="title-row">
      <div>
        <p className="eyebrow">Academic management</p>
        <h1>Semester course allotment</h1>
      </div>
      <div className="inline wrap toolbar" style={{padding:0,border:0}}>
        <label className="inline" style={{fontSize:'.85rem'}}><input type="checkbox" checked={hideEmpty} onChange={e=>setHideEmpty(e.target.checked)}/>Allocated staff only</label>
        <a className="primary" href={'/api/v1/exports/course-allotment/pdf?term='+encodeURIComponent(term)+(sem?'&sem='+sem:'')}><FileDown/> Download PDF</a>
        <a className="button" href={'/api/v1/exports/course-allotment/excel?term='+encodeURIComponent(term)+(sem?'&sem='+sem:'')}><FileDown/> Excel (.xlsx)</a>
        <button type="button" onClick={()=>window.print()}><Printer/> Print sheet</button>
      </div>
    </div>

    <section className="panel official-sheet">
      <div className="sheet-header">
        <div className="sheet-logo"><Brand/></div>
        <div className="sheet-titles">
          <h2>{(data.institution||'Acharya Institute of Technology').toUpperCase()}</h2>
          <h3>{data.department||'Department of Computer Science and Engineering'}</h3>
          <p><strong>Course Allotment for {data.designation} Semester - {data.academic_year}</strong></p>
        </div>
        <div className="sheet-ref">
          <strong>DATE: {data.date}</strong>
          <span>Term: {data.term_id}</span>
        </div>
      </div>

      <div className="table-scroll">
        <table className="official-grid allotment-grid">
          <thead>
            <tr>
              <th>Sl. No.</th>
              <th style={{minWidth:'160px'}}>Name of the Staff</th>
              <th>Course 1</th><th>No of Hours</th>
              <th>Course 2</th><th>No of Hours</th>
              <th>Course 3</th><th>Hours</th>
              <th>Lab-1</th><th>Hours</th>
              <th>Lab-2</th><th>Hours</th>
              <th>Lab-3</th><th>Hours</th>
              <th>Class Teacher</th>
              <th>Teaching Hours</th>
              <th>Signature</th>
            </tr>
          </thead>
          <tbody>
            {rows.length?rows.map((r,idx)=><tr key={r.faculty_id}>
              <td>{idx+1}</td>
              <td style={{textAlign:'left',fontWeight:600}}>{r.faculty_name}</td>
              <td>{r.courses[0]?.name||''}</td><td>{r.courses[0]?.hours??''}</td>
              <td>{r.courses[1]?.name||''}</td><td>{r.courses[1]?.hours??''}</td>
              <td>{r.courses[2]?.name||''}</td><td>{r.courses[2]?.hours??''}</td>
              <td>{r.labs[0]?.name||''}</td><td>{r.labs[0]?.hours??''}</td>
              <td>{r.labs[1]?.name||''}</td><td>{r.labs[1]?.hours??''}</td>
              <td>{r.labs[2]?.name||''}</td><td>{r.labs[2]?.hours??''}</td>
              <td><strong>{r.class_teacher||''}</strong></td>
              <td className="allotment-total">{r.teaching_hours}</td>
              <td></td>
            </tr>):<tr><td colSpan={17}>No faculty allocations found for this semester.</td></tr>}
          </tbody>
        </table>
      </div>

      <div style={{marginTop:'.8rem',fontSize:'.84rem'}}>
        <strong>Pending Courses: </strong>
        {pending.length
          ?<span>{pending.map(p=>`${p.section_name||p.section_id} ${p.short_name} (${p.hours}h)`).join(', ')}</span>
          :<span className="muted">None (all configured requirements are allotted)</span>}
      </div>

      <div className="sheet-signatures"><span>TTO</span><span>HOD</span><span>DEAN-ACADEMICS</span><span>PRINCIPAL</span></div>
    </section>
  </>;
}

export function TimetableReport({term,sem}:{term:string;sem?:number|null}){
  const versions=useData<Row[]>('timetables',!!term);
  const periods=useData<Row[]>('period-timings',!!term);
  const sections=useData<Row[]>('sections',!!term);
  const termVersions=(versions.data||[]).filter(v=>v.academic_term_id===term&&v.mode!=='weekly');
  const preferred=termVersions.find(v=>v.status==='Published')||termVersions[0];
  const [vid,setVid]=useState('');
  const [sectionFilter,setSectionFilter]=useState('');
  const [showSheets,setShowSheets]=useState(true);
  const activeVid=vid||preferred?.id||'';
  const semQuery=sem?`&sem=${sem}`:'';
  const rep=useData<Row>('planning/timetable-report?version_id='+encodeURIComponent(activeVid)+semQuery,!!activeVid);
  const detail=useData<Row>('timetables/'+encodeURIComponent(activeVid),!!activeVid&&showSheets);

  if(!termVersions.length)return <><p className="eyebrow">Timetable management</p><h1>Timetable report</h1><Empty>Generate a semester timetable first to view total subject hours, coverage, and workload metrics. <Link to="/generate">Generate timetable</Link></Empty></>;

  const sm=rep.data?.summary;
  const bySubject:Row[]=rep.data?.by_subject||[];
  const bySection:Row[]=rep.data?.by_section||[];
  const byFaculty:Row[]=rep.data?.by_faculty||[];
  const byReq:Row[]=(rep.data?.by_requirement||[]).filter((r:Row)=>!sectionFilter||r.section_id===sectionFilter);
  const activeVer=termVersions.find(v=>v.id===activeVid)||preferred;
  const termPeriods=(periods.data||[]).filter(p=>p.academic_term_id===term);
  const semSecs=(sections.data||[]).filter(s=>s.academic_term_id===term&&s.status==='Active'&&(!sem||Number(s.semester_number)===sem));

  return <>
    <div className="title-row">
      <div><p className="eyebrow">Timetable management</p><h1>Complete timetable report</h1></div>
      <div className="inline wrap">
        <a className="primary" href={'/api/v1/exports/timetable-report?version_id='+encodeURIComponent(activeVid)+semQuery}><FileDown/> Export full report (.xlsx)</a>
        <a className="button" href={'/api/v1/exports/timetable/pdf?view=section&version_id='+encodeURIComponent(activeVid)+(sectionFilter?'&section='+encodeURIComponent(sectionFilter):'')}><FileDown/> Timetable PDF</a>
        <button type="button" onClick={()=>window.print()}><Printer/> Print report</button>
      </div>
    </div>

    <section className="panel pad">
      <div className="field-grid">
        <label>Timetable revision<select value={activeVid} onChange={e=>setVid(e.target.value)}>{termVersions.map(v=><option key={v.id} value={v.id}>Revision {v.revision} · {v.mode} · {v.status}</option>)}</select></label>
        <label>Filter detail / timetable by section<select value={sectionFilter} onChange={e=>setSectionFilter(e.target.value)}><option value="">All sections ({semSecs.length})</option>{semSecs.map(s=><option key={s.section_id} value={s.section_id}>{s.section_name}</option>)}</select></label>
      </div>
      {rep.error&&<Notice text={rep.error.message}/>}
      {sm&&<div className="stat-grid" style={{margin:'1rem 0 0'}}>
        <div className="stat"><span className="stat-icon"><Clock3 size={21}/></span><strong>{sm.scheduled_hours}h</strong><small>Scheduled hours · {sm.total_sessions} classes ({sm.sections_count} sections)</small></div>
        <div className="stat"><span className="stat-icon"><ShieldCheck size={21}/></span><strong>{sm.coverage_percent}%</strong><small>Coverage · {sm.scheduled_hours}h / {sm.required_hours}h ({sm.shortage_hours}h short)</small></div>
        <div className="stat"><span className="stat-icon"><CalendarDays size={21}/></span><strong>{sm.working_days} days</strong><small>Working days · {sm.holiday_days} holidays · {sm.exam_days} exam days</small></div>
        <div className="stat"><span className="stat-icon"><BookOpen size={21}/></span><strong>{sm.subjects_count} subjects</strong><small>{sm.nss_count?`+${sm.nss_count} NSS legend · `:''}{sm.faculty_count} active faculty</small></div>
      </div>}
    </section>

    <section className="panel pad" style={{marginTop:'1rem'}}>
      <h2>Total hours &amp; coverage per subject</h2>
      <p className="muted" style={{marginBottom:'.75rem'}}>Aggregated teaching hours across active sections{sem?` in Semester ${sem}`:''}. NSS / Activity courses appear in the bottom timetable table and are excluded from slot totals.</p>
      <div className="table-scroll">
        <table style={{fontSize:'.85rem'}}>
          <thead><tr>
            <th>Code</th><th>Subject Name</th><th>Type</th><th>Sections</th><th>Instructors</th>
            <th style={{textAlign:'right',whiteSpace:'nowrap'}}>Weekly Hrs</th>
            <th style={{textAlign:'right',whiteSpace:'nowrap'}}>Classes</th>
            <th style={{textAlign:'right',whiteSpace:'nowrap'}}>Total Hrs</th>
            <th style={{textAlign:'right',whiteSpace:'nowrap'}}>Required Hrs</th>
            <th style={{textAlign:'right',whiteSpace:'nowrap'}}>Shortage</th>
            <th>Coverage</th>
          </tr></thead>
          <tbody>
            {bySubject.map(r=><tr key={r.subject_code}>
              <td style={{whiteSpace:'nowrap'}}><strong>{r.subject_code}</strong></td>
              <td style={{minWidth:'180px'}}>{r.subject_name}</td>
              <td><span className="pill">{r.legend_only?'NSS':r.subject_type}</span></td>
              <td style={{minWidth:'140px'}}>{r.section_names}</td>
              <td style={{minWidth:'190px'}}>{r.instructors}</td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}>{r.legend_only?'—':`${r.weekly_hours}h`}</td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}>{r.legend_only?'—':r.scheduled_sessions}</td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}><strong>{r.legend_only?'—':`${r.scheduled_hours}h`}</strong></td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}>{r.legend_only?'—':`${r.required_hours}h`}</td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}>{r.legend_only?'—':`${r.shortage_hours}h`}</td>
              <td>{r.legend_only?<span className="pill">Legend only</span>:<span className={r.shortage_hours>0?'pill warn':'pill ok'}>{r.coverage_percent}%</span>}</td>
            </tr>)}
            {sm&&<tr style={{background:'#f8fafc'}}>
              <td colSpan={6}><strong>Grand Total ({sm.subjects_count} scheduled subjects)</strong></td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}><strong>{sm.total_sessions}</strong></td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}><strong>{sm.scheduled_hours}h</strong></td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}><strong>{sm.required_hours}h</strong></td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}><strong>{sm.shortage_hours}h</strong></td>
              <td><span className={sm.shortage_hours>0?'pill warn':'pill ok'}>{sm.coverage_percent}%</span></td>
            </tr>}
          </tbody>
        </table>
      </div>
    </section>

    <div className="dash-columns" style={{gridTemplateColumns:'minmax(0,1fr) minmax(0,1fr)',marginTop:'1rem'}}>
      <section className="panel pad">
        <h2>Section-wise coverage summary</h2>
        <div className="table-scroll">
          <table style={{fontSize:'.85rem'}}>
            <thead><tr><th>Section</th><th>Room</th><th style={{textAlign:'right',whiteSpace:'nowrap'}}>Days</th><th style={{textAlign:'right',whiteSpace:'nowrap'}}>Subjects</th><th style={{textAlign:'right',whiteSpace:'nowrap'}}>Classes</th><th style={{textAlign:'right',whiteSpace:'nowrap'}}>Scheduled / Req</th><th>Coverage</th></tr></thead>
            <tbody>
              {bySection.map(r=><tr key={r.section_id}>
                <td style={{whiteSpace:'nowrap'}}><strong>{r.section_name}</strong></td>
                <td style={{whiteSpace:'nowrap'}}>{r.preferred_room}</td>
                <td style={{textAlign:'right'}}>{r.working_days}</td>
                <td style={{textAlign:'right'}}>{r.subjects_count}</td>
                <td style={{textAlign:'right'}}>{r.scheduled_sessions}</td>
                <td style={{textAlign:'right',whiteSpace:'nowrap'}}>{r.scheduled_hours}h / {r.required_hours}h</td>
                <td><span className={r.shortage_hours>0?'pill warn':'pill ok'}>{r.coverage_percent}%</span></td>
              </tr>)}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel pad">
        <h2>Faculty teaching load summary</h2>
        <div className="table-scroll">
          <table style={{fontSize:'.85rem'}}>
            <thead><tr><th>Faculty</th><th>Subjects</th><th>Sections</th><th style={{textAlign:'right',whiteSpace:'nowrap'}}>Weekly</th><th style={{textAlign:'right',whiteSpace:'nowrap'}}>Semester</th><th>Utilization</th></tr></thead>
            <tbody>
              {byFaculty.map(r=><tr key={r.faculty_id}>
                <td style={{minWidth:'155px'}}><strong>{r.faculty_name}</strong><br/><small className="muted">{r.designation}</small></td>
                <td>{r.subjects}</td>
                <td>{r.sections}</td>
                <td style={{textAlign:'right',whiteSpace:'nowrap'}}>{r.weekly_hours}h{r.max_weekly_hours?` / ${r.max_weekly_hours}h`:''}</td>
                <td style={{textAlign:'right',whiteSpace:'nowrap'}}>{r.scheduled_hours}h ({r.scheduled_sessions})</td>
                <td>{r.utilization_percent!=null?<span className={r.utilization_percent>100?'pill warn':'pill ok'}>{r.utilization_percent}%</span>:'—'}</td>
              </tr>)}
            </tbody>
          </table>
        </div>
      </section>
    </div>

    <section className="panel pad" style={{marginTop:'1rem'}}>
      <h2>Detailed subject × section breakdown</h2>
      <div className="table-scroll">
        <table style={{fontSize:'.85rem'}}>
          <thead><tr><th>Section</th><th>Subject</th><th>Type</th><th>Instructors</th><th style={{textAlign:'right',whiteSpace:'nowrap'}}>Weekly</th><th style={{textAlign:'right',whiteSpace:'nowrap'}}>Classes</th><th style={{textAlign:'right',whiteSpace:'nowrap'}}>Hours / Target</th><th>Coverage</th></tr></thead>
          <tbody>
            {byReq.map(r=><tr key={r.requirement_id}>
              <td style={{whiteSpace:'nowrap'}}>{r.section_name}{r.student_group?` · ${r.student_group}`:''}</td>
              <td style={{minWidth:'180px'}}><strong>{r.subject_code}</strong> · {r.subject_name}</td>
              <td><span className="pill">{r.session_type}</span></td>
              <td style={{minWidth:'170px'}}>{r.instructors}</td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}>{r.weekly_sessions}/wk</td>
              <td style={{textAlign:'right'}}>{r.scheduled_sessions}</td>
              <td style={{textAlign:'right',whiteSpace:'nowrap'}}>{r.scheduled_hours}h / {r.required_hours}h</td>
              <td><span className={r.shortage_hours>0?'pill warn':'pill ok'}>{r.coverage_percent}%</span></td>
            </tr>)}
          </tbody>
        </table>
      </div>
    </section>

    <section className="panel pad" style={{marginTop:'1rem'}}>
      <div className="panel-head" style={{padding:0,border:0,marginBottom:showSheets?'1rem':0}}>
        <div><h2>Official timetable sheets</h2><small className="muted">Class grid and bottom course legend matching this report.</small></div>
        <button type="button" onClick={()=>setShowSheets(!showSheets)}>{showSheets?'Hide timetable preview':'Show timetable preview'}</button>
      </div>
      {showSheets&&detail.data&&activeVer&&<OfficialTimetableSheets termId={term} version={activeVer} sessions={detail.data.sessions||[]} mode="section" filter={sectionFilter} periods={termPeriods}/>}
    </section>
  </>;
}
