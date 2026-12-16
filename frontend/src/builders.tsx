import {useEffect,useMemo,useState} from 'react';
import {Plus,Trash2,Sparkles,CheckCircle2,AlertTriangle,Layers,Clock3,Users,BookOpen,CalendarCheck2,Search} from 'lucide-react';
import {api,useData,Row,refresh} from './services';
import {isFacultyForSemester,matchesTermSemester} from './records';
import {Notice} from './ui';

const WEEKDAYS=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];

export function SectionsQuickBuilder({term,sem}:{term:string;sem?:number|null}){
  const rooms=useData<Row[]>('rooms');
  const existingSections=useData<Row[]>('sections',!!term);
  const [open,setOpen]=useState(false);
  const [rows,setRows]=useState([
    {section_id:sem?`${sem}A`:'CSE-4A',section_name:sem?`${sem}A`:'CSE-4A',semester_number:sem||4,student_strength:60,preferred_room_id:''},
    {section_id:sem?`${sem}B`:'CSE-4B',section_name:sem?`${sem}B`:'CSE-4B',semester_number:sem||4,student_strength:60,preferred_room_id:''},
  ]);
  const [createBatches,setCreateBatches]=useState(true);
  const [batchCount,setBatchCount]=useState(2);
  const [msg,setMsg]=useState('');
  const [busy,setBusy]=useState(false);

  if(!term)return null;
  const classrooms=(rooms.data||[]).filter(r=>r.status==='Active'&&r.room_type==='Classroom');
  const savedUsedRooms=new Set((existingSections.data||[]).filter(s=>s.academic_term_id===term&&s.status!=='Archived'&&s.preferred_room_id&&!rows.some(r=>r.section_id.trim()===s.section_id)).map(s=>s.preferred_room_id));

  async function saveAll(){
    setBusy(true);setMsg('');
    try{
      const secItems=rows.filter(r=>r.section_name.trim()).map(r=>({
        section_id:(r.section_id||'').trim()||('SEC-'+Math.random().toString(36).slice(2,7).toUpperCase()),
        academic_term_id:term,
        department_code:'CSE',
        semester_number:Number(r.semester_number),
        section_name:r.section_name.trim(),
        student_strength:Number(r.student_strength),
        preferred_room_id:r.preferred_room_id||null,
        status:'Active',
      }));
      await api('sections/batch','POST',{items:secItems,mode:'upsert'});
      if(createBatches&&batchCount>=2){
        const batches:Row[]=[];
        for(const sec of secItems){
          const base=Math.floor(sec.student_strength/batchCount);
          let rem=sec.student_strength%batchCount;
          for(let i=1;i<=batchCount;i++){
            const size=base+(rem>0?1:0);
            if(rem>0)rem--;
            batches.push({
              group_id:`${sec.section_id}-${i}`,
              section_id:sec.section_id,
              batch_name:`Batch ${i}`,
              batch_strength:size,
              group_type:'Partition',
              partition_id:sec.section_id,
            });
          }
        }
        await api('student-groups/batch','POST',{items:batches,mode:'upsert'});
      }
      setMsg(`Saved ${secItems.length} sections${createBatches?' and lab batches':''}.`);
      setOpen(false);
      await refresh();
    }catch(e){setMsg(String(e))}finally{setBusy(false)}
  }

  return <section className="panel pad">
    <div className="panel-head" style={{padding:0,border:0,marginBottom:open?'1rem':0}}>
      <div><h2><Layers size={18}/> Quick section &amp; batch creator</h2><small className="muted">Configure multiple sections in the app without using Excel.</small></div>
      <button type="button" onClick={()=>setOpen(!open)}>{open?'Hide builder':'Quick create sections'}</button>
    </div>
    {open&&<>
      <div className="table-scroll">
        <table>
          <thead><tr><th>Section name</th><th>Semester #</th><th>Strength</th><th>Preferred classroom</th><th></th></tr></thead>
          <tbody>
            {rows.map((r,idx)=><tr key={idx}>
              <td><input value={r.section_name} onChange={e=>setRows(rows.map((x,i)=>i===idx?{...x,section_name:e.target.value}:x))}/></td>
              <td><input type="number" min={1} max={10} value={r.semester_number} onChange={e=>setRows(rows.map((x,i)=>i===idx?{...x,semester_number:+e.target.value}:x))}/></td>
              <td><input type="number" min={1} value={r.student_strength} onChange={e=>setRows(rows.map((x,i)=>i===idx?{...x,student_strength:+e.target.value}:x))}/></td>
              <td><select value={r.preferred_room_id} onChange={e=>setRows(rows.map((x,i)=>i===idx?{...x,preferred_room_id:e.target.value}:x))}>
                <option value="">Any classroom</option>
                {classrooms.filter(c=>c.room_id===r.preferred_room_id||(!savedUsedRooms.has(c.room_id)&&!rows.some((x,j)=>j!==idx&&x.preferred_room_id===c.room_id))).map(c=><option key={c.room_id} value={c.room_id}>{c.room_name} (Cap {c.capacity})</option>)}
              </select></td>
              <td><button type="button" onClick={()=>setRows(rows.filter((_,i)=>i!==idx))}><Trash2 size={15}/></button></td>
            </tr>)}
          </tbody>
        </table>
      </div>
      <div className="inline wrap" style={{marginTop:'1rem'}}>
        <button type="button" onClick={()=>setRows([...rows,{section_id:'',section_name:'',semester_number:4,student_strength:60,preferred_room_id:''}])}><Plus/>Add row</button>
        <label className="inline"><input type="checkbox" checked={createBatches} onChange={e=>setCreateBatches(e.target.checked)}/>Auto-split into</label>
        {createBatches&&<input aria-label="Batches per section" type="number" min={2} max={4} style={{width:'72px'}} value={batchCount} onChange={e=>setBatchCount(+e.target.value)}/>}
        {createBatches&&<span className="muted">lab batches each</span>}
        <button type="button" className="primary" disabled={busy||!rows.length} onClick={saveAll}>{busy?'Saving…':'Save sections'}</button>
      </div>
    </>}
    <Notice text={msg}/>
  </section>;
}

