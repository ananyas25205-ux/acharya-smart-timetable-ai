import {useMemo,useState} from 'react';
import {useForm} from 'react-hook-form';
import {Plus,Search,Upload,FileSpreadsheet,CheckCircle2,Sparkles} from 'lucide-react';
import {Link} from 'react-router-dom';
import {api,useData,Row,Spec,Field,label,refresh} from './services';
import {Table,Modal,Notice} from './ui';

const PRIMARY_COLUMNS:Record<string,string[]>={
  'academic-terms':['academic_term_id','academic_year','designation','first_day','last_day','status'],
  'sections':['section_name','semester_number','student_strength','preferred_room_id','status'],
  'faculty':['faculty_id','faculty_name','email','designation','qualified_subjects','max_weekly_minutes','status'],
  'subjects':['subject_code','subject_name','semester_number','subject_type','credits','status'],
  'teaching-requirements':['section_id','subject_code','session_type','sessions_per_week','session_duration_minutes','semester_required_minutes'],
  'faculty-allocations':['requirement_id','faculty_id','assignment_role','status'],
  'rooms':['room_name','room_type','capacity','building','floor','equipment','status'],
  'student-groups':['section_id','batch_name','batch_strength','group_type'],
  'group-conflicts':['group_id','conflicted_group_id'],
  'working-days':['weekday','pattern','timing_template_id'],
  'period-timings':['timing_template_id','period_name','start_time','end_time','teaching_allowed'],
  'day-overrides':['date','is_working_day','follows_weekday_pattern','affected_section_ids','reason'],
  'faculty-availability':['faculty_id','weekday','specific_date','effective_start_date','effective_end_date','start_time','end_time','availability_type','remarks'],
  'fixed-sessions':['requirement_id','mode','specific_date','weekday','start_time','room_id','faculty_ids'],
  'calendar/events':['event_name','start_date','end_date','affected_section_ids','approval'],
};

const PREFIX:Record<string,string>={
  'academic-terms':'TERM','sections':'SEC','faculty':'F','subjects':'CS','teaching-requirements':'REQ',
  'faculty-allocations':'ALLOC','rooms':'R','student-groups':'GRP','group-conflicts':'CONF',
  'working-days':'WD','period-timings':'P','day-overrides':'OVR','faculty-availability':'AV',
  'fixed-sessions':'FIX','calendar/events':'EV',
};

type PresetSubject={sem:number;code:string;name:string;type:string;credits:number};
const CSE_SUBJECT_CATALOG:PresetSubject[]=[
  {sem:1,code:'BMATS101',name:'Mathematics-I for CSE Stream',type:'Theory',credits:4},
  {sem:1,code:'BPHYS102',name:'Physics for CSE Stream',type:'Theory',credits:4},
  {sem:1,code:'BPOPS103',name:'Principles of Programming Using C',type:'Theory',credits:3},
  {sem:1,code:'BCEDK103',name:'Computer-Aided Engineering Drawing',type:'Theory',credits:3},
  {sem:1,code:'BESCK104A',name:'Introduction to Electrical Engineering',type:'Theory',credits:3},
  {sem:1,code:'BESCK104B',name:'Introduction to Electronics Engineering',type:'Theory',credits:3},
  {sem:1,code:'BESCK104C',name:'Introduction to Civil Engineering',type:'Theory',credits:3},
  {sem:1,code:'BESCK104D',name:'Introduction to Mechanical Engineering',type:'Theory',credits:3},
  {sem:1,code:'BETCK105H',name:'Introduction to Internet of Things (IoT)',type:'Theory',credits:3},
  {sem:1,code:'BETCK105I',name:'Introduction to Cyber Security',type:'Theory',credits:3},
  {sem:1,code:'BENGK106',name:'Communicative English',type:'Theory',credits:1},
  {sem:1,code:'BSFHK158',name:'Scientific Foundations for Health',type:'Mandatory',credits:1},
  {sem:2,code:'BMATS201',name:'Mathematics-II for CSE Stream',type:'Theory',credits:4},
  {sem:2,code:'BCHES202',name:'Applied Chemistry for CSE Stream',type:'Theory',credits:4},
  {sem:2,code:'BCEDK203',name:'Computer-Aided Engineering Drawing',type:'Theory',credits:3},
  {sem:2,code:'BPOPS203',name:'Principles of Programming Using C',type:'Theory',credits:3},
  {sem:2,code:'BESCK204A',name:'Introduction to Electrical Engineering',type:'Theory',credits:3},
  {sem:2,code:'BETCK205H',name:'Introduction to Internet of Things (IoT)',type:'Theory',credits:3},
  {sem:2,code:'BPLCK205B',name:'Introduction to Python Programming',type:'Theory',credits:3},
  {sem:2,code:'BPWSK206',name:'Professional Writing Skills in English',type:'Theory',credits:1},
  {sem:2,code:'BICOK207',name:'Indian Constitution',type:'Mandatory',credits:1},
  {sem:2,code:'BIDTK258',name:'Innovation and Design Thinking',type:'Mandatory',credits:1},
  {sem:3,code:'BCS301',name:'Mathematics for Computer Science',type:'Theory',credits:4},
  {sem:3,code:'BCS302',name:'Digital Design & Computer Organization',type:'Theory',credits:4},
  {sem:3,code:'BCS303',name:'Operating Systems',type:'Theory',credits:4},
  {sem:3,code:'BCS304',name:'Data Structures and Applications',type:'Theory',credits:3},
  {sem:3,code:'BCSL305',name:'Data Structures Laboratory',type:'Laboratory',credits:1},
  {sem:3,code:'BCS306A',name:'Object Oriented Programming with Java',type:'Theory',credits:3},
  {sem:3,code:'BCS306B',name:'Object Oriented Programming with C++',type:'Theory',credits:3},
  {sem:3,code:'BSCK307',name:'Social Connect & Responsibility',type:'Mandatory',credits:1},
  {sem:3,code:'BCS358A',name:'Data Analytics with Excel',type:'Laboratory',credits:1},
  {sem:3,code:'BCS358D',name:'Data Visualization with Python',type:'Laboratory',credits:1},
  {sem:4,code:'BCS401',name:'Analysis & Design of Algorithms',type:'Theory',credits:3},
  {sem:4,code:'BCS402',name:'Microcontrollers',type:'Theory',credits:4},
  {sem:4,code:'BCS403',name:'Database Management Systems',type:'Theory',credits:4},
  {sem:4,code:'BCSL404',name:'Analysis & Design of Algorithms Laboratory',type:'Laboratory',credits:1},
  {sem:4,code:'BCS405A',name:'Discrete Mathematical Structures',type:'Theory',credits:3},
  {sem:4,code:'BCS405B',name:'Graph Theory',type:'Theory',credits:3},
  {sem:4,code:'BCS405C',name:'Optimization Techniques',type:'Theory',credits:3},
  {sem:4,code:'BCS405D',name:'Linear Algebra',type:'Theory',credits:3},
  {sem:4,code:'BCS456A',name:'Technical Writing using LaTeX',type:'Laboratory',credits:1},
  {sem:4,code:'BCS456B',name:'Capacity Planning for IT',type:'Theory',credits:1},
  {sem:4,code:'BCS456C',name:'UI/UX',type:'Theory',credits:1},
  {sem:4,code:'BBOC407',name:'Biology for Computer Engineers',type:'Theory',credits:1},
  {sem:4,code:'BUHK408',name:'Universal Human Values Course',type:'Mandatory',credits:1},
  {sem:4,code:'SOFT4',name:'Soft Skills Training',type:'Placement',credits:0},
  {sem:4,code:'FORUM4',name:'Department Forum & Activity',type:'Mandatory',credits:0},
  {sem:5,code:'BCS501',name:'Software Engineering & Project Management',type:'Theory',credits:3},
  {sem:5,code:'BCS502',name:'Computer Networks (CN)',type:'Theory',credits:4},
  {sem:5,code:'BCS503',name:'Theory of Computation',type:'Theory',credits:4},
  {sem:5,code:'BCSL504',name:'Web Technology Lab',type:'Laboratory',credits:1},
  {sem:5,code:'BCS515B',name:'Artificial Intelligence',type:'Theory',credits:3},
  {sem:5,code:'BRMK557',name:'Research Methodology and IPR',type:'Theory',credits:3},
  {sem:5,code:'BCS508',name:'Environmental Studies and E-waste Management',type:'Theory',credits:1},
  {sem:5,code:'BCS586',name:'Mini Project',type:'Project',credits:2},
  {sem:5,code:'BSNK559',name:'National Service Scheme (NSS)',type:'NSS',credits:0},
  {sem:5,code:'BPEK559',name:'Physical Education',type:'NSS',credits:0},
  {sem:5,code:'BYOK559',name:'Yoga',type:'NSS',credits:0},
  {sem:5,code:'SOFT',name:'Soft Skills Training',type:'Placement',credits:0},
  {sem:5,code:'FORUM',name:'Department Forum & Activity',type:'Mandatory',credits:0},
  {sem:6,code:'BCS601',name:'Cloud Computing',type:'Theory',credits:4},
  {sem:6,code:'BCS602',name:'Machine Learning',type:'Theory',credits:4},
  {sem:6,code:'BCS613A',name:'Blockchain Technology',type:'Theory',credits:3},
  {sem:6,code:'BCS613B',name:'Computer Vision',type:'Theory',credits:3},
  {sem:6,code:'BCS613C',name:'Compiler Design',type:'Theory',credits:3},
  {sem:6,code:'BCS613D',name:'Advanced Java',type:'Theory',credits:3},
  {sem:6,code:'BCS654A',name:'Open Elective Course - I',type:'Theory',credits:3},
  {sem:6,code:'BCSL606',name:'Machine Learning Laboratory',type:'Laboratory',credits:1},
  {sem:6,code:'BCS657A',name:'Mobile Application Development',type:'Laboratory',credits:1},
  {sem:6,code:'BCS685',name:'Major Project Phase-I',type:'Project',credits:2},
  {sem:7,code:'BCS701',name:'Internet of Things',type:'Theory',credits:4},
  {sem:7,code:'BCS702',name:'Parallel Computing',type:'Theory',credits:4},
  {sem:7,code:'BCS703',name:'Cryptography & Network Security',type:'Theory',credits:4},
  {sem:7,code:'BCS714A',name:'Big Data Analytics',type:'Theory',credits:3},
  {sem:7,code:'BCS714B',name:'Deep Learning',type:'Theory',credits:3},
  {sem:7,code:'BCS755A',name:'Open Elective Course - II',type:'Theory',credits:3},
  {sem:7,code:'BCS786',name:'Major Project Phase-II',type:'Project',credits:6},
  {sem:8,code:'BCS801A',name:'Professional Elective (Online / NPTEL)',type:'Theory',credits:3},
  {sem:8,code:'BCS802A',name:'Open Elective (Online / NPTEL)',type:'Theory',credits:3},
  {sem:8,code:'BCS803',name:'Research / Industry Internship',type:'Project',credits:10},
];

