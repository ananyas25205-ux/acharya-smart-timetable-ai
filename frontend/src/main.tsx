import React,{useState} from 'react';
import {createRoot} from 'react-dom/client';
import {QueryClientProvider} from '@tanstack/react-query';
import {BrowserRouter,Link,NavLink,useLocation} from 'react-router-dom';
import {useForm} from 'react-hook-form';
import {z} from 'zod';
import {LayoutDashboard,BookOpen,CalendarDays,CalendarRange,SlidersHorizontal,Settings2,ChevronDown,Menu,LogOut,Eye,EyeOff,LockKeyhole,UserRound,Building2,PanelLeft,CalendarClock} from 'lucide-react';
import {api,setSession,useData,queryClient,refresh,Row,Spec} from './services';
import {Brand,Notice,Table} from './ui';
import {AvailabilityGrid,SemesterTools} from "./views";
import Dashboard from './dashboard';
import {Records} from './records';
import {CalendarView,Imports,Settings,Setup} from './admin';
import {Generate,Timetables} from './scheduling';
import {Integrations,Backups} from './integrations';
import './theme/acharya-theme.css';

const groups=[
 {title:'Overview',icon:LayoutDashboard,items:[['Dashboard','']]},
 {title:'Academic management',icon:BookOpen,items:[['Academic semester','academic-terms'],['Sections','sections'],['Faculty','faculty'],['Subjects','subjects'],['Teaching requirements','teaching-requirements'],['Faculty allocation','faculty-allocations'],['Classrooms and laboratories','rooms'],['Laboratory batches','student-groups'],['Group overlaps','group-conflicts']]},
 {title:'Calendar management',icon:CalendarDays,items:[['Academic calendar','calendar'],['Holidays','holidays'],['Examinations','examinations'],['College events','events'],['Working days','working-days'],['Period timings','period-timings'],['Special working days','day-overrides'],['Faculty availability','faculty-availability'],['Faculty leave','leave'],['Room closures','closures'],['External reservations','reservations']]},
 {title:'Timetable management',icon:CalendarRange,items:[['Generate timetable','generate'],['Weekly timetable','weekly'],['Semester timetable','semester'],['Timetable editor','editor'],['Fixed sessions','fixed-sessions'],['Faculty timetable','faculty-timetable'],['Room and lab timetable','room-timetable'],['Teaching hour tracker','coverage'],['Recovery classes','recovery'],['Timetable history','timetables']]},
 {title:'Optimization',icon:SlidersHorizontal,items:[['Hard and soft constraints','constraints'],['Algorithm comparison','compare'],['Solver settings','solver-settings']]},
 {title:'Administration',icon:Settings2,items:[['Setup wizard','setup'],['Excel import center','imports'],['Reports and exports','reports'],['Calendar integration','integration'],['Backup and restore','backups'],['Application settings','settings'],['Audit logs','audit']]}];
const eventPages:Record<string,string>={holidays:'Holiday',examinations:'Examination',events:'College-event',leave:'Faculty-leave',closures:'Room-closure',reservations:'External-reservation'};