export function BatchSplitter({term,sem}:{term:string;sem?:number|null}){
  const sections=useData<Row[]>('sections');
  const [sectionId,setSectionId]=useState('');
  const [count,setCount]=useState(2);
  const [groupType,setGroupType]=useState<'Partition'|'Elective'>('Partition');
  const [msg,setMsg]=useState('');
  const [busy,setBusy]=useState(false);

  const termSections=(sections.data||[]).filter(s=>s.academic_term_id===term&&s.status==='Active'&&(!sem||Number(s.semester_number)===sem));
  const chosen=termSections.find(s=>s.section_id===sectionId);

  async function split(){
    if(!chosen)return;
    setBusy(true);setMsg('');
    try{
      const base=Math.floor(chosen.student_strength/count);
      let rem=chosen.student_strength%count;
      const items=[];
      for(let i=1;i<=count;i++){
        const size=base+(rem>0?1:0);
        if(rem>0)rem--;
        items.push({
          group_id:`${chosen.section_id}-${groupType==='Elective'?'EL':'B'}${i}`,
          section_id:chosen.section_id,
          batch_name:groupType==='Elective'?`Elective Group ${i}`:`Batch ${i}`,
          batch_strength:size,
          group_type:groupType,
          partition_id:groupType==='Elective'?`${chosen.section_id}-EL-${i}`:chosen.section_id,
        });
      }
      await api('student-groups/batch','POST',{items,mode:'upsert'});
      setMsg(`Created ${items.length} batches for ${chosen.section_name}.`);
      await refresh();
    }catch(e){setMsg(String(e))}finally{setBusy(false)}
  }

  if(!term||!termSections.length)return null;
  return <section className="panel pad">
    <h2>Split section into laboratory batches</h2>
    <div className="field-grid">
      <label>Section<select value={sectionId} onChange={e=>setSectionId(e.target.value)}><option value="">Select section…</option>{termSections.map(s=><option key={s.section_id} value={s.section_id}>{s.section_name} ({s.student_strength} students)</option>)}</select></label>
      <label>Number of batches<input type="number" min={2} max={6} value={count} onChange={e=>setCount(Math.max(2,+e.target.value))}/></label>
      <label>Group type<select value={groupType} onChange={e=>setGroupType(e.target.value as any)}><option value="Partition">Disjoint Lab Partition (parallel labs allowed)</option><option value="Elective">Elective Group</option></select></label>
    </div>
    <button type="button" className="primary" disabled={!chosen||busy} onClick={split}><Sparkles/> Create {count} batches</button>
    <Notice text={msg}/>
  </section>;
}

type BatchDraft={checked:boolean;code:string;name:string;sessionType:string;spw:number;duration:number;totalClasses:number;roomType:string;maxPerDay:number};

