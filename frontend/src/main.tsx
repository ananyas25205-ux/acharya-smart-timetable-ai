import React,{useState} from 'react';
import {createRoot} from 'react-dom/client';
import {QueryClientProvider} from '@tanstack/react-query';
import {BrowserRouter,Link,NavLink,useLocation} from 'react-router-dom';
import {useForm} from 'react-hook-form';
import {z} from 'zod';
import {LayoutDashboard,BookOpen,CalendarDays,CalendarRange,Settings2,ChevronDown,LogOut,Eye,EyeOff,LockKeyhole,UserRound,Building2,PanelLeft,CalendarClock,Bell} from 'lucide-react';
import {api,setSession,useData,queryClient,refresh,Row,Spec} from './services';
import {Brand,Notice,Table} from './ui';
import {ReportsCenter,SemesterTools,SolverSettings,CourseAllotment,CoverageTracker,TimetableReport} from "./views";
import {AllocationPlanner,BatchSplitter,PeriodTimingsBuilder,SectionsQuickBuilder,WorkingDaysBuilder} from './builders';
import Dashboard from './dashboard';
import {Records,inferTermSemester} from './records';
import {CalendarView,Imports,Settings,Setup} from './admin';
import {Generate,Timetables} from './scheduling';
import {Integrations,Backups} from './integrations';
import {ProfilePage,UsersPage} from './accounts';
import './theme/acharya-theme.css';

const groups=[
 {title:'Overview',icon:LayoutDashboard,items:[['Dashboard','']]},
 {title:'Academic management',icon:BookOpen,items:[['Academic semester','academic-terms'],['Sections','sections'],['Faculty','faculty'],['Subjects','subjects'],['Faculty allocation','faculty-allocations'],['Laboratory batches','student-groups']]},
 {title:'Calendar management',icon:CalendarDays,items:[['Academic calendar','calendar'],['Holidays','holidays'],['Examinations','examinations'],['Working days','working-days'],['Period timings','period-timings'],['Special working days','day-overrides']]},
 {title:'Timetable management',icon:CalendarRange,items:[['Generate timetable','generate'],['Semester timetable','semester'],['Timetable editor','editor'],['Faculty timetable','faculty-timetable'],['Course allotment','course-allotment'],['Teaching hour tracker','coverage'],['Timetable report','timetable-report'],['Timetable history','timetables']]},
 {title:'Rooms & infrastructure',icon:Building2,items:[['Classrooms and laboratories','rooms'],['Room and lab timetable','room-timetable']]},
 {title:'Administration',icon:Settings2,items:[['Master faculty DB','master-faculty'],['Master subjects DB','master-subjects'],['Master rooms & labs DB','master-rooms'],['Setup wizard','setup'],['Excel import center','imports'],['Reports and exports','reports'],['Calendar integration','integration'],['User accounts','users'],['Profile & email','profile'],['Backup and restore','backups'],['Application settings','settings'],['Audit logs','audit']]}];
const eventPages:Record<string,string>={holidays:'Holiday',examinations:'Examination'};