function makeId(resource:string,category?:string){
  const p=category?category.slice(0,3).toUpperCase():(PREFIX[resource]||'ID');
  return p+'-'+Math.random().toString(36).slice(2,7).toUpperCase();
}

function fieldLabel(name:string){
  if(name==='academic_term_id'||name==='faculty_id')return label(name);
  return label(name.replace(/_ids$/,'s').replace(/_id$/,''));
}

export function refLabel(refKey:string,r:Row):string{
  if(refKey==='academic-terms')return `${r.academic_year} · ${r.designation} (${r.academic_term_id})`;
  if(refKey==='sections')return `${r.section_name} · Sem ${r.semester_number} (${r.student_strength})`;
  if(refKey==='subjects')return `${r.subject_code} · ${r.subject_name} (${r.subject_type})`;
  if(refKey==='faculty')return `${r.faculty_name}`;
  if(refKey==='rooms')return `${r.room_name} · ${r.room_type} (Cap ${r.capacity})`;
  if(refKey==='student-groups')return `${r.batch_name} (${r.batch_strength})`;
  if(refKey==='teaching-requirements')return `${r.subject_code} · ${r.session_type} (${r.sessions_per_week}×${r.session_duration_minutes}m)`;
  return Object.values(r).slice(0,2).join(' · ');
}

export function matchesTermSemester(semesterNumber:unknown,designation?:string,targetSem?:number|null){
  const n=Number(semesterNumber);
  if(targetSem&&targetSem>=1&&targetSem<=8)return n===targetSem;
  if(!designation)return true;
  if(!Number.isFinite(n)||n<=0)return true;
  return designation==='Odd'?n%2===1:designation==='Even'?n%2===0:true;
}

export function inferTermSemester(termId:string,sections:Row[],designation?:string):number|null{
  const termSecs=sections.filter(s=>s.academic_term_id===termId&&s.status!=='Archived'&&s.semester_number);
  const uniq=[...new Set(termSecs.map(s=>Number(s.semester_number)).filter(n=>n>=1&&n<=8))];
  if(uniq.length===1)return uniq[0];
  const m=termId.match(/(?:^|[^0-9])([1-8])\s*SEM/i);
  if(m){
    const n=Number(m[1]);
    if(!designation||(designation==='Odd'?n%2===1:n%2===0))return n;
  }
  return null;
}