export function RequirementsBuilder({term,sem}:{term:string;sem?:number|null}){
  const subjects=useData<Row[]>('subjects');
  const sections=useData<Row[]>('sections');
  const groups=useData<Row[]>('student-groups');
  const terms=useData<Row[]>('academic-terms');
  const wdays=useData<Row[]>('working-days');
  const workingStats=useData<Record<string,Row[]>>('calendar/working-days?term='+encodeURIComponent(term),!!term);
  const activeTerm=(terms.data||[]).find(t=>t.academic_term_id===term);
  const daysPerWeek=Math.max(1,(wdays.data||[]).filter(w=>w.academic_term_id===term).length||5);
  const [semInput,setSemInput]=useState(sem?String(sem):'');
  const [autoSeededSem,setAutoSeededSem]=useState('');
  const [batchRows,setBatchRows]=useState<BatchDraft[]>([]);
  const [extraCode,setExtraCode]=useState('');
  const [newOpen,setNewOpen]=useState(false);
  const [newSub,setNewSub]=useState({code:'',name:'',type:'Theory',credits:3});
  const [subjectCode,setSubjectCode]=useState('');
  const [sessionType,setSessionType]=useState('Theory');
  const [sessionsPerWeek,setSessionsPerWeek]=useState(3);
  const [duration,setDuration]=useState(55);
  const [customWeeks,setCustomWeeks]=useState<number|''>('');
  const [customClasses,setCustomClasses]=useState<number|''>('');
  const [roomType,setRoomType]=useState('Classroom');
  const [maxPerDay,setMaxPerDay]=useState(1);
  const [dailyMandatory,setDailyMandatory]=useState(true);
  const [selectedSections,setSelectedSections]=useState<string[]>([]);
  const [selectedGroup,setSelectedGroup]=useState('');
  const [msg,setMsg]=useState('');
  const [busy,setBusy]=useState(false);

  const remainingWorkingDays=useMemo(()=>{
    const map=workingStats.data||{};
    const keys=selectedSections.length?selectedSections.filter(k=>map[k]):Object.keys(map);
    if(!keys.length)return 0;
    const total=keys.reduce((sum,k)=>sum+(map[k]||[]).filter(d=>d.working).length,0);
    return Math.round(total/keys.length);
  },[workingStats.data,selectedSections]);

  const estWeeks=useMemo(()=>{
    if(remainingWorkingDays>0)return Math.max(1,Math.round(remainingWorkingDays/daysPerWeek));
    if(!activeTerm)return 15;
    const start=new Date(activeTerm.first_day+'T12:00:00Z').getTime();
    const end=new Date((activeTerm.last_day||activeTerm.teaching_cutoff||activeTerm.end_date)+'T12:00:00Z').getTime();
    return Math.max(1,Math.round((end-start)/(7*86400*1000)));
  },[activeTerm,remainingWorkingDays,daysPerWeek]);

  const weeks=customWeeks===''?estWeeks:customWeeks;

  useEffect(()=>{
    if(!sem||!(subjects.data||[]).length)return;
    const key=`${term}:${sem}:${(subjects.data||[]).length}:${(sections.data||[]).length}`;
    if(autoSeededSem===key)return;
    const subs=(subjects.data||[]).filter(s=>s.status==='Active'&&Number(s.semester_number)===sem);
    if(subs.length){
      setSemInput(String(sem));
      setBatchRows(subs.map(makeDraft));
      setSelectedSections((sections.data||[]).filter(s=>s.academic_term_id===term&&s.status==='Active'&&Number(s.semester_number)===sem).map(s=>s.section_id));
      setAutoSeededSem(key);
    }
  },[sem,term,subjects.data,sections.data,weeks]);

  if(!term)return null;
  const activeSubjects=(subjects.data||[]).filter(s=>s.status==='Active'&&(!sem||matchesTermSemester(s.semester_number,activeTerm?.designation,sem))).sort((a,b)=>a.semester_number-b.semester_number||a.subject_code.localeCompare(b.subject_code));
  const semNum=Number(semInput);
  const hasSem=/^[1-8]$/.test(semInput.trim());
  const chosenSubject=activeSubjects.find(s=>s.subject_code===subjectCode);
  const termSections=(sections.data||[]).filter(s=>s.academic_term_id===term&&s.status==='Active'&&(hasSem?s.semester_number===semNum:(!chosenSubject||s.semester_number===chosenSubject.semester_number)));
  const sectionGroups=selectedSections.length===1?(groups.data||[]).filter(g=>g.section_id===selectedSections[0]):[];

  function makeDraft(sub:Row):BatchDraft{
    const isLab=sub.subject_type==='Laboratory';
    const spw=isLab?1:Math.max(1,Math.min(5,Number(sub.credits)||3));
    return {
      checked:true,
      code:sub.subject_code,
      name:sub.subject_name,
      sessionType:isLab?'Laboratory':sub.subject_type==='Tutorial'?'Tutorial':sub.subject_type==='Project'||sub.subject_type==='Placement'||sub.subject_type==='Mandatory'?'Other':'Theory',
      spw,
      duration:isLab?110:55,
      totalClasses:spw*weeks,
      roomType:isLab?'Laboratory':sub.subject_type==='Seminar'?'Seminar':'Classroom',
      maxPerDay:spw>=5?2:1,
    };
  }

  function onSemesterType(val:string){
    setSemInput(val);
    setMsg('');
    if(/^[1-8]$/.test(val.trim())){
      const n=Number(val.trim());
      const matchingSubs=activeSubjects.filter(s=>Number(s.semester_number)===n);
      setBatchRows(matchingSubs.map(makeDraft));
      const matchingSecs=(sections.data||[]).filter(s=>s.academic_term_id===term&&s.status==='Active'&&s.semester_number===n).map(s=>s.section_id);
      setSelectedSections(matchingSecs);
      setSelectedGroup('');
    }else{
      setBatchRows([]);
      setSelectedSections([]);
    }
  }

  function updateDraft(idx:number,patch:Partial<BatchDraft>){
    setBatchRows(prev=>prev.map((row,i)=>{
      if(i!==idx)return row;
      const next={...row,...patch};
      if(patch.spw!==undefined&&patch.totalClasses===undefined)next.totalClasses=Math.max(1,patch.spw*weeks);
      return next;
    }));
  }

  function addExistingSubject(code:string){
    const sub=activeSubjects.find(s=>s.subject_code===code);
    if(!sub||batchRows.some(r=>r.code===code&&r.sessionType===(sub.subject_type==='Laboratory'?'Laboratory':'Theory')))return;
    setBatchRows(prev=>[...prev,makeDraft(sub)]);
    setExtraCode('');
  }

  async function createAndAddSubject(){
    const code=newSub.code.trim().toUpperCase(),name=newSub.name.trim();
    if(!code||!name)return;
    setBusy(true);setMsg('');
    try{
      const saved=await api('subjects','POST',{
        subject_code:code,
        subject_name:name,
        department_code:'CSE',
        semester_number:hasSem?semNum:(activeTerm?.designation==='Even'?4:5),
        subject_type:newSub.type,
        credits:Number(newSub.credits)||0,
        status:'Active',
      });
      setBatchRows(prev=>[...prev,makeDraft(saved)]);
      setNewSub({code:'',name:'',type:'Theory',credits:3});
      setNewOpen(false);
      await refresh();
    }catch(e){setMsg(String(e))}finally{setBusy(false)}
  }

  const totalClasses=customClasses===''?sessionsPerWeek*weeks:Math.max(1,Number(customClasses));
  const totalMinutes=totalClasses*duration;

  function onSubjectChange(code:string){
    setSubjectCode(code);
    setSelectedSections([]);
    setSelectedGroup('');
    setCustomClasses('');
    const sub=activeSubjects.find(s=>s.subject_code===code);
    if(sub){
      const isLab=sub.subject_type==='Laboratory';
      setSessionType(isLab?'Laboratory':sub.subject_type==='Tutorial'?'Tutorial':'Theory');
      setRoomType(isLab?'Laboratory':sub.subject_type==='Seminar'?'Seminar':'Classroom');
      setDuration(isLab?110:55);
      setSessionsPerWeek(isLab?1:3);
    }
  }

  function toggleSection(sid:string){
    setSelectedGroup('');
    setSelectedSections(prev=>prev.includes(sid)?prev.filter(x=>x!==sid):[...prev,sid]);
  }

  async function submit(){
    if(hasSem){
      const active=batchRows.filter(r=>r.checked);
      if(!active.length||!selectedSections.length)return;
      setBusy(true);setMsg('');
      try{
        const items=selectedSections.flatMap(sid=>active.map(r=>{
          const suffix=r.sessionType==='Laboratory'?'LAB':r.sessionType==='Tutorial'?'TUT':'';
          const cls=Math.max(1,Number(r.totalClasses)||r.spw*weeks);
          return {
            requirement_id:[sid,r.code,suffix].filter(Boolean).join('-'),
            academic_term_id:term,
            subject_code:r.code,
            section_id:sid,
            student_group_id:null,
            session_type:r.sessionType,
            sessions_per_week:r.spw,
            session_duration_minutes:r.duration,
            semester_required_minutes:cls*r.duration,
            required_room_type:r.roomType,
            max_sessions_per_day:r.maxPerDay||null,
            daily_limit_mandatory:dailyMandatory,
            min_teaching_days:null,
            required_equipment:[],
          };
        }));
        await api('teaching-requirements/batch','POST',{items,mode:'upsert'});
        setMsg(`Saved ${items.length} teaching requirement(s) across ${selectedSections.length} section(s) for Semester ${semNum}.`);
        await refresh();
      }catch(e){setMsg(String(e))}finally{setBusy(false)}
      return;
    }
    if(!subjectCode||!selectedSections.length)return;
    setBusy(true);setMsg('');
    try{
      const suffix=sessionType==='Laboratory'?'LAB':sessionType==='Tutorial'?'TUT':'';
      const items=selectedSections.map(sid=>({
        requirement_id:[sid,subjectCode,suffix,selectedGroup].filter(Boolean).join('-'),
        academic_term_id:term,
        subject_code:subjectCode,
        section_id:sid,
        student_group_id:selectedSections.length===1&&selectedGroup?selectedGroup:null,
        session_type:sessionType,
        sessions_per_week:sessionsPerWeek,
        session_duration_minutes:duration,
        semester_required_minutes:totalMinutes,
        required_room_type:roomType,
        max_sessions_per_day:maxPerDay||null,
        daily_limit_mandatory:dailyMandatory,
        min_teaching_days:null,
        required_equipment:[],
      }));
      await api('teaching-requirements/batch','POST',{items,mode:'upsert'});
      setMsg(`Saved ${items.length} teaching requirement${items.length>1?'s':''} (${totalClasses} classes · ${totalMinutes} mins / ${(totalMinutes/60).toFixed(1)} hrs each).`);
      setSelectedSections([]);
      await refresh();
    }catch(e){setMsg(String(e))}finally{setBusy(false)}
  }

  return <section className="panel pad">
    <div className="panel-head" style={{padding:0,border:0,marginBottom:'1rem'}}>
      <div><h2><BookOpen size={18}/> Weekly &amp; semester teaching requirements</h2><small className="muted">Enter the total classes to conduct this semester based on remaining working days (excluding Holidays &amp; Examinations).</small></div>
      {!hasSem&&<span className="badge">{totalClasses} classes ({(totalMinutes/60).toFixed(1)} hrs) / section</span>}
    </div>
    <div className="callout-orange">
      {remainingWorkingDays>0
        ?<><strong>Remaining working days:</strong> {remainingWorkingDays} day(s) after Holidays &amp; Examinations (~{(remainingWorkingDays/daysPerWeek).toFixed(1)} working weeks at {daysPerWeek} days/week).</>
        :<>Configure <strong>Working days</strong> &amp; <strong>Sections</strong> first to auto-calculate remaining working days after Holidays &amp; Examinations.</>}
    </div>
    <div className="field-grid">
      <label>Type semester (1–8) to auto-select subjects<input type="number" min={1} max={8} placeholder="e.g. 4 or 5 (leave blank for single subject)" value={semInput} onChange={e=>onSemesterType(e.target.value)}/></label>
      <label>Working weeks (remaining: ~{estWeeks})<input type="number" min={1} max={40} value={weeks} onChange={e=>{const nw=Math.max(1,+e.target.value);setCustomWeeks(nw);setCustomClasses('');setBatchRows(prev=>prev.map(r=>({...r,totalClasses:r.spw*nw})))}}/></label>
    </div>

    {hasSem?<>
      {batchRows.length>0?<div className="table-scroll" style={{marginBottom:'.9rem'}}>
        <table>
          <thead><tr><th>Include</th><th>Subject</th><th>Type</th><th>Sessions / wk</th><th>Classes for Sem</th><th>Minutes</th><th>Max / day</th></tr></thead>
          <tbody>
            {batchRows.map((row,i)=><tr key={row.code+':'+i}>
              <td><input type="checkbox" checked={row.checked} onChange={e=>updateDraft(i,{checked:e.target.checked})}/></td>
              <td><strong>{row.code}</strong> · {row.name}</td>
              <td><select value={row.sessionType} onChange={e=>updateDraft(i,{sessionType:e.target.value,roomType:e.target.value==='Laboratory'?'Laboratory':'Classroom'})}><option>Theory</option><option>Laboratory</option><option>Tutorial</option><option>Other</option></select></td>
              <td style={{width:'85px'}}><input type="number" min={1} max={20} value={row.spw} onChange={e=>updateDraft(i,{spw:Math.max(1,+e.target.value)})}/></td>
              <td style={{width:'110px'}}><input type="number" min={1} max={300} value={row.totalClasses} onChange={e=>updateDraft(i,{totalClasses:Math.max(1,+e.target.value)})}/></td>
              <td style={{width:'95px'}}><input type="number" min={30} step={5} value={row.duration} onChange={e=>updateDraft(i,{duration:Math.max(30,+e.target.value)})}/></td>
              <td style={{width:'80px'}}><input type="number" min={1} max={8} value={row.maxPerDay} onChange={e=>updateDraft(i,{maxPerDay:Math.max(1,+e.target.value)})}/></td>
            </tr>)}
          </tbody>
        </table>
      </div>:<p className="muted" style={{marginBottom:'.75rem'}}>No subjects saved in Semester {semNum} yet — add subjects above or create one below.</p>}

      <div className="inline wrap" style={{marginBottom:'1rem'}}>
        <select style={{maxWidth:'380px'}} value={extraCode} onChange={e=>addExistingSubject(e.target.value)}>
          <option value="">+ Add another subject from Sem 1–8 catalog…</option>
          {activeSubjects.map(s=><option key={s.subject_code} value={s.subject_code}>Sem {s.semester_number} · {s.subject_code} · {s.subject_name}</option>)}
        </select>
        <button type="button" onClick={()=>setNewOpen(!newOpen)}><Plus size={14}/> {newOpen?'Cancel new subject':'Create new subject'}</button>
      </div>
      {newOpen&&<div className="field-grid" style={{background:'#f8fafc',padding:'.85rem',borderRadius:'8px',border:'1px solid var(--border)'}}>
        <label>Subject code *<input placeholder="e.g. BCS401" value={newSub.code} onChange={e=>setNewSub({...newSub,code:e.target.value})}/></label>
        <label>Subject title *<input placeholder="e.g. Analysis & Design of Algorithms" value={newSub.name} onChange={e=>setNewSub({...newSub,name:e.target.value})}/></label>
        <label>Type<select value={newSub.type} onChange={e=>setNewSub({...newSub,type:e.target.value})}><option>Theory</option><option>Laboratory</option><option>Tutorial</option><option>Project</option><option>Placement</option><option>Mandatory</option></select></label>
        <label>Credits<input type="number" min={0} max={10} value={newSub.credits} onChange={e=>setNewSub({...newSub,credits:+e.target.value})}/></label>
        <div className="inline"><button type="button" className="primary" disabled={busy||!newSub.code.trim()||!newSub.name.trim()} onClick={createAndAddSubject}><Plus size={14}/> Save &amp; include in Sem {semNum}</button></div>
      </div>}
    </>:<div className="field-grid">
      <label>Subject *<select value={subjectCode} onChange={e=>onSubjectChange(e.target.value)}><option value="">Select subject…</option>{activeSubjects.map(s=><option key={s.subject_code} value={s.subject_code}>Sem {s.semester_number} · {s.subject_code} · {s.subject_name} ({s.subject_type})</option>)}</select></label>
      <label>Session type<select value={sessionType} onChange={e=>{setSessionType(e.target.value);if(e.target.value==='Laboratory')setRoomType('Laboratory');else if(e.target.value==='Theory')setRoomType('Classroom')}}><option>Theory</option><option>Laboratory</option><option>Tutorial</option><option>Other</option></select></label>
      <label>Sessions per normal week<input type="number" min={1} max={20} value={sessionsPerWeek} onChange={e=>{setSessionsPerWeek(Math.max(1,+e.target.value));setCustomClasses('')}}/></label>
      <label>Total classes for semester<input type="number" min={1} max={300} value={totalClasses} onChange={e=>setCustomClasses(e.target.value===''?'':Math.max(1,+e.target.value))}/></label>
      <label>Duration per session (minutes)<input type="number" min={30} step={5} value={duration} onChange={e=>setDuration(Math.max(30,+e.target.value))}/></label>
      <label>Max sessions per day<input type="number" min={1} max={8} value={maxPerDay} onChange={e=>setMaxPerDay(+e.target.value)}/></label>
    </div>}

    <div style={{marginBottom:'1rem'}}>
      <strong style={{fontSize:'.9rem'}}>Apply to sections {hasSem?`(Semester ${semNum})`:chosenSubject?`(Semester ${chosenSubject.semester_number})`:''}:</strong>
      {termSections.length?<div className="chip-grid" style={{marginTop:'.5rem'}}>
        {termSections.map(sec=>{
          const on=selectedSections.includes(sec.section_id);
          return <button type="button" key={sec.section_id} className={'chip'+(on?' on':'')} onClick={()=>toggleSection(sec.section_id)}>{on?'✓ ':''}{sec.section_name} (Sem {sec.semester_number})</button>
        })}
        <button type="button" className="chip" onClick={()=>setSelectedSections(termSections.map(s=>s.section_id))}>Select all matching</button>
      </div>:<p className="muted" style={{marginTop:'.4rem'}}>No active sections match{hasSem?` Semester ${semNum}`:' this subject’s semester'}.</p>}
    </div>
    {!hasSem&&sectionGroups.length>0&&<label style={{maxWidth:'360px',marginBottom:'1rem'}}>Optional lab batch (if batch-specific)<select value={selectedGroup} onChange={e=>setSelectedGroup(e.target.value)}><option value="">Entire section ({selectedSections[0]})</option>{sectionGroups.map(g=><option key={g.group_id} value={g.group_id}>{g.batch_name} ({g.batch_strength} students)</option>)}</select></label>}
    <div className="inline wrap">
      <label className="inline"><input type="checkbox" checked={dailyMandatory} onChange={e=>setDailyMandatory(e.target.checked)}/>Daily limit is mandatory</label>
      <button type="button" className="primary" disabled={(hasSem?!batchRows.some(r=>r.checked):!subjectCode)||!selectedSections.length||busy} onClick={submit}><Plus/> Save {hasSem?`${batchRows.filter(r=>r.checked).length} subject(s)`:'requirements'} for {selectedSections.length||0} section(s)</button>
    </div>
    <Notice text={msg}/>
  </section>;
}