function Login(){const {register,handleSubmit,formState:{isSubmitting}}=useForm<{username:string;password:string}>();const [show,setShow]=useState(false),[msg,setMsg]=useState('');
 return <main className="login"><section className="login-identity"><div className="institution"><Brand/><div>Acharya Institute of Technology<small>Bengaluru</small></div></div><div className="identity-title"><span className="orange-rule"/><p>Department of Computer Science and Engineering</p><h1>Smart<br/>Timetable <em>AI</em></h1></div><div className="schedule-art" aria-hidden="true">{Array.from({length:35},(_,i)=><i key={i} className={'b'+((i*7+i%4)%6)}/>)}</div><div className="identity-foot"><CalendarClock size={18}/> Academic planning workspace</div></section><section className="login-form"><div className="login-inner"><p className="eyebrow"><LockKeyhole size={14}/> Administrator access</p><h2>Sign in</h2><p className="muted">Access your department’s timetable workspace.</p><form onSubmit={handleSubmit(async values=>{const check=z.object({username:z.string().trim().min(1),password:z.string().min(1)}).safeParse(values);if(!check.success){setMsg('Enter your username and password.');return}try{const u=await api('auth/login','POST',check.data);setSession(u.csrf);queryClient.setQueryData(['auth/me'],u)}catch(e){setMsg(String(e))}})}><label>Username or email<input {...register('username')} autoComplete="username" required autoFocus/></label><label>Password<div className="password"><input {...register('password')} autoComplete="current-password" type={show?'text':'password'} required/><button type="button" aria-label={show?'Hide password':'Show password'} onClick={()=>setShow(!show)}>{show?<EyeOff size={19}/>:<Eye size={19}/>}</button></div></label><Notice text={msg}/><button className="primary full" disabled={isSubmitting}>{isSubmitting?'Signing in…':'Sign in'}</button></form></div></section></main>
}
function Audit(){const q=useData<Row[]>('audit-logs');return <><h1>Audit logs</h1><section className="panel"><Table rows={q.data||[]} columns={['created_at','actor','action','detail']}/></section></>}
 function Workspace({user}:{user:Row}){
 const page=useLocation().pathname.slice(1);const [term,setTerm]=useState(''),[semChoice,setSemChoice]=useState<'auto'|'all'|number>('auto'),[side,setSide]=useState(false),[bellOpen,setBellOpen]=useState(false);
 const [open,setOpen]=useState<Record<string,boolean>>({});
 const role=user.role||'admin';
 const notifs=useData<Row[]>('notifications',true,10000);
 const unread=(notifs.data||[]).filter(n=>!n.is_read).length;
 const visibleGroups=role==='admin'?groups:role==='hod'?[
   {title:'Overview',icon:LayoutDashboard,items:[['Dashboard','']]},
   {title:'Calendar management',icon:CalendarDays,items:[['Academic calendar','calendar']]},
   {title:'Timetable management',icon:CalendarRange,items:[['Semester timetable','semester'],['Faculty timetable','faculty-timetable'],['Course allotment','course-allotment'],['Teaching hour tracker','coverage'],['Timetable history','timetables']]},
   {title:'Rooms & infrastructure',icon:Building2,items:[['Room and lab timetable','room-timetable']]},
   {title:'Administration',icon:Settings2,items:[['Reports and exports','reports'],['Profile & email','profile'],['Audit logs','audit']]},
 ]:[
   {title:'Overview',icon:LayoutDashboard,items:[['My timetable','faculty-timetable'],['Academic calendar','calendar']]},
   {title:'Account',icon:Settings2,items:[['Profile & password','profile']]},
 ];
 const allSections=useData<Row[]>('sections');
 const initialDash=useData('dashboard'+(term?'?term='+encodeURIComponent(term):''),true,15000);
 const baseTerm=initialDash.data?.term;
 const baseTid=baseTerm?.academic_term_id||term||'';
 const inferredSem=inferTermSemester(baseTid,allSections.data||[],baseTerm?.designation);
 const effectiveSem:number|null=semChoice==='all'?null:typeof semChoice==='number'?semChoice:inferredSem;
 const dashQuery=[term?'term='+encodeURIComponent(term):'',effectiveSem?'sem='+effectiveSem:''].filter(Boolean).join('&');
 const q=useData('dashboard'+(dashQuery?'?'+dashQuery:''),true,15000),config=useData('settings'),catalog=useData<Record<string,Spec>>('catalog');
 const d=q.data||initialDash.data,tid=d?.term?.academic_term_id||term||'';
 const semOptions=(d?.term?.designation==='Odd'?[1,3,5,7]:d?.term?.designation==='Even'?[2,4,6,8]:[1,2,3,4,5,6,7,8]);
 const current=visibleGroups.find(g=>g.items.some(i=>i[1]===page));
 const title=current?.items.find(i=>i[1]===page)?.[0]||'Dashboard';
 function view(){if(!d)return <Notice text={q.error?.message||'Loading academic workspace…'}/>;
 if(!page&&role==='faculty')return <Timetables key="faculty-home" term={tid} view="faculty-timetable" user={user} sem={effectiveSem}/>;
 if(!page&&!d.term&&!config.data?.setup_step&&role==='admin')return <Setup/>;
 if(!page)return <>{!config.data?.setup_step&&role==='admin'&&<div className="setup-prompt"><span>Configure your department workspace</span><Link to="/setup">Open setup wizard</Link></div>}<Dashboard data={d} role={role}/></>;
 if(page==='master-faculty')return <Records key="master-faculty" resource="faculty" masterMode/>;
 if(page==='master-subjects')return <Records key="master-subjects" resource="subjects" masterMode/>;
 if(page==='master-rooms')return <Records key="master-rooms" resource="rooms" masterMode/>;
 if(page in eventPages)return <Records key={`${page}-${tid}`} resource="calendar/events" category={eventPages[page]} term={tid}/>;
 if(catalog.data?.[page])return <>
   {page==='sections'&&<SectionsQuickBuilder key={`sec-${tid}-${effectiveSem||''}`} term={tid} sem={effectiveSem}/>}
   {page==='student-groups'&&<BatchSplitter key={`grp-${tid}-${effectiveSem||''}`} term={tid} sem={effectiveSem}/>}
   {page==='faculty-allocations'&&<AllocationPlanner key={`alloc-${tid}-${effectiveSem||''}`} term={tid} sem={effectiveSem}/>}
   {page==='working-days'&&<WorkingDaysBuilder key={`wd-${tid}`} term={tid}/>}
   {page==='period-timings'&&<PeriodTimingsBuilder key={`pt-${tid}`} term={tid}/>}
   {page==='faculty-allocations'
     ?<details className="panel pad"><summary style={{cursor:'pointer',fontWeight:600}}>Raw allocation table &amp; Excel import/export</summary><div style={{marginTop:'1rem'}}><Records key={`${page}-${tid}-${effectiveSem||''}`} resource={page} term={tid} sem={effectiveSem}/></div></details>
     :page==='working-days'
     ?null
     :<Records key={`${page}-${tid}-${effectiveSem||''}`} resource={page} term={page==='academic-terms'?undefined:tid} sem={effectiveSem}/>}
   {page==='subjects'&&<details className="panel pad"><summary style={{cursor:'pointer',fontWeight:600}}>Saved class requirements ({tid||'all terms'})</summary><div style={{marginTop:'1rem'}}><Records key={`req-inline-${tid}`} resource="teaching-requirements" term={tid} sem={effectiveSem}/></div></details>}
   {page==="academic-terms"&&<SemesterTools key={`st-${tid}`} term={tid}/>}
 </>;
 if(page==='solver-settings')return <SolverSettings/>;
 if(['compare','generate'].includes(page))return <Generate key={`${page}-${tid}`} term={tid} compare={page==='compare'}/>;
 if(['weekly','semester','editor','faculty-timetable','room-timetable','recovery','timetables'].includes(page))return <Timetables key={`${page}-${tid}-${effectiveSem||''}`} term={tid} view={page} user={user} sem={effectiveSem}/>;
 if(page==='reports')return <ReportsCenter key={`rep-${tid}-${effectiveSem||''}`} term={tid} user={user} sem={effectiveSem}/>;
 if(page==='course-allotment')return <CourseAllotment key={`ca-${tid}-${effectiveSem||''}`} term={tid} sem={effectiveSem}/>;
 if(page==='coverage')return <CoverageTracker key={`cov-${tid}-${effectiveSem||''}`} term={tid} sem={effectiveSem}/>;
 if(page==='timetable-report')return <TimetableReport key={`tr-${tid}-${effectiveSem||''}`} term={tid} sem={effectiveSem}/>;
 if(page==='calendar')return <CalendarView key={tid} data={d}/>;
 if(page==='profile')return <ProfilePage user={user}/>;
 if(page==='users'&&role==='admin')return <UsersPage/>;
 if(page==='setup')return <Setup/>;if(page==='imports')return <Imports term={tid}/>;if(page==='audit')return <Audit/>;if(page==='settings'||page==='constraints')return <Settings key={page} constraints={page==='constraints'}/>;
 if(page==='integration')return <Integrations term={tid}/>;if(page==='backups')return <Backups/>;
 return <p>Page unavailable. <Link to="/">Return to dashboard</Link></p>}
 return <div className={'shell '+(side?'menu-open':'')}><aside><div className="sidebar-brand"><Brand/><b>Smart Timetable AI</b></div><nav>{visibleGroups.map(g=>{const active=g.items.some(i=>i[1]===page);const expanded=open[g.title]??(active||g.title==='Overview');return <div className="nav-group" key={g.title}><button className="nav-label" onClick={()=>setOpen({...open,[g.title]:!expanded})} aria-expanded={expanded}><g.icon size={17}/>{g.title}<ChevronDown size={14} className={expanded?'rotated':''}/></button>{expanded&&g.items.map(([name,url])=><NavLink end key={url} to={'/'+url} onClick={()=>setSide(false)}>{name}</NavLink>)}</div>})}</nav><div className="sidebar-foot"><Building2 size={18}/> Computer Science &amp; Engineering</div></aside><div className="main-col"><header><button className="icon" aria-label="Toggle navigation" onClick={()=>setSide(!side)}><PanelLeft size={20}/></button><div className="header-school">{config.data?.institution||'Acharya Institute of Technology'}<small>{config.data?.department||'Department of Computer Science and Engineering'}</small></div><select aria-label="Academic semester" value={tid} onChange={e=>{setTerm(e.target.value);setSemChoice('auto')}}>{(d?.terms||[]).map((t:Row)=><option key={t.academic_term_id} value={t.academic_term_id}>{t.academic_year} · {t.designation}</option>)}</select><select aria-label="Working semester" style={{width:'auto',minWidth:'125px'}} value={effectiveSem??'all'} onChange={e=>setSemChoice(e.target.value==='all'?'all':Number(e.target.value))}><option value="all">All {d?.term?.designation||''} Sems</option>{semOptions.map(n=><option key={n} value={n}>Sem {n}</option>)}</select><div className="notif-wrap"><button type="button" className="icon notif-btn" aria-label="Notifications" onClick={()=>setBellOpen(!bellOpen)}><Bell size={18}/>{unread>0&&<span className="notif-dot">{unread}</span>}</button>{bellOpen&&<div className="notif-pop"><div className="inline" style={{justifyContent:'space-between',marginBottom:'.5rem'}}><strong>Notifications</strong>{unread>0&&<button type="button" style={{padding:'.2rem .5rem',fontSize:'.75rem'}} onClick={async()=>{await api('notifications/read-all','POST');await refresh()}}>Mark all read</button>}</div>{(notifs.data||[]).length?(notifs.data||[]).slice(0,8).map(n=><div key={n.id} className={'notif-item'+(n.is_read?'':' unread')}><Link to={n.link||'/'} onClick={async()=>{setBellOpen(false);if(!n.is_read){await api('notifications/'+n.id+'/read','POST');await refresh()}}}><strong>{n.title}</strong><small>{n.message}</small></Link></div>):<p className="muted" style={{fontSize:'.82rem'}}>No notifications yet.</p>}</div>}</div><Link to="/profile" className="avatar inline" style={{borderRadius:'999px',padding:'.4rem .75rem',fontSize:'.8rem'}} title="Profile & sender email"><UserRound size={16}/><span>{user.username} ({role.toUpperCase()})</span></Link><button className="icon" aria-label="Sign out" onClick={async()=>{await api('auth/logout','POST');setSession('');queryClient.clear();queryClient.setQueryData(['auth/me'],null)}}><LogOut size={17}/></button></header><main className="content"><div className="breadcrumb">Workspace <span>/</span> {current?.title} <span>/</span> <b>{title}</b></div>{view()}</main></div></div>
}
function App(){const q=useData<Row>('auth/me');if(q.isPending)return <main className="loading">Opening timetable workspace…</main>;if(!q.data)return <Login/>;setSession(q.data.csrf);return <Workspace user={q.data}/>}
createRoot(document.getElementById('root')!).render(<QueryClientProvider client={queryClient}><BrowserRouter><App/></BrowserRouter></QueryClientProvider>);