function Login(){const {register,handleSubmit,formState:{isSubmitting}}=useForm<{username:string;password:string}>();const [show,setShow]=useState(false),[msg,setMsg]=useState('');
 return <main className="login"><section className="login-identity"><div className="institution"><Brand/><div>Acharya Institute of Technology<small>Bengaluru</small></div></div><div className="identity-title"><span className="orange-rule"/><p>Department of Computer Science and Engineering</p><h1>Smart<br/>Timetable <em>AI</em></h1></div><div className="schedule-art" aria-hidden="true">{Array.from({length:35},(_,i)=><i key={i} className={'b'+((i*7+i%4)%6)}/>)}</div><div className="identity-foot"><CalendarClock size={18}/> Academic planning workspace</div></section><section className="login-form"><div className="login-inner"><p className="eyebrow"><LockKeyhole size={14}/> Administrator access</p><h2>Sign in</h2><p className="muted">Access your department’s timetable workspace.</p><form onSubmit={handleSubmit(async values=>{const check=z.object({username:z.string().trim().min(1),password:z.string().min(1)}).safeParse(values);if(!check.success){setMsg('Enter your username and password.');return}try{const u=await api('auth/login','POST',check.data);setSession(u.csrf);queryClient.setQueryData(['auth/me'],u)}catch(e){setMsg(String(e))}})}><label>Username or email<input {...register('username')} autoComplete="username" required autoFocus/></label><label>Password<div className="password"><input {...register('password')} autoComplete="current-password" type={show?'text':'password'} required/><button type="button" aria-label={show?'Hide password':'Show password'} onClick={()=>setShow(!show)}>{show?<EyeOff size={19}/>:<Eye size={19}/>}</button></div></label><Notice text={msg}/><button className="primary full" disabled={isSubmitting}>{isSubmitting?'Signing in…':'Sign in'}</button></form></div></section></main>
}
function Audit(){const q=useData<Row[]>('audit-logs');return <><h1>Audit logs</h1><section className="panel"><Table rows={q.data||[]} columns={['created_at','actor','action','detail']}/></section></>}
function Workspace({user}:{user:Row}){
 const page=useLocation().pathname.slice(1);const [term,setTerm]=useState(''),[side,setSide]=useState(false);
 const [open,setOpen]=useState<Record<string,boolean>>({});
 const q=useData('dashboard'+(term?'?term='+encodeURIComponent(term):''),true,15000),config=useData('settings'),catalog=useData<Record<string,Spec>>('catalog');
 const d=q.data,tid=d?.term?.academic_term_id||'';
 const current=groups.find(g=>g.items.some(i=>i[1]===page));
 const title=current?.items.find(i=>i[1]===page)?.[0]||'Dashboard';
 function view(){if(!d)return <Notice text={q.error?.message||'Loading academic workspace…'}/>;
 if(!page)return <>{!config.data?.setup_step&&<div className="setup-prompt"><span>Configure your department workspace</span><Link to="/setup">Open setup wizard</Link></div>}<Dashboard data={d}/></>;
 if(page in eventPages)return <Records key={page} resource="calendar/events" category={eventPages[page]}/>;
 if(catalog.data?.[page])return <><Records key={page} resource={page}/>{page==="academic-terms"&&<SemesterTools term={tid}/ >}{page==="faculty-availability"&&<AvailabilityGrid term={tid}/>}</>;
 if(['compare','generate','solver-settings'].includes(page))return <Generate key={page} term={tid} compare={page==='compare'}/>;
 if(['weekly','semester','editor','faculty-timetable','room-timetable','recovery','timetables','reports'].includes(page))return <Timetables key={page} term={tid} view={page}/>;
 if(page==='coverage')return <><p className="eyebrow">Timetable management</p><h1>Teaching hour tracker</h1><section className="panel"><Table rows={d.coverage.map((r:Row)=>({requirement:r.name,section:r.section,required_hours:r.required/60,scheduled_hours:r.scheduled/60,shortage_hours:Math.max(0,r.required-r.scheduled)/60}))}/></section></>;
 if(page==='calendar')return <CalendarView key={tid} data={d}/>;
 if(page==='setup')return <Setup/>;if(page==='imports')return <Imports/>;if(page==='audit')return <Audit/>;if(page==='settings'||page==='constraints')return <Settings key={page} constraints={page==='constraints'}/>;
 if(page==='integration')return <Integrations term={tid}/>;if(page==='backups')return <Backups/>;
 return <p>Page unavailable. <Link to="/">Return to dashboard</Link></p>}
 return <div className={'shell '+(side?'menu-open':'')}><aside><div className="sidebar-brand"><Brand/><b>Smart Timetable AI</b></div><nav>{groups.map(g=>{const active=g.items.some(i=>i[1]===page);const expanded=open[g.title]??(active||g.title==='Overview');return <div className="nav-group" key={g.title}><button className="nav-label" onClick={()=>setOpen({...open,[g.title]:!expanded})} aria-expanded={expanded}><g.icon size={17}/>{g.title}<ChevronDown size={14} className={expanded?'rotated':''}/></button>{expanded&&g.items.map(([name,url])=><NavLink end key={url} to={'/'+url} onClick={()=>setSide(false)}>{name}</NavLink>)}</div>})}</nav><div className="sidebar-foot"><Building2 size={18}/> Computer Science &amp; Engineering</div></aside><div className="main-col"><header><button className="icon" aria-label="Toggle navigation" onClick={()=>setSide(!side)}><PanelLeft size={20}/></button><div className="header-school">{config.data?.institution||'Acharya Institute of Technology'}<small>{config.data?.department||'Department of Computer Science and Engineering'}</small></div><select aria-label="Academic semester" value={tid} onChange={e=>setTerm(e.target.value)}>{(d?.terms||[]).map((t:Row)=><option key={t.academic_term_id} value={t.academic_term_id}>{t.academic_year} · {t.designation}</option>)}</select><span className="avatar" title={user.username}><UserRound size={17}/></span><button className="icon" aria-label="Sign out" onClick={async()=>{await api('auth/logout','POST');setSession('');queryClient.clear();queryClient.setQueryData(['auth/me'],null)}}><LogOut size={17}/></button></header><main className="content"><div className="breadcrumb">Workspace <span>/</span> {current?.title} <span>/</span> <b>{title}</b></div>{view()}</main></div></div>
}
function App(){const q=useData<Row>('auth/me');if(q.isPending)return <main className="loading">Opening timetable workspace…</main>;if(!q.data)return <Login/>;setSession(q.data.csrf);return <Workspace user={q.data}/>}
createRoot(document.getElementById('root')!).render(<QueryClientProvider client={queryClient}><BrowserRouter><App/></BrowserRouter></QueryClientProvider>);