export function AllocationPlanner({term,sem}:{term:string;sem?:number|null}){
  const reqs=useData<Row[]>('teaching-requirements');
  const subjects=useData<Row[]>('subjects');
  const sections=useData<Row[]>('sections');
  const groups=useData<Row[]>('student-groups');
  const terms=useData<Row[]>('academic-terms');
  const faculty=useData<Row[]>('faculty');
  const allocs=useData<Row[]>('faculty-allocations');
  const [sectionFilter,setSectionFilter]=useState('ALL');
  const [search,setSearch]=useState('');
  const [facSearch,setFacSearch]=useState('');
  const [roleByReq,setRoleByReq]=useState<Record<string,string>>({});
  const [facByReq,setFacByReq]=useState<Record<string,string>>({});
  const [msg,setMsg]=useState('');
  const [autoBusy,setAutoBusy]=useState(false);

  if(!term)return null;
  const activeTerm=(terms.data||[]).find(t=>t.academic_term_id===term);
  const subList=subjects.data||[];
  const secList=sections.data||[];
  const secMap=Object.fromEntries(secList.map(s=>[s.section_id,s]));
  const grpMap=Object.fromEntries((groups.data||[]).map(g=>[g.group_id,g]));
  const secSemMap=Object.fromEntries(secList.filter(s=>s.academic_term_id===term).map(s=>[s.section_id,Number(s.semester_number)]));
  const subMap=Object.fromEntries(subList.map(s=>[s.subject_code,s]));
  const allTermReqs=(reqs.data||[]).filter(r=>r.academic_term_id===term&&subMap[r.subject_code]?.subject_type!=='NSS');
  const termReqs=sem?allTermReqs.filter(r=>secSemMap[r.section_id]===sem):allTermReqs;
  const allActiveFaculty=(faculty.data||[]).filter(f=>f.status==='Active');
  const allAllocs=allocs.data||[];
  const activeAllocs=allAllocs.filter(a=>a.status==='Active');
  const activeFaculty=sem?allActiveFaculty.filter(f=>isFacultyForSemester(f,subList,allAllocs,allTermReqs,secList,term,activeTerm?.designation,sem)):allActiveFaculty;
  const sectionList=[...new Set(termReqs.map(r=>r.section_id))].sort();

  const weeklyMinutes:Record<string,number>={};
  for(const a of activeAllocs){
    const r=termReqs.find(q=>q.requirement_id===a.requirement_id);
    if(r)weeklyMinutes[a.faculty_id]=(weeklyMinutes[a.faculty_id]||0)+r.sessions_per_week*r.session_duration_minutes;
  }

  const neededFor=(r:Row)=>r.session_type==='Laboratory'?2:1;
  const filteredReqs=termReqs.filter(r=>{
    if(sectionFilter!=='ALL'&&r.section_id!==sectionFilter)return false;
    const assigned=activeAllocs.filter(a=>a.requirement_id===r.requirement_id);
    if(search.trim()){
      const subName=subMap[r.subject_code]?.subject_name||'';
      const facNames=assigned.map(a=>activeFaculty.find(f=>f.faculty_id===a.faculty_id)?.faculty_name||a.faculty_id).join(' ');
      const hay=`${r.section_id} ${r.subject_code} ${subName} ${r.session_type} ${r.student_group_id||''} ${facNames}`.toLowerCase();
      if(!hay.includes(search.trim().toLowerCase()))return false;
    }
    return true;
  });

  const sortedFaculty=[...activeFaculty]
    .filter(f=>!facSearch.trim()||`${f.faculty_name} ${f.faculty_id}`.toLowerCase().includes(facSearch.trim().toLowerCase()))
    .sort((a,b)=>(weeklyMinutes[b.faculty_id]||0)-(weeklyMinutes[a.faculty_id]||0)||a.faculty_name.localeCompare(b.faculty_name));

  async function assign(reqId:string,defaultRole='Primary'){
    const fid=facByReq[reqId];
    if(!fid)return;
    const role=roleByReq[reqId]||defaultRole;
    const aid=`A-${reqId}-${fid}`;
    const existing=allAllocs.find(a=>a.allocation_id===aid);
    try{
      if(existing){
        await api('faculty-allocations/'+encodeURIComponent(aid),'PATCH',{assignment_role:role,status:'Active'});
      }else{
        await api('faculty-allocations','POST',{
          allocation_id:aid,
          requirement_id:reqId,
          faculty_id:fid,
          assignment_role:role,
          status:'Active',
        });
      }
      setFacByReq({...facByReq,[reqId]:''});
      const facName=activeFaculty.find(f=>f.faculty_id===fid)?.faculty_name||fid;
      const reqRow=termReqs.find(q=>q.requirement_id===reqId);
      const reqLabel=reqRow?`${secMap[reqRow.section_id]?.section_name||reqRow.section_id} · ${reqRow.subject_code}`:reqId;
      setMsg(`Assigned ${facName} (${role==='Team'?'Co-teacher':role}) to ${reqLabel}.`);
      await refresh();
    }catch(e){setMsg(String(e))}
  }

  async function removeAlloc(allocationId:string){
    try{
      await api('faculty-allocations/'+encodeURIComponent(allocationId),'DELETE');
      setMsg('Allocation removed.');
      await refresh();
    }catch(e){setMsg(String(e))}
  }

  async function autoAllocate(){
    setAutoBusy(true);setMsg('');
    try{
      const q=`planning/auto-allocate?term=${encodeURIComponent(term)}${sem?`&sem=${sem}`:''}`;
      const res=await api(q,'POST');
      if(res.assigned){
        setMsg(`Auto-allocated ${res.assigned} faculty assignment(s)${res.skipped?` (${res.skipped} still need qualified faculty)`:''}.`);
      }else if(res.skipped){
        setMsg(`No matching qualified faculty found for ${res.skipped} requirement(s). Check Qualified subjects in Master faculty DB.`);
      }else{
        setMsg('All requirements already have faculty assigned.');
      }
      await refresh();
    }catch(e){setMsg(String(e))}finally{setAutoBusy(false)}
  }

  return <div className="dash-columns" style={{gridTemplateColumns:'minmax(0,2.1fr) minmax(270px,1fr)'}}>
      <section className="panel pad">
        <div className="panel-head" style={{padding:0,border:0,marginBottom:'.8rem',flexWrap:'wrap',gap:'.6rem'}}>
          <div><h2><Users size={18}/> Course-to-faculty assignment</h2></div>
          <button type="button" className="primary" disabled={autoBusy||!termReqs.length} onClick={autoAllocate}><Sparkles size={15}/> {autoBusy?'Allocating…':'Auto-allocate faculty'}</button>
        </div>

        <div className="inline wrap" style={{marginBottom:'.85rem',justifyContent:'space-between'}}>
          <div className="chip-grid" style={{margin:0}}>
            <button type="button" className={'chip'+(sectionFilter==='ALL'?' on':'')} onClick={()=>setSectionFilter('ALL')}>All ({termReqs.length})</button>
            {sectionList.map(sec=><button type="button" key={sec} className={'chip'+(sectionFilter===sec?' on':'')} onClick={()=>setSectionFilter(sec)}>{secMap[sec]?.section_name||sec}</button>)}
          </div>
          <label className="search" style={{maxWidth:'260px',margin:0}}><Search size={15}/><input placeholder="Search subject, lab, faculty…" value={search} onChange={e=>setSearch(e.target.value)}/></label>
        </div>

        <Notice text={msg}/>

        {filteredReqs.length?<div className="table-scroll">
          <table>
            <thead><tr><th>Course &amp; Section</th><th>Assigned faculty</th><th>Add instructor</th></tr></thead>
            <tbody>
              {filteredReqs.map(r=>{
                const sub=subMap[r.subject_code];
                const assigned=activeAllocs.filter(a=>a.requirement_id===r.requirement_id);
                const reqNeed=neededFor(r);
                const unassigned=assigned.length===0;
                const needsMoreLab=r.session_type==='Laboratory'&&assigned.length>0&&assigned.length<2;
                const hrs=(r.sessions_per_week*r.session_duration_minutes/60).toFixed(1);
                const isQual=(f:Row)=>Array.isArray(f.qualified_subjects)&&(f.qualified_subjects.includes(r.subject_code)||f.qualified_subjects.includes(`${r.subject_code}:${r.session_type}`));
                const qualifiedFac=activeFaculty.filter(isQual);
                const unrestrictedFac=activeFaculty.filter(f=>!Array.isArray(f.qualified_subjects)||f.qualified_subjects.length===0);
                const defaultRole=r.session_type==='Laboratory'?(assigned.length===0?'Primary':'Team'):'Primary';
                return <tr key={r.requirement_id}>
                  <td style={{minWidth:'200px'}}>
                    <div className="inline wrap" style={{gap:'.35rem'}}>
                      <span className="pill">{secMap[r.section_id]?.section_name||r.section_id}{r.student_group_id?` · ${grpMap[r.student_group_id]?.batch_name||r.student_group_id}`:''}</span>
                      <strong>{sub?sub.subject_name:r.subject_code}</strong>
                    </div>
                    <small className="muted">{r.subject_code} · {r.session_type} · {r.sessions_per_week}×{r.session_duration_minutes}m ({hrs}h/wk){r.session_type==='Laboratory'?' · 2 teachers required':''}</small>
                  </td>
                  <td style={{minWidth:'180px'}}>{unassigned?<span className="pill warn"><AlertTriangle size={13}/> {reqNeed===2?'Needs 2 teachers':'Unassigned'}</span>:<div className="chip-grid" style={{margin:0}}>{assigned.map(a=>{
                    const f=activeFaculty.find(p=>p.faculty_id===a.faculty_id);
                    return <span className="pill" key={a.allocation_id}>{f?f.faculty_name:a.faculty_id} · {a.assignment_role==='Team'?'Co-teacher':a.assignment_role} <button type="button" title="Remove instructor" aria-label="Remove allocation" className="icon" style={{padding:'0 2px',color:'var(--danger)'}} onClick={()=>removeAlloc(a.allocation_id)}>×</button></span>
                  })}{needsMoreLab&&<span className="pill warn"><AlertTriangle size={12}/> Add 2nd lab teacher (1/2)</span>}</div>}</td>
                  <td style={{minWidth:'275px'}}><div className="inline" style={{gap:'.4rem'}}>
                    <select aria-label={'Faculty for '+r.requirement_id} value={facByReq[r.requirement_id]||''} onChange={e=>setFacByReq({...facByReq,[r.requirement_id]:e.target.value})}>
                      <option value="">{qualifiedFac.length||unrestrictedFac.length?'Select qualified faculty…':`No faculty qualified for ${r.subject_code}`}</option>
                      {qualifiedFac.length>0&&<optgroup label={`Qualified for ${r.subject_code}`}>{qualifiedFac.map(f=><option key={f.faculty_id} value={f.faculty_id}>{f.faculty_name} ({((weeklyMinutes[f.faculty_id]||0)/60).toFixed(1)}h)</option>)}</optgroup>}
                      {unrestrictedFac.length>0&&<optgroup label="All-subject / Unrestricted">{unrestrictedFac.map(f=><option key={f.faculty_id} value={f.faculty_id}>{f.faculty_name} ({((weeklyMinutes[f.faculty_id]||0)/60).toFixed(1)}h)</option>)}</optgroup>}
                    </select>
                    <select aria-label={'Role for '+r.requirement_id} style={{width:'120px',flexShrink:0}} value={roleByReq[r.requirement_id]||defaultRole} onChange={e=>setRoleByReq({...roleByReq,[r.requirement_id]:e.target.value})}>
                      <option value="Primary">Primary</option><option value="Team">Co-teacher</option>
                    </select>
                    <button type="button" className="primary" style={{flexShrink:0}} disabled={!facByReq[r.requirement_id]} onClick={()=>assign(r.requirement_id,defaultRole)}><Plus size={14}/> Assign</button>
                  </div></td>
                </tr>;
              })}
            </tbody>
          </table>
        </div>:<p className="muted">No matching requirements in this filter.</p>}
      </section>

      <section className="panel pad" style={{alignSelf:'start'}}>
        <h2>Weekly faculty workload</h2>
        <p className="muted" style={{marginBottom:'.7rem',fontSize:'.83rem'}}>Live load calculated from your assignments above.</p>
        <label className="search" style={{marginBottom:'.9rem'}}><Search size={14}/><input placeholder="Filter faculty…" value={facSearch} onChange={e=>setFacSearch(e.target.value)}/></label>
        <div style={{maxHeight:'580px',overflow:'auto',paddingRight:'.25rem'}}>
          {sortedFaculty.map(f=>{
            const mins=weeklyMinutes[f.faculty_id]||0;
            const max=f.max_weekly_minutes;
            const over=max&&mins>max;
            return <div key={f.faculty_id} style={{marginBottom:'.7rem'}}>
              <div className="inline" style={{justifyContent:'space-between',fontSize:'.83rem'}}>
                <span><strong>{f.faculty_name}</strong></span>
                <span style={{color:over?'var(--danger)':'var(--ink)',fontWeight:600}}>{(mins/60).toFixed(1)}h{max?` / ${(max/60).toFixed(1)}h`:''}</span>
              </div>
              <progress value={mins} max={max||Math.max(mins,900)} style={{accentColor:over?'var(--danger)':'var(--orange)'}}/>
            </div>;
          })}
        </div>
      </section>
    </div>;
}