export function isFacultyForSemester(
  fac:Row,
  subjects:Row[],
  allocs:Row[],
  reqs:Row[],
  sections:Row[],
  term?:string,
  designation?:string,
  targetSem?:number|null
):boolean{
  const semCodes=new Set(subjects.filter(s=>s.status!=='Archived'&&matchesTermSemester(s.semester_number,designation,targetSem)).map(s=>s.subject_code));
  const semSectionIds=new Set(sections.filter(s=>(!term||s.academic_term_id===term)&&s.status!=='Archived'&&matchesTermSemester(s.semester_number,designation,targetSem)).map(s=>s.section_id));
  const semReqIds=new Set(reqs.filter(r=>(!term||r.academic_term_id===term)&&(semSectionIds.has(r.section_id)||semCodes.has(r.subject_code))).map(r=>r.requirement_id));
  if(allocs.some(a=>a.status==='Active'&&a.faculty_id===fac.faculty_id&&semReqIds.has(a.requirement_id)))return true;
  if(sections.some(s=>(!term||s.academic_term_id===term)&&s.class_incharge_id===fac.faculty_id&&matchesTermSemester(s.semester_number,designation,targetSem)))return true;
  const qual:string[]=Array.isArray(fac.qualified_subjects)?fac.qualified_subjects:[];
  return qual.some(q=>semCodes.has(String(q).split(':')[0]));
}

function ListPicker({field,fm,term}:{field:Field;fm:any;term?:string}){
  const sections=useData<Row[]>('sections',field.name==='affected_section_ids');
  const faculty=useData<Row[]>('faculty',['affected_faculty_ids','faculty_ids'].includes(field.name));
  const rooms=useData<Row[]>('rooms',field.name==='reserved_room_ids');
  const allRooms=useData<Row[]>('rooms',['equipment','required_equipment'].includes(field.name));
  const subjects=useData<Row[]>('subjects',field.name==='qualified_subjects');
  const reqs=useData<Row[]>('teaching-requirements',field.name==='qualified_subjects');
  const terms=useData<Row[]>('academic-terms',field.name==='qualified_subjects'&&!!term);
  const activeTerm=(terms.data||[]).find(t=>t.academic_term_id===term);
  const [custom,setCustom]=useState('');
  const [filterText,setFilterText]=useState('');
  const [semPick,setSemPick]=useState('');
  const raw=fm.watch(field.name)||'';
  const selected=String(raw).split(';').map((x:string)=>x.trim()).filter(Boolean);

  function setList(items:string[]){
    fm.setValue(field.name,[...new Set(items)].join(';'),{shouldDirty:true,shouldValidate:true});
  }
  function toggle(id:string){
    if(id==='ALL'){setList(selected.includes('ALL')?[]:['ALL']);return}
    const next=selected.filter(v=>v!=='ALL');
    setList(next.includes(id)?next.filter(v=>v!==id):[...next,id]);
  }

  let choices:[string,string][]=[];
  if(field.name==='affected_section_ids'){
    choices=[['ALL','ALL sections in semester'],...(sections.data||[]).filter(r=>(!term||r.academic_term_id===term)&&r.status==='Active').map(r=>[r.section_id,`${r.section_name} (Sem ${r.semester_number})`] as [string,string])];
  }else if(field.name==='affected_faculty_ids'||field.name==='faculty_ids'){
    choices=(faculty.data||[]).filter(r=>r.status==='Active').map(r=>[r.faculty_id,r.faculty_name] as [string,string]);
  }else if(field.name==='reserved_room_ids'){
    choices=(rooms.data||[]).filter(r=>r.status==='Active').map(r=>[r.room_id,`${r.room_name} (${r.room_type} · Cap ${r.capacity})`] as [string,string]);
  }else if(field.name==='equipment'||field.name==='required_equipment'){
    const known=[...new Set([...(allRooms.data||[]).flatMap(r=>r.equipment||[]),'Linux','Windows','Projector','Smartboard'])];
    choices=known.map(e=>[e,e] as [string,string]);
  }else if(field.name==='qualified_subjects'){
    const termReqs=(reqs.data||[]).filter(r=>!term||r.academic_term_id===term);
    for(const sub of (subjects.data||[]).filter(r=>r.status==='Active'&&(!semPick||String(r.semester_number)===semPick)).sort((a,b)=>(a.semester_number-b.semester_number)||a.subject_code.localeCompare(b.subject_code))){
      const types=[...new Set(termReqs.filter(r=>r.subject_code===sub.subject_code).map(r=>r.session_type))];
      if(types.length>1||(types.includes('Laboratory')&&sub.subject_type!=='Laboratory')){
        for(const st of types){
          const tag=st==='Laboratory'?'[Lab]':`(${st})`;
          choices.push([`${sub.subject_code}:${st}`,`Sem ${sub.semester_number} · ${sub.subject_code} · ${sub.subject_name} ${tag}`]);
        }
      }else{
        const isLab=sub.subject_type==='Laboratory'||types[0]==='Laboratory';
        choices.push([sub.subject_code,`Sem ${sub.semester_number} · ${sub.subject_code} · ${sub.subject_name}${isLab?' [Lab]':''}`]);
      }
    }
    const labelMap=Object.fromEntries(choices);
    const filteredChoices=choices.filter(([,txt])=>!filterText.trim()||txt.toLowerCase().includes(filterText.trim().toLowerCase()));
    return <div className="list-picker">
      <input type="hidden" {...fm.register(field.name,{required:!field.optional&&field.default===undefined})}/>
      {selected.length>0&&<div className="chip-grid" style={{marginBottom:'.55rem'}}>
        {selected.map(id=><span key={id} className="pill">
          {labelMap[id]||id}
          <button type="button" aria-label={`Remove ${id}`} className="icon" style={{padding:'0 3px',color:'var(--danger)'}} onClick={()=>toggle(id)}>×</button>
        </span>)}
      </div>}
      <div className="inline" style={{gap:'.5rem',marginBottom:'.5rem'}}>
        <select value="" onChange={e=>{if(e.target.value){setList([...selected,e.target.value])}}}>
          <option value="">Select subject or lab to add…</option>
          {choices.map(([id,text])=><option key={id} value={id} disabled={selected.includes(id)}>{selected.includes(id)?'✓ ':''}{text}</option>)}
        </select>
        {selected.length>0&&<button type="button" style={{flexShrink:0}} onClick={()=>setList([])}>Clear</button>}
      </div>
      <div style={{border:'1px solid var(--border)',borderRadius:'7px',padding:'.45rem .6rem',background:'#f8fafc'}}>
        <div className="inline" style={{gap:'.4rem',marginBottom:'.4rem'}}>
          <select aria-label="Filter by semester" style={{width:'130px',flexShrink:0,padding:'.32rem .5rem',fontSize:'.82rem'}} value={semPick} onChange={e=>setSemPick(e.target.value)}>
            <option value="">All Sems (1–8)</option>
            {[1,2,3,4,5,6,7,8].map(n=><option key={n} value={String(n)}>Sem {n}</option>)}
          </select>
          <input placeholder="Filter subjects & labs…" value={filterText} onChange={e=>setFilterText(e.target.value)} style={{padding:'.35rem .55rem',fontSize:'.82rem'}}/>
        </div>
        <div style={{maxHeight:'165px',overflow:'auto',display:'grid',gap:'.25rem'}}>
          {filteredChoices.map(([id,text])=>{
            const on=selected.includes(id);
            return <label key={id} className="inline" style={{fontSize:'.83rem',fontWeight:on?600:400,cursor:'pointer',padding:'.15rem .25rem',margin:0}}>
              <input type="checkbox" checked={on} onChange={()=>toggle(id)}/>
              <span>{text}</span>
            </label>;
          })}
          {!filteredChoices.length&&<small className="muted">No matching subjects or labs{semPick?` in Sem ${semPick}`:''}.</small>}
        </div>
      </div>
      <div className="inline" style={{marginTop:'.4rem'}}>
        <input placeholder="Or enter subject code…" value={custom} onChange={e=>setCustom(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();if(custom.trim()){setList([...selected,custom.trim()]);setCustom('')}}}}/>
        <button type="button" onClick={()=>{if(custom.trim()){setList([...selected,custom.trim()]);setCustom('')}}}>Add</button>
      </div>
    </div>;
  }

  return <div className="list-picker">
    <input type="hidden" {...fm.register(field.name,{required:!field.optional&&field.default===undefined})}/>
    {choices.length>0&&<div className="chip-grid">{choices.map(([id,text])=>{
      const on=selected.includes(id);
      return <button type="button" key={id} className={'chip'+(on?' on':'')} onClick={()=>toggle(id)}>{on?'✓ ':''}{text}</button>
    })}</div>}
    {(field.name==='equipment'||field.name==='required_equipment'||field.name==='qualified_subjects')&&<div className="inline" style={{marginTop:'.4rem'}}>
      <input placeholder={field.name==='qualified_subjects'?'Or enter subject code…':'Add equipment tag…'} value={custom} onChange={e=>setCustom(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();if(custom.trim()){setList([...selected,custom.trim()]);setCustom('')}}}}/>
      <button type="button" onClick={()=>{if(custom.trim()){setList([...selected,custom.trim()]);setCustom('')}}}>Add</button>
    </div>}
    {selected.length>0&&<small className="muted">Selected: {selected.join(', ')}</small>}
  </div>;
}