export function WorkingDaysBuilder({term}:{term:string}){
  const rules=useData<Row[]>('working-days');
  const existing=(rules.data||[]).filter(r=>r.academic_term_id===term);
  const byDay=Object.fromEntries(existing.map(r=>[r.weekday,r]));
  const [days,setDays]=useState<Record<number,{on:boolean;pattern:string;ref:string;tpl:string}>>({});
  const [msg,setMsg]=useState('');
  const [busy,setBusy]=useState(false);

  if(!term)return null;

  function stateFor(w:number){
    if(days[w])return days[w];
    const ex=byDay[w];
    return ex?{on:true,pattern:ex.pattern,ref:ex.reference_date||'',tpl:ex.timing_template_id}:{on:false,pattern:'Weekly',ref:'',tpl:'Standard'};
  }

  async function applyPreset(includeSat:boolean,altSat=false){
    setBusy(true);setMsg('');
    try{
      for(const ex of existing){
        if((includeSat?ex.weekday>5:ex.weekday>4))await api('working-days/'+encodeURIComponent(ex.rule_id),'DELETE');
      }
      const items=[];
      for(let w=0;w<(includeSat?6:5);w++){
        items.push({
          rule_id:`${term}-W${w}`,
          academic_term_id:term,
          weekday:w,
          pattern:w===5&&altSat?'Alternate':'Weekly',
          reference_date:w===5&&altSat?new Date().toISOString().slice(0,10):null,
          timing_template_id:'Standard',
        });
      }
      await api('working-days/batch','POST',{items,mode:'upsert'});
      setDays({});
      setMsg(includeSat?'Applied Monday–Saturday working schedule.':'Applied Monday–Friday working schedule.');
      await refresh();
    }catch(e){setMsg(String(e))}finally{setBusy(false)}
  }

  async function saveMatrix(){
    setBusy(true);setMsg('');
    try{
      const toSave=[];
      for(let w=0;w<7;w++){
        const st=stateFor(w);
        const ex=byDay[w];
        if(!st.on&&ex){
          await api('working-days/'+encodeURIComponent(ex.rule_id),'DELETE');
        }else if(st.on){
          toSave.push({
            rule_id:ex?.rule_id||`${term}-W${w}`,
            academic_term_id:term,
            weekday:w,
            pattern:st.pattern,
            reference_date:st.pattern==='Alternate'?st.ref||null:null,
            timing_template_id:st.tpl||'Standard',
          });
        }
      }
      if(toSave.length)await api('working-days/batch','POST',{items:toSave,mode:'upsert'});
      setDays({});
      setMsg('Working-day rules saved.');
      await refresh();
    }catch(e){setMsg(String(e))}finally{setBusy(false)}
  }

  return <section className="panel pad">
    <div className="panel-head" style={{padding:0,border:0,marginBottom:'1rem'}}>
      <div><h2><CalendarCheck2 size={18}/> Interactive working-day configurator</h2><small className="muted">Toggle working weekdays and Saturday rules directly in the app.</small></div>
      <div className="inline wrap">
        <button type="button" disabled={busy} onClick={()=>applyPreset(false)}>Preset: Mon–Fri</button>
        <button type="button" disabled={busy} onClick={()=>applyPreset(true,false)}>Preset: Mon–Sat</button>
      </div>
    </div>
    <div className="table-scroll">
      <table>
        <thead><tr><th>Weekday</th><th>Working</th><th>Pattern</th>{WEEKDAYS.some((_,w)=>stateFor(w).pattern==='Alternate')&&<th>Alternate reference date</th>}<th>Timing template</th></tr></thead>
        <tbody>
          {WEEKDAYS.map((name,w)=>{
            const st=stateFor(w);
            const showAlt=WEEKDAYS.some((_,i)=>stateFor(i).pattern==='Alternate');
            return <tr key={w}>
              <td><strong>{name}</strong></td>
              <td><input type="checkbox" checked={st.on} onChange={e=>setDays({...days,[w]:{...st,on:e.target.checked}})}/>{st.on?'Working':'Off'}</td>
              <td><select disabled={!st.on} value={st.pattern} onChange={e=>setDays({...days,[w]:{...st,pattern:e.target.value}})}><option>Weekly</option><option>Alternate</option></select></td>
              {showAlt&&<td><input type="date" disabled={!st.on||st.pattern!=='Alternate'} value={st.ref} onChange={e=>setDays({...days,[w]:{...st,ref:e.target.value}})}/></td>}
              <td><input disabled={!st.on} value={st.tpl} onChange={e=>setDays({...days,[w]:{...st,tpl:e.target.value}})}/></td>
            </tr>;
          })}
        </tbody>
      </table>
    </div>
    <button type="button" className="primary" style={{marginTop:'1rem'}} disabled={busy} onClick={saveMatrix}>Save working-day rules</button>
    <Notice text={msg}/>
  </section>;
}

export function PeriodTimingsBuilder({term}:{term:string}){
  const periods=useData<Row[]>('period-timings');
  const [template,setTemplate]=useState('Standard');
  const [name,setName]=useState('');
  const [start,setStart]=useState('09:00');
  const [end,setEnd]=useState('10:00');
  const [teaching,setTeaching]=useState(true);
  const [msg,setMsg]=useState('');
  const [busy,setBusy]=useState(false);

  if(!term)return null;
  const termPeriods=(periods.data||[]).filter(p=>p.academic_term_id===term&&p.timing_template_id===template).sort((a,b)=>a.start_time.localeCompare(b.start_time));

  async function loadPreset(kind:'acharya'|'5day'|'7period'){
    setBusy(true);setMsg('');
    try{
      const slots=kind==='acharya'?[
        ['Period 1','08:45','09:40',true],['Period 2','09:40','10:35',true],['Tea Break','10:35','10:50',false],
        ['Period 3','10:50','11:45',true],['Period 4','11:45','12:40',true],['Lunch Break','12:40','13:40',false],
        ['Period 5','13:40','14:35',true],['Period 6','14:35','15:30',true],['Period 7','15:30','16:25',true],['Period 8','16:25','17:20',true]
      ]:kind==='5day'?[
        ['Period 1','09:00','10:00',true],['Period 2','10:00','11:00',true],['Short break','11:00','11:20',false],
        ['Period 3','11:20','12:20',true],['Period 4','12:20','13:20',true],['Period 5','14:00','15:00',true]
      ]:[
        ['Period 1','09:00','10:00',true],['Period 2','10:00','11:00',true],['Short break','11:00','11:15',false],
        ['Period 3','11:15','12:15',true],['Period 4','12:15','13:15',true],['Lunch break','13:15','14:00',false],
        ['Period 5','14:00','15:00',true],['Period 6','15:00','16:00',true],['Period 7','16:00','17:00',true]
      ];
      const items=slots.map(([pn,s,e,t],i)=>({
        period_id:`${term}-${template}-P${i+1}`,
        academic_term_id:term,
        timing_template_id:template,
        period_name:pn,
        start_time:s,
        end_time:e,
        teaching_allowed:t,
      }));
      await api('period-timings/batch','POST',{items,mode:'upsert'});
      setMsg(`Loaded ${items.length} slots into template "${template}".`);
      await refresh();
    }catch(e){setMsg(String(e))}finally{setBusy(false)}
  }

  async function addSlot(){
    setBusy(true);setMsg('');
    try{
      await api('period-timings','POST',{
        period_id:`${term}-${template}-${Math.random().toString(36).slice(2,6).toUpperCase()}`,
        academic_term_id:term,
        timing_template_id:template,
        period_name:name.trim()||(teaching?`Period ${termPeriods.filter(p=>p.teaching_allowed).length+1}`:'Break'),
        start_time:start,
        end_time:end,
        teaching_allowed:teaching,
      });
      setName('');
      setStart(end);
      setMsg('Added timing slot.');
      await refresh();
    }catch(e){setMsg(String(e))}finally{setBusy(false)}
  }

  return <section className="panel pad">
    <div className="panel-head" style={{padding:0,border:0,marginBottom:'1rem'}}>
      <div><h2><Clock3 size={18}/> Daily schedule &amp; break builder</h2><small className="muted">Configure teaching intervals and mandatory breaks visually.</small></div>
      <div className="inline wrap">
        <button type="button" disabled={busy} onClick={()=>loadPreset('acharya')}>Acharya 8:45–17:20 preset</button>
        <button type="button" disabled={busy} onClick={()=>loadPreset('5day')}>09:00–15:00 preset</button>
        <button type="button" disabled={busy} onClick={()=>loadPreset('7period')}>09:00–17:00 preset</button>
      </div>
    </div>
    <div className="timeline-bar">
      {termPeriods.length?termPeriods.map(p=><div key={p.period_id} className={'timeline-slot '+(p.teaching_allowed?'teach':'break')}>
        <strong>{p.period_name}</strong>
        <small>{p.start_time}–{p.end_time}</small>
      </div>):<p className="muted">No slots defined yet for "{template}". Use a preset or add slots below.</p>}
    </div>
    <div className="field-grid" style={{marginTop:'1rem'}}>
      <label>Timing template<input value={template} onChange={e=>setTemplate(e.target.value)}/></label>
      <label>Slot name<input placeholder={teaching?'Period name':'Short break / Lunch'} value={name} onChange={e=>setName(e.target.value)}/></label>
      <label>Start time<input type="time" value={start} onChange={e=>setStart(e.target.value)}/></label>
      <label>End time<input type="time" value={end} onChange={e=>setEnd(e.target.value)}/></label>
    </div>
    <div className="inline wrap">
      <label className="inline"><input type="checkbox" checked={teaching} onChange={e=>setTeaching(e.target.checked)}/>Teaching allowed (uncheck for breaks/lunch)</label>
      <button type="button" className="primary" disabled={busy} onClick={addSlot}><Plus/> Add slot</button>
    </div>
    <Notice text={msg}/>
  </section>;
}