function Input({field,fm,editing,term,resource,sem,masterMode,onSubjectPick}:{field:Field;fm:any;editing:boolean;term?:string;resource?:string;sem?:number|null;masterMode?:boolean;onSubjectPick?:(hit:PresetSubject)=>void}){
  const ref=useData<Row[]>(field.ref||'',!!field.ref);
  const sections=useData<Row[]>('sections',(field.ref==='student-groups'&&!!term)||field.ref==='subjects'||(resource==='sections'&&field.name==='preferred_room_id'));
  const dbSubjects=useData<Row[]>('subjects',resource==='subjects'&&field.name==='subject_name');
  const terms=useData<Row[]>('academic-terms',!!term&&(field.name==='semester_number'||field.ref==='subjects'));
  const activeTerm=(terms.data||[]).find(t=>t.academic_term_id===term);
  const [subSem,setSubSem]=useState('');
  const [manualName,setManualName]=useState(false);
  const props=fm.register(field.name,{required:!field.optional&&field.default===undefined});
  if(field.type==='list'){
    return <ListPicker field={field} fm={fm} term={term}/>;
  }
  if(field.name==='semester_number'){
    const semList=[1,2,3,4,5,6,7,8].filter(n=>masterMode||!activeTerm||matchesTermSemester(n,activeTerm.designation,sem));
    const semProps=resource==='subjects'&&!editing?{
      ...props,
      onChange:(e:any)=>{
        props.onChange(e);
        setManualName(false);
        fm.setValue('subject_name','',{shouldDirty:true});
        fm.setValue('subject_code','',{shouldDirty:true});
        fm.setValue('subject_type','Theory',{shouldDirty:true});
        fm.setValue('credits','',{shouldDirty:true});
      }
    }:props;
    return <select {...semProps}><option value="">Select semester…</option>{semList.map(n=><option key={n} value={String(n)}>Semester {n}</option>)}</select>;
  }
  if(resource==='subjects'&&field.name==='subject_name'){
    const chosenSem=Number(fm.watch('semester_number'))||0;
    const currentName=String(fm.watch('subject_name')||'');
    const byCode=new Map<string,PresetSubject>();
    for(const p of CSE_SUBJECT_CATALOG)if(!chosenSem||p.sem===chosenSem)byCode.set(p.code,p);
    for(const s of (dbSubjects.data||[])){
      if(!chosenSem||Number(s.semester_number)===chosenSem){
        if(!byCode.has(s.subject_code))byCode.set(s.subject_code,{sem:Number(s.semester_number),code:s.subject_code,name:s.subject_name,type:s.subject_type,credits:Number(s.credits)||0});
      }
    }
    const list=[...byCode.values()].sort((a,b)=>(a.sem-b.sem)||a.name.localeCompare(b.name));
    const inCatalog=list.some(p=>p.name===currentName);
    if(manualName||(editing&&currentName&&!inCatalog)){
      return <div className="inline">
        <input {...props} placeholder="Enter subject name…"/>
        <button type="button" onClick={()=>setManualName(false)}>List</button>
      </div>;
    }
    return <>
      <input type="hidden" {...props}/>
      <select aria-label="Subject name" value={inCatalog?currentName:''} onChange={e=>{
        const val=e.target.value;
        if(val==='__OTHER__'){
          setManualName(true);
          fm.setValue('subject_name','',{shouldDirty:true});
          if(!editing){
            fm.setValue('subject_code','',{shouldDirty:true});
            fm.setValue('subject_type','Theory',{shouldDirty:true});
            fm.setValue('credits','',{shouldDirty:true});
          }
          return;
        }
        const hit=list.find(x=>x.name===val);
        fm.setValue('subject_name',val,{shouldDirty:true,shouldValidate:true,shouldTouch:true});
        if(hit){
          if(!editing)fm.setValue('subject_code',hit.code,{shouldDirty:true,shouldValidate:true,shouldTouch:true});
          fm.setValue('subject_type',hit.type,{shouldDirty:true,shouldValidate:true,shouldTouch:true});
          fm.setValue('credits',String(hit.credits),{shouldDirty:true,shouldValidate:true,shouldTouch:true});
          onSubjectPick?.(hit);
        }
      }}>
        <option value="">Select subject{chosenSem?` (Sem ${chosenSem})`:''}…</option>
        {list.map(p=><option key={p.code+':'+p.name} value={p.name}>{p.name} ({p.code})</option>)}
        <option value="__OTHER__">+ Other subject (enter manually)…</option>
      </select>
    </>;
  }
  if(field.ref||field.options||field.type==='bool'||field.type==='weekday'){
    let items=ref.data||[];
    if(field.ref&&term){
      if(field.ref==='student-groups'){
        const secIds=new Set((sections.data||[]).filter(s=>s.academic_term_id===term).map(s=>s.section_id));
        items=items.filter(r=>secIds.has(r.section_id));
      }else if(items.some(r=>'academic_term_id' in r)){
        items=items.filter(r=>r.academic_term_id===term);
      }
      if(items.some(r=>'status' in r)&&field.ref!=='academic-terms'){
        items=items.filter(r=>r.status!=='Archived');
      }
      if(resource==='sections'&&field.name==='preferred_room_id'){
        const currentSec=editing?String(fm.getValues('section_id')||''):'';
        const usedRooms=new Set((sections.data||[]).filter(s=>s.academic_term_id===term&&s.status!=='Archived'&&s.section_id!==currentSec&&s.preferred_room_id).map(s=>s.preferred_room_id));
        items=items.filter(r=>!usedRooms.has(r.room_id));
      }
    }
    if(field.ref==='subjects'){
      const pickedSecId=fm.watch('section_id');
      const pickedSec=(sections.data||[]).find(s=>s.section_id===pickedSecId);
      const effSem=subSem||(pickedSec?String(pickedSec.semester_number):'');
      const filtered=(effSem?items.filter(r=>String(r.semester_number)===effSem):items)
        .slice().sort((a,b)=>(a.semester_number-b.semester_number)||a.subject_code.localeCompare(b.subject_code));
      return <div style={{display:'grid',gap:'.4rem'}}>
        <select aria-label="Semester for subject" value={effSem} onChange={e=>setSubSem(e.target.value)} style={{fontSize:'.84rem'}}>
          <option value="">All semesters (1–8)</option>
          {[1,2,3,4,5,6,7,8].map(n=><option key={n} value={String(n)}>Semester {n}</option>)}
        </select>
        <select {...props}><option value="">Select subject{effSem?` (Sem ${effSem})`:''}…</option>{filtered.map(r=><option key={r.subject_code} value={r.subject_code}>{`Sem ${r.semester_number} · ${r.subject_code} · ${r.subject_name} (${r.subject_type})`}</option>)}</select>
      </div>;
    }
    const choices=field.ref?items.map(r=>[Object.values(r)[0],refLabel(field.ref!,r)]):field.type==='bool'?[['true','Yes'],['false','No']]:field.type==='weekday'?['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map((d,i)=>[i,d]):field.name==='assignment_role'?[['Primary','Primary'],['Team','Co-teacher']]:field.name==='category'?[['Holiday','Holiday'],['Examination','Examination']]:field.options!.map(o=>[o,o]);
    return <select {...props}><option value="">Select…</option>{choices.map(([v,name])=><option key={String(v)} value={String(v)}>{name}</option>)}</select>
  }
  return <div className="inline">
    <input {...props} readOnly={editing&&field.type==='id'&&resource!=='faculty'} type={['date','time','email'].includes(field.type)?field.type:['positive','nonnegative'].includes(field.type)?'number':'text'}/>
    {(!editing||resource==='faculty')&&field.type==='id'&&<button type="button" title="Generate ID" onClick={()=>fm.setValue(field.name,makeId(field.name==='event_id'?'calendar/events':field.name),{shouldDirty:true})}><Sparkles size={15}/></button>}
  </div>;
}

export function Records({resource,category,initialDate,term,sem,masterMode=false}:{resource:string;category?:string;initialDate?:string;term?:string;sem?:number|null;masterMode?:boolean}){
  const catalog=useData<Record<string,Spec>>('catalog');
  const spec=catalog.data?.[resource];
  const result=useData<Row[]>(resource);
  const inlineSubReq=resource==='subjects'&&!masterMode&&!!term;
  const terms=useData<Row[]>('academic-terms',(resource==='subjects'||resource==='faculty'||resource==='sections')&&!!term&&!masterMode);
  const termSections=useData<Row[]>('sections',['student-groups','faculty','subjects','teaching-requirements','faculty-allocations','day-overrides','calendar/events','fixed-sessions'].includes(resource));
  const allRooms=useData<Row[]>('rooms',['sections','fixed-sessions','calendar/events'].includes(resource));
  const allFaculty=useData<Row[]>('faculty',['faculty-allocations','faculty-availability','fixed-sessions','calendar/events','sections'].includes(resource));
  const allSubjects=useData<Row[]>('subjects',resource==='faculty'&&!masterMode);
  const allAllocs=useData<Row[]>('faculty-allocations',resource==='faculty'&&!masterMode);
  const allReqs=useData<Row[]>('teaching-requirements',resource==='faculty'||resource==='faculty-allocations'||resource==='fixed-sessions'||inlineSubReq);
  const allGroups=useData<Row[]>('student-groups',inlineSubReq||resource==='group-conflicts'||resource==='teaching-requirements');
  const wdays=useData<Row[]>('working-days',inlineSubReq);
  const workingStats=useData<Record<string,Row[]>>('calendar/working-days?term='+encodeURIComponent(term||''),inlineSubReq);
  const activeTerm=(terms.data||[]).find(t=>t.academic_term_id===term);
  const sectionIds=term?new Set((termSections.data||[]).filter(s=>s.academic_term_id===term&&matchesTermSemester(s.semester_number,activeTerm?.designation,sem)).map(s=>s.section_id)):null;
  const [search,setSearch]=useState(''),[roomFilter,setRoomFilter]=useState('ALL'),[item,setItem]=useState<Row|null>(null),[message,msg]=useState(''),[showArchived,setShowArchived]=useState(false),[showAllMaster,setShowAllMaster]=useState(false);
  const [sched,setSched]=useState({sessionType:'Theory',spw:3,totalClasses:45,duration:55,maxPerDay:1,dailyMandatory:true,sections:[] as string[],splitBatches:false,alsoLab:false,customClasses:false});
  const fm=useForm<Row>();

  const daysPerWeek=Math.max(1,(wdays.data||[]).filter(w=>w.academic_term_id===term).length||5);
  const remainingDays=useMemo(()=>{
    const map=workingStats.data||{};
    const keys=sched.sections.length?sched.sections.filter(k=>map[k]):Object.keys(map);
    if(!keys.length)return 0;
    const total=keys.reduce((sum,k)=>sum+(map[k]||[]).filter(d=>d.working).length,0);
    return Math.round(total/keys.length);
  },[workingStats.data,sched.sections]);
  const estWeeks=useMemo(()=>{
    if(remainingDays>0)return Math.max(1,Math.round(remainingDays/daysPerWeek));
    if(!activeTerm)return 15;
    const st=new Date(activeTerm.first_day+'T12:00:00Z').getTime();
    const en=new Date((activeTerm.last_day||activeTerm.teaching_cutoff||activeTerm.end_date)+'T12:00:00Z').getTime();
    return Math.max(1,Math.round((en-st)/(7*86400*1000)));
  },[activeTerm,remainingDays,daysPerWeek]);

  if(!spec)return <p>Loading field definitions…</p>;
  const s=spec;
  const scopeActive=!masterMode&&!showAllMaster;
  const rows=(result.data||[]).filter(r=>{
    if(category&&r.category!==category)return false;
    if(term&&!masterMode&&'academic_term_id' in r&&r.academic_term_id!==term)return false;
    if(resource==='sections'&&scopeActive&&!matchesTermSemester(r.semester_number,activeTerm?.designation,sem))return false;
    if(resource==='subjects'&&scopeActive&&term&&activeTerm&&!matchesTermSemester(r.semester_number,activeTerm.designation,sem))return false;
    if(resource==='faculty'&&scopeActive&&term&&!isFacultyForSemester(r,allSubjects.data||[],allAllocs.data||[],allReqs.data||[],termSections.data||[],term,activeTerm?.designation,sem))return false;
    if(resource==='student-groups'&&!masterMode&&sectionIds&&!sectionIds.has(r.section_id))return false;
    if(resource==='rooms'&&roomFilter!=='ALL'&&r.room_type!==roomFilter)return false;
    if(!showArchived&&r.status==='Archived')return false;
    return Object.values(r).join(' ').toLowerCase().includes(search.toLowerCase());
  });
  const template=category?({'Holiday':'Holidays','Examination':'Examinations','College-event':'College_Events','Faculty-leave':'Faculty_Leave','Room-closure':'Room_Availability','External-reservation':'External_Reservations'}[category]):s.sheet;
  const file=template&&template!=='Calendar_Events'?template:'master';
  const columns=PRIMARY_COLUMNS[resource]||s.fields.slice(0,6).map(f=>f.name);

  function open(r:Row){
    msg('');
    setItem(r);
    const isNew=!r[s.pk];
    fm.reset(Object.fromEntries(s.fields.map(f=>{
      let v=r[f.name];
      if(v===undefined||v===null){
        if(f.name===s.pk&&isNew)v=resource==='subjects'?'':makeId(resource,category);
        else if(f.name==='category')v=category;
        else if(f.name==='academic_term_id'&&term)v=term;
        else if(f.name==='semester_number'&&(resource==='subjects'||resource==='sections'))v=sem||(activeTerm?.designation==='Even'?4:5);
        else if(initialDate&&['start_date','end_date','date','specific_date'].includes(f.name))v=initialDate;
        else if(f.name==='approval'&&category)v='Approved';
        else v=r[f.name]===null?'':(f.default??'');
      }
      return [f.name,Array.isArray(v)?v.join(';'):String(v)];
    })));
    if(inlineSubReq){
      const subSem=Number(r.semester_number)||sem||(activeTerm?.designation==='Even'?4:5);
      const matchingSecs=(termSections.data||[]).filter(sec=>sec.academic_term_id===term&&sec.status==='Active'&&Number(sec.semester_number)===subSem).map(sec=>sec.section_id);
      const existingReqs=r.subject_code?(allReqs.data||[]).filter(q=>q.academic_term_id===term&&q.subject_code===r.subject_code):[];
      const mainReq=existingReqs.find(q=>q.session_type!=='Laboratory')||existingReqs[0];
      const hasLabReq=existingReqs.some(q=>q.session_type==='Laboratory');
      if(mainReq){
        const dur=Number(mainReq.session_duration_minutes)||55;
        const spw=Number(mainReq.sessions_per_week)||3;
        const cls=Math.max(1,Math.round(Number(mainReq.semester_required_minutes||spw*dur*estWeeks)/dur));
        setSched({
          sessionType:mainReq.session_type||'Theory',
          spw,
          totalClasses:cls,
          duration:dur,
          maxPerDay:Number(mainReq.max_sessions_per_day)||1,
          dailyMandatory:mainReq.daily_limit_mandatory!==false,
          sections:[...new Set(existingReqs.map(q=>q.section_id))],
          splitBatches:existingReqs.some(q=>!!q.student_group_id),
          alsoLab:mainReq.session_type!=='Laboratory'&&hasLabReq,
          customClasses:true,
        });
      }else{
        const isLab=r.subject_type==='Laboratory';
        const spw=isLab?1:Math.max(1,Math.min(5,Number(r.credits)||3));
        const dur=isLab?110:55;
        setSched({
          sessionType:isLab?'Laboratory':'Theory',
          spw,
          totalClasses:spw*estWeeks,
          duration:dur,
          maxPerDay:1,
          dailyMandatory:true,
          sections:matchingSecs,
          splitBatches:isLab,
          alsoLab:false,
          customClasses:false,
        });
      }
    }
  }

  async function submit(values:Row){
    try{
      const id=item?.[s.pk];
      if(inlineSubReq&&term){
        await api('subjects/batch','POST',{mode:'upsert',items:[values]});
        const code=String(values.subject_code||'').trim();
        if(String(values.subject_type||'')==='NSS'){
          if(code){
            const existing=(allReqs.data||[]).filter(q=>q.academic_term_id===term&&q.subject_code===code);
            for(const oldReq of existing){try{await api('teaching-requirements/'+encodeURIComponent(oldReq.requirement_id),'DELETE')}catch{}}
          }
          setItem(null);msg('NSS / Activity subject saved (legend only, excluded from timetable calculation).');
          await refresh();
          return;
        }
        if(code&&sched.sections.length){
          const suffix=sched.sessionType==='Laboratory'?'LAB':sched.sessionType==='Tutorial'?'TUT':'';
          const items:Row[]=[];
          for(const sid of sched.sections){
            const secGroups=(allGroups.data||[]).filter(g=>g.section_id===sid);
            if(sched.sessionType==='Laboratory'&&sched.splitBatches&&secGroups.length){
              for(const g of secGroups){
                items.push({
                  requirement_id:`${sid}-${code}-LAB-${g.group_id}`,
                  academic_term_id:term,subject_code:code,section_id:sid,student_group_id:g.group_id,
                  session_type:'Laboratory',sessions_per_week:sched.spw,session_duration_minutes:sched.duration,
                  semester_required_minutes:sched.totalClasses*sched.duration,required_room_type:'Laboratory',
                  max_sessions_per_day:sched.maxPerDay||null,daily_limit_mandatory:sched.dailyMandatory,
                  min_teaching_days:null,required_equipment:[],
                });
              }
            }else{
              items.push({
                requirement_id:[sid,code,suffix].filter(Boolean).join('-'),
                academic_term_id:term,subject_code:code,section_id:sid,student_group_id:null,
                session_type:sched.sessionType,sessions_per_week:sched.spw,session_duration_minutes:sched.duration,
                semester_required_minutes:sched.totalClasses*sched.duration,
                required_room_type:sched.sessionType==='Laboratory'?'Laboratory':'Classroom',
                max_sessions_per_day:sched.maxPerDay||null,daily_limit_mandatory:sched.dailyMandatory,
                min_teaching_days:null,required_equipment:[],
              });
            }
            if(sched.alsoLab&&sched.sessionType!=='Laboratory'){
              items.push({
                requirement_id:`${sid}-${code}-LAB`,
                academic_term_id:term,subject_code:code,section_id:sid,student_group_id:null,
                session_type:'Laboratory',sessions_per_week:1,session_duration_minutes:110,
                semester_required_minutes:Math.max(1,estWeeks)*110,required_room_type:'Laboratory',
                max_sessions_per_day:1,daily_limit_mandatory:true,min_teaching_days:null,required_equipment:[],
              });
            }
          }
          await api('teaching-requirements/batch','POST',{mode:'upsert',items});
        }
        setItem(null);msg('Subject & class requirements saved.');
        await refresh();
        return;
      }
      await api(resource+(id?'/'+encodeURIComponent(id):''),id?'PATCH':'POST',values);
      setItem(null);msg('Record saved.');
      await refresh();
    }catch(e){msg(String(e))}
  }

  const secNameMap=Object.fromEntries((termSections.data||[]).map(x=>[x.section_id,x.section_name]));
  const roomNameMap=Object.fromEntries((allRooms.data||[]).map(x=>[x.room_id,x.room_name]));
  const facNameMap=Object.fromEntries((allFaculty.data||[]).map(x=>[x.faculty_id,x.faculty_name]));
  const grpNameMap=Object.fromEntries((allGroups.data||[]).map(x=>[x.group_id,`${secNameMap[x.section_id]||x.section_id} · ${x.batch_name}`]));
  const reqNameMap=Object.fromEntries((allReqs.data||[]).map(x=>[x.requirement_id,`${secNameMap[x.section_id]||x.section_id} · ${x.subject_code} (${x.session_type})`]));
  const displayRows=rows.map(r=>({
    ...r,
    ...(r.section_id?{section_id:secNameMap[r.section_id]||r.section_id}:{}),
    ...(r.preferred_room_id?{preferred_room_id:roomNameMap[r.preferred_room_id]||r.preferred_room_id}:{}),
    ...(r.room_id?{room_id:roomNameMap[r.room_id]||r.room_id}:{}),
    ...(r.faculty_id&&resource!=='faculty'?{faculty_id:facNameMap[r.faculty_id]||r.faculty_id}:{}),
    ...(r.class_incharge_id?{class_incharge_id:facNameMap[r.class_incharge_id]||r.class_incharge_id}:{}),
    ...(r.group_id?{group_id:grpNameMap[r.group_id]||r.group_id}:{}),
    ...(r.conflicted_group_id?{conflicted_group_id:grpNameMap[r.conflicted_group_id]||r.conflicted_group_id}:{}),
    ...(r.requirement_id?{requirement_id:reqNameMap[r.requirement_id]||r.requirement_id}:{}),
    ...(Array.isArray(r.affected_section_ids)?{affected_section_ids:r.affected_section_ids.map((v:string)=>v==='ALL'?'All sections':(secNameMap[v]||v))}:{}),
    ...(Array.isArray(r.affected_faculty_ids)?{affected_faculty_ids:r.affected_faculty_ids.map((v:string)=>facNameMap[v]||v)}:{}),
    ...(Array.isArray(r.faculty_ids)?{faculty_ids:r.faculty_ids.map((v:string)=>facNameMap[v]||v)}:{}),
    ...(Array.isArray(r.reserved_room_ids)?{reserved_room_ids:r.reserved_room_ids.map((v:string)=>roomNameMap[v]||v)}:{}),
    _raw:r,
  }));

  async function archive(r:Row){
    const name=r.faculty_name||r.section_name||r.room_name||r.subject_name||r.event_name||r.batch_name||r[s.pk];
    if(!window.confirm('Archive or remove '+name+'?'))return;
    try{await api(resource+'/'+encodeURIComponent(r[s.pk]),'DELETE');msg('Record updated.');await refresh()}catch(e){msg(String(e))}
  }

  async function approveEvent(r:Row){
    try{await api(resource+'/'+encodeURIComponent(r[s.pk]),'PATCH',{approval:'Approved'});msg(r.event_name+' approved.');await refresh()}catch(e){msg(String(e))}
  }

  return <>
    <div className="title-row">
      <div><p className="eyebrow">{masterMode?'Master database':'Academic records'}</p><h1>{masterMode?(resource==='faculty'?'Master faculty DB':resource==='rooms'?'Master rooms & labs DB':'Master subjects DB (Sem 1–8)'):category?label(category.replaceAll('-',' ')):`${s.title}${sem&&(resource==='subjects'||resource==='faculty'||resource==='sections')?` · Sem ${sem}`:''}`}</h1></div>
      <button className="primary" onClick={()=>open({})}><Plus/> Add record</button>
    </div>
    <section className="panel">
      <div className="toolbar">
        <label className="search"><Search/><input aria-label="Search records" placeholder="Search records" value={search} onChange={e=>setSearch(e.target.value)}/></label>
        {resource==='rooms'&&<select aria-label="Filter room type" style={{width:'auto'}} value={roomFilter} onChange={e=>setRoomFilter(e.target.value)}><option value="ALL">All types</option><option value="Classroom">Classrooms</option><option value="Laboratory">Laboratories</option><option value="Seminar">Seminar halls</option><option value="Studio">Studios</option><option value="Other">Other</option></select>}
        {!masterMode&&(resource==='faculty'||resource==='subjects')&&<label className="inline" style={{fontSize:'.83rem'}}><input type="checkbox" checked={showAllMaster} onChange={e=>setShowAllMaster(e.target.checked)}/>Show all master</label>}
        {s.fields.some(f=>f.name==='status')&&<label className="inline" style={{fontSize:'.83rem'}}><input type="checkbox" checked={showArchived} onChange={e=>setShowArchived(e.target.checked)}/>Show archived</label>}
        <Link to="/imports"><Upload/>Import Excel</Link>
        <a href={'/api/v1/templates/'+file+'/download'}><FileSpreadsheet/>Template</a>
        <a href={'/api/v1/templates/'+file+'/download?kind=sample'}>Sample</a>
        <a href={'/api/v1/templates/'+file+'/download?kind=current'}>Export</a>
      </div>
      {!masterMode&&!showAllMaster&&(resource==='faculty'||resource==='subjects')&&<p className="muted" style={{fontSize:'.82rem',padding:'.4rem 1rem 0'}}>Filtered to {sem?`Semester ${sem}`:`${activeTerm?.designation||''} semesters`}. Manage all semesters in <Link to={resource==='faculty'?'/master-faculty':'/master-subjects'}>{resource==='faculty'?'Master faculty DB':'Master subjects DB'}</Link>.</p>}
      <Notice text={!item?message||result.error?.message||'':''}/>
      <Table rows={displayRows} columns={columns} action={r=><div className="inline">
        {resource==='calendar/events'&&r._raw.approval==='Draft'&&<button onClick={()=>approveEvent(r._raw)}><CheckCircle2/>Approve</button>}
        <button onClick={()=>open(r._raw)}>Edit</button>
        <button onClick={()=>archive(r._raw)}>{'status' in r._raw?'Archive':'Remove'}</button>
      </div>}/>
    </section>
    {item&&<Modal title={item[s.pk]?'Edit record':'Add record'} close={()=>setItem(null)}>
      <form onSubmit={fm.handleSubmit(submit,()=>msg('Complete all required fields.'))}>
        {resource==='faculty-availability'&&<p className="muted" style={{fontSize:'.84rem',marginBottom:'.75rem'}}>For a single-day or week-long full-day leave, enter <b>Effective start date</b> and <b>Effective end date</b> (or <b>Specific date</b>) and leave <b>Weekday</b>, <b>Start time</b>, and <b>End time</b> blank — it will be treated as a full day off during timetable generation.</p>}
        <div className="field-grid">
          {(resource==='subjects'
            ?[...s.fields].sort((a,b)=>{
              const order=['subject_name','subject_code','department_code','semester_number','subject_type','credits','status'];
              return (order.indexOf(a.name)+1||99)-(order.indexOf(b.name)+1||99);
            })
            :s.fields).map(f=>f.type==='id'&&!['academic-terms','faculty'].includes(resource)
              ?<input key={f.name} type="hidden" {...fm.register(f.name)}/>
              :<label key={f.name} className={f.type==='list'?'span-2':''}>{fieldLabel(f.name)}{!f.optional&&f.default===undefined?' *':''}<Input field={f} fm={fm} editing={!!item[s.pk]} term={term} resource={resource} sem={sem} masterMode={masterMode} onSubjectPick={hit=>{
              if(!inlineSubReq)return;
              const isLab=hit.type==='Laboratory';
              const spw=isLab?1:Math.max(1,Math.min(5,Number(hit.credits)||3));
              const dur=isLab?110:55;
              const matchingSecs=(termSections.data||[]).filter(sec=>sec.academic_term_id===term&&sec.status==='Active'&&Number(sec.semester_number)===hit.sem).map(sec=>sec.section_id);
              setSched(prev=>({...prev,sessionType:isLab?'Laboratory':'Theory',spw,totalClasses:spw*estWeeks,duration:dur,splitBatches:isLab,sections:matchingSecs.length?matchingSecs:prev.sections,customClasses:false}));
            }}/></label>)}
        </div>
        {inlineSubReq&&(()=>{
          const watchedType=String(fm.watch('subject_type')||'');
          if(watchedType==='NSS'){
            return <div style={{borderTop:'1px solid var(--border)',paddingTop:'.9rem',marginTop:'.8rem'}}>
              <h3 style={{margin:'0 0 .35rem'}}>Course table display (NSS / Activity)</h3>
              <p className="muted" style={{fontSize:'.84rem',margin:0}}>Subjects with type <strong>NSS</strong> appear in the course table below the timetable (with L-T-P <code>0+0+2</code> and <code>0</code> credits) and are <strong>excluded from timetable slot calculation</strong>.</p>
            </div>;
          }
          const watchedSem=Number(fm.watch('semester_number'))||sem||(activeTerm?.designation==='Even'?4:5);
          const matchSecs=(termSections.data||[]).filter(sec=>sec.academic_term_id===term&&sec.status==='Active'&&Number(sec.semester_number)===watchedSem);
          const hasGroups=sched.sections.some(sid=>(allGroups.data||[]).some(g=>g.section_id===sid));
          return <div style={{borderTop:'1px solid var(--border)',paddingTop:'.9rem',marginTop:'.8rem'}}>
            <h3 style={{margin:'0 0 .35rem'}}>Class schedule for semester</h3>
            <p className="muted" style={{fontSize:'.82rem',marginBottom:'.75rem'}}>{remainingDays>0?`Remaining working days: ${remainingDays} day(s) after Holidays & Examinations (~${estWeeks} working weeks at ${daysPerWeek} days/week).`:`Using ~${estWeeks} working weeks estimate.`}</p>
            <div className="field-grid">
              <label>Session type<select value={sched.sessionType} onChange={e=>{const st=e.target.value;const isLab=st==='Laboratory';const spw=isLab?1:sched.spw;const dur=isLab?110:55;setSched({...sched,sessionType:st,spw,duration:dur,totalClasses:sched.customClasses?sched.totalClasses:spw*estWeeks,splitBatches:isLab})}}><option>Theory</option><option>Laboratory</option><option>Tutorial</option><option>Other</option></select></label>
              <label>Sessions per week<input type="number" min={1} max={20} value={sched.spw} onChange={e=>{const spw=Math.max(1,+e.target.value);setSched({...sched,spw,totalClasses:sched.customClasses?sched.totalClasses:spw*estWeeks})}}/></label>
              <label>Total classes for semester ({sched.totalClasses*sched.duration}m)<input type="number" min={1} max={300} value={sched.totalClasses} onChange={e=>setSched({...sched,totalClasses:Math.max(1,+e.target.value),customClasses:true})}/></label>
              <label>Duration of one class (minutes)<input type="number" min={30} step={5} value={sched.duration} onChange={e=>setSched({...sched,duration:Math.max(30,+e.target.value)})}/></label>
              <label>Max sessions per day<input type="number" min={1} max={8} value={sched.maxPerDay} onChange={e=>setSched({...sched,maxPerDay:Math.max(1,+e.target.value)})}/></label>
            </div>
            <div style={{marginBottom:'.75rem'}}>
              <strong style={{fontSize:'.85rem'}}>Apply to sections (Sem {watchedSem}):</strong>
              {matchSecs.length?<div className="chip-grid" style={{marginTop:'.4rem'}}>
                {matchSecs.map(sec=>{const on=sched.sections.includes(sec.section_id);return <button type="button" key={sec.section_id} className={'chip'+(on?' on':'')} onClick={()=>setSched({...sched,sections:on?sched.sections.filter(x=>x!==sec.section_id):[...sched.sections,sec.section_id]})}>{on?'✓ ':''}{sec.section_name}</button>})}
              </div>:<p className="muted" style={{fontSize:'.82rem',marginTop:'.3rem'}}>No active sections in Sem {watchedSem} yet — subject will still save to Master DB.</p>}
            </div>
            <div className="inline wrap" style={{marginBottom:'.75rem',gap:'1rem'}}>
              <label className="inline" style={{fontSize:'.85rem'}}><input type="checkbox" checked={sched.dailyMandatory} onChange={e=>setSched({...sched,dailyMandatory:e.target.checked})}/>Daily limit is mandatory</label>
              {sched.sessionType==='Laboratory'&&hasGroups&&<label className="inline" style={{fontSize:'.85rem'}}><input type="checkbox" checked={sched.splitBatches} onChange={e=>setSched({...sched,splitBatches:e.target.checked})}/>Split across lab batches (A1/A2)</label>}
              {sched.sessionType!=='Laboratory'&&<label className="inline" style={{fontSize:'.85rem'}}><input type="checkbox" checked={sched.alsoLab} onChange={e=>setSched({...sched,alsoLab:e.target.checked})}/>+ Also include 1/wk Lab (110m)</label>}
            </div>
          </div>;
        })()}
        <Notice text={message}/>
        <button className="primary" disabled={fm.formState.isSubmitting}>Save record</button>
      </form>
    </Modal>}
  </>;
}
