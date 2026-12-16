import {useState} from 'react';
import {Link} from 'react-router-dom';
import {Mail,Send,ShieldCheck,UserPlus,CheckCircle2,AlertTriangle} from 'lucide-react';
import {api,useData,Row,refresh} from './services';
import {Modal,Notice,Table} from './ui';

export function ProfilePage({user}:{user:Row}){
  const mail=useData<Row>('profile/mail',user.role==='admin');
  const [preset,setPreset]=useState('gmail');
  const [host,setHost]=useState('');
  const [port,setPort]=useState<number|''>('');
  const [pw,setPw]=useState('');
  const [testTo,setTestTo]=useState('');
  const [msg,setMsg]=useState('');
  const [pwMsg,setPwMsg]=useState('');
  const [busy,setBusy]=useState(false);

  const curHost=host||mail.data?.smtp_host||'smtp.gmail.com';
  const curPort=port===''?(mail.data?.smtp_port||587):port;

  function pickPreset(v:string){
    setPreset(v);
    if(v==='gmail'){setHost('smtp.gmail.com');setPort(587)}
    else if(v==='outlook'){setHost('smtp.office365.com');setPort(587)}
  }

  async function saveMail(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();
    setBusy(true);setMsg('');
    const f=new FormData(e.currentTarget);
    try{
      await api('profile/mail','PUT',{
        sender_name:String(f.get('sender_name')||'').trim(),
        sender_email:String(f.get('sender_email')||'').trim(),
        smtp_host:curHost,
        smtp_port:Number(curPort),
        use_tls:f.get('use_tls')==='on',
        password:pw||undefined,
      });
      setPw('');
      setMsg('Sender email profile saved.');
      await refresh();
    }catch(err){setMsg(String(err))}finally{setBusy(false)}
  }

  async function sendTest(){
    setBusy(true);setMsg('');
    try{
      const r=await api('profile/mail/test','POST',{recipient:testTo.trim()||undefined});
      setMsg('Test email sent to '+r.recipient+'.');
    }catch(err){setMsg(String(err))}finally{setBusy(false)}
  }

  return <>
    <p className="eyebrow">Account &amp; Profile</p>
    <h1>Profile &amp; sender email</h1>
    <div className="dash-columns">
      <section className="panel pad">
        <h2>Signed-in account</h2>
        <div className="field-grid">
          <div><small className="muted">Username</small><p><strong>{user.username}</strong></p></div>
          <div><small className="muted">Role</small><p><span className="pill">{user.role==='admin'?'Timetable Coordinator':user.role==='hod'?'Head of Department (HOD)':'Faculty'}</span></p></div>
          <div><small className="muted">Name</small><p>{user.full_name||'—'}</p></div>
          <div><small className="muted">Email</small><p>{user.email||'—'}</p></div>
        </div>
        <h3 style={{marginTop:'1.2rem'}}>Change password</h3>
        <form onSubmit={async e=>{e.preventDefault();setPwMsg('');try{await api('auth/change-password','POST',Object.fromEntries(new FormData(e.currentTarget)));location.reload()}catch(err){setPwMsg(String(err))}}}>
          <div className="field-grid">
            <label>Current password<input name="current_password" type="password" required autoComplete="current-password"/></label>
            <label>New password (min 12 chars)<input name="new_password" type="password" minLength={12} required autoComplete="new-password"/></label>
          </div>
          <button>Change password</button>
          <Notice text={pwMsg}/>
        </form>
      </section>

      {user.role==='admin'&&<section className="panel pad">
        <h2><Mail size={18}/> Sender email for faculty timetables</h2>
        <p className="muted" style={{marginBottom:'1rem'}}>Specify the email account used to send individual Faculty Timetable PDFs to teachers. For Gmail demonstration, use a Google App Password.</p>
        {mail.data?<>
          <form onSubmit={saveMail}>
            <div className="field-grid">
              <label>Email provider preset<select value={preset} onChange={e=>pickPreset(e.target.value)}><option value="gmail">Gmail (smtp.gmail.com:587)</option><option value="outlook">Outlook / Microsoft 365 (587)</option><option value="custom">Custom SMTP</option></select></label>
              <label>Sender display name<input name="sender_name" required defaultValue={mail.data.sender_name}/></label>
              <label>Sender email address<input name="sender_email" type="email" required defaultValue={mail.data.sender_email} placeholder="you@gmail.com"/></label>
              <label>{mail.data.has_password?'App / SMTP password (saved)':'App / SMTP password *'}<input type="password" value={pw} onChange={e=>setPw(e.target.value)} placeholder={mail.data.has_password?'Leave blank to keep saved':'16-character App Password'} required={!mail.data.has_password}/></label>
              <label>SMTP host<input value={curHost} onChange={e=>{setPreset('custom');setHost(e.target.value)}} required/></label>
              <label>SMTP port<input type="number" min={1} max={65535} value={curPort} onChange={e=>{setPreset('custom');setPort(+e.target.value)}} required/></label>
            </div>
            <div className="inline wrap">
              <label className="inline"><input type="checkbox" name="use_tls" defaultChecked={mail.data.use_tls}/>Use STARTTLS</label>
              <button className="primary" disabled={busy}>Save email profile</button>
            </div>
          </form>
          {(mail.data.has_password||mail.data.env_configured)&&<div className="inline wrap" style={{marginTop:'1rem',paddingTop:'1rem',borderTop:'1px solid var(--border)'}}>
            <input style={{maxWidth:'260px'}} placeholder="Optional test recipient email" value={testTo} onChange={e=>setTestTo(e.target.value)}/>
            <button type="button" disabled={busy} onClick={sendTest}><Send size={15}/> Send test email</button>
          </div>}
          <Notice text={msg}/>
        </>:<p>Loading mail settings…</p>}
      </section>}
    </div>
  </>;
}

export function UsersPage(){
  const users=useData<Row[]>('users');
  const faculty=useData<Row[]>('faculty');
  const [role,setRole]=useState('hod');
  const [username,setUsername]=useState('');
  const [fullName,setFullName]=useState('');
  const [email,setEmail]=useState('');
  const [facultyId,setFacultyId]=useState('');
  const [password,setPassword]=useState('');
  const [msg,setMsg]=useState('');
  const [busy,setBusy]=useState(false);

  const activeFaculty=(faculty.data||[]).filter(f=>f.status==='Active');

  function pickFaculty(fid:string){
    setFacultyId(fid);
    const f=activeFaculty.find(x=>x.faculty_id===fid);
    if(f){
      if(!fullName)setFullName(f.faculty_name);
      if(!email&&f.email)setEmail(f.email);
      if(!username)setUsername(fid.toLowerCase());
    }
  }

  async function create(e:React.FormEvent){
    e.preventDefault();
    setBusy(true);setMsg('');
    try{
      await api('users','POST',{
        username:username.trim(),
        password,
        role,
        full_name:fullName.trim()||null,
        email:email.trim()||null,
        faculty_id:role==='faculty'?facultyId:null,
      });
      setUsername('');setFullName('');setEmail('');setFacultyId('');setPassword('');
      setMsg('User account created.');
      await refresh();
    }catch(err){setMsg(String(err))}finally{setBusy(false)}
  }

  async function toggleStatus(u:Row){
    const next=u.status==='Active'?'Archived':'Active';
    try{
      await api('users/'+encodeURIComponent(u.id),'PATCH',{status:next});
      setMsg(`Updated ${u.id} to ${next}.`);
      await refresh();
    }catch(err){setMsg(String(err))}
  }

  return <>
    <p className="eyebrow">Administration</p>
    <h1>User accounts (HOD &amp; Faculty)</h1>
    <div className="dash-columns">
      <section className="panel pad">
        <h2><UserPlus size={18}/> Create login account</h2>
        <p className="muted" style={{marginBottom:'1rem'}}>Create an <strong>HOD</strong> login to review and approve timetables, or a <strong>Faculty</strong> login for read-only personal timetable access.</p>
        <form onSubmit={create}>
          <div className="field-grid">
            <label>Role<select value={role} onChange={e=>setRole(e.target.value)}><option value="hod">HOD (Review &amp; Approve Timetables)</option><option value="faculty">Faculty (View Personal Timetable)</option><option value="admin">Timetable Coordinator (Admin)</option></select></label>
            {role==='faculty'&&<label>Linked faculty record *<select required value={facultyId} onChange={e=>pickFaculty(e.target.value)}><option value="">Select faculty…</option>{activeFaculty.map(f=><option key={f.faculty_id} value={f.faculty_id}>{f.faculty_name} ({f.faculty_id})</option>)}</select></label>}
            <label>Username *<input required value={username} onChange={e=>setUsername(e.target.value)} placeholder="e.g. hod_cse or f01"/></label>
            <label>Full name<input value={fullName} onChange={e=>setFullName(e.target.value)} placeholder="Dr. ..."/></label>
            <label>Email<input type="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="name@acharya.ac.in"/></label>
            <label>Password (min 12 chars) *<input type="password" minLength={12} required value={password} onChange={e=>setPassword(e.target.value)}/></label>
          </div>
          <button className="primary" disabled={busy}><ShieldCheck/> Create account</button>
        </form>
        <Notice text={msg}/>
      </section>
      <section className="panel pad">
        <h2>Existing accounts</h2>
        <Table rows={users.data||[]} columns={['id','role','full_name','email','faculty_id','status']} action={u=><button onClick={()=>toggleStatus(u)}>{u.status==='Active'?'Disable':'Enable'}</button>}/>
      </section>
    </div>
  </>;
}

export function EmailFacultyModal({term,versionId,close}:{term:string;versionId:string;close:()=>void}){
  const faculty=useData<Row[]>('faculty',!!term);
  const mail=useData<Row>('profile/mail');
  const active=(faculty.data||[]).filter(f=>f.status==='Active');
  const [selected,setSelected]=useState<string[]|null>(null);
  const [subject,setSubject]=useState('');
  const [message,setMessage]=useState('');
  const [busy,setBusy]=useState(false);
  const [res,setRes]=useState<Row|null>(null);
  const [err,setErr]=useState('');

  const withEmail=active.filter(f=>f.email);
  const chosen=selected??withEmail.map(f=>f.faculty_id);
  const configured=Boolean(mail.data?.has_password||mail.data?.env_configured);

  function toggle(fid:string){
    setSelected(chosen.includes(fid)?chosen.filter(x=>x!==fid):[...chosen,fid]);
  }

  async function send(){
    setBusy(true);setErr('');setRes(null);
    try{
      const out=await api('exports/email-faculty','POST',{
        version_id:versionId,
        faculty_ids:chosen,
        subject:subject.trim()||undefined,
        message:message.trim()||undefined,
      });
      setRes(out);
    }catch(e){setErr(String(e))}finally{setBusy(false)}
  }

  return <Modal title="Email Faculty Timetable PDFs" close={close}>
    {!configured&&<div className="notice">Sender email is not configured yet. <Link to="/profile" onClick={close}>Set your sender email &amp; App Password in Profile</Link>.</div>}
    {mail.data?.sender_email&&<p className="muted" style={{margin:'.5rem 0'}}>Sending from: <strong>{mail.data.sender_name} &lt;{mail.data.sender_email}&gt;</strong> (<Link to="/profile" onClick={close}>Change</Link>)</p>}
    <div style={{margin:'1rem 0'}}>
      <div className="inline wrap" style={{justifyContent:'space-between',marginBottom:'.5rem'}}>
        <strong style={{fontSize:'.9rem'}}>Select faculty ({chosen.length} selected)</strong>
        <div className="inline">
          <button type="button" onClick={()=>setSelected(withEmail.map(f=>f.faculty_id))}>Select all with email</button>
          <button type="button" onClick={()=>setSelected([])}>Clear</button>
        </div>
      </div>
      <div className="chip-grid">
        {active.map(f=>{
          const has=Boolean(f.email);
          const on=chosen.includes(f.faculty_id);
          return <button type="button" key={f.faculty_id} disabled={!has} className={'chip'+(on?' on':'')} onClick={()=>toggle(f.faculty_id)} title={f.email||'No email on faculty record'}>
            {on?'✓ ':''}{f.faculty_name} {has?`(${f.email})`:'(no email)'}
          </button>;
        })}
      </div>
    </div>
    <div className="field-grid">
      <label className="span-2">Email subject (optional)<input placeholder="Auto-filled from semester if left blank" value={subject} onChange={e=>setSubject(e.target.value)}/></label>
      <label className="span-2">Email message (optional, supports {'{name}'})<input placeholder="Dear {name}, Please find attached your official Faculty Timetable..." value={message} onChange={e=>setMessage(e.target.value)}/></label>
    </div>
    <Notice text={err}/>
    {res&&<div className="notice">
      <strong><CheckCircle2 size={15}/> {res.sent} of {res.total} emails sent.</strong>
      {res.results?.some((r:Row)=>r.status!=='sent')&&<div>{res.results.filter((r:Row)=>r.status!=='sent').map((r:Row)=><div key={r.faculty_id}><AlertTriangle size={13}/> {r.faculty_name}: {r.error||r.status}</div>)}</div>}
    </div>}
    <div className="inline">
      <button className="primary" disabled={busy||!chosen.length||!configured} onClick={send}><Send size={15}/> {busy?'Sending PDFs…':`Send ${chosen.length} timetable PDF(s)`}</button>
    </div>
  </Modal>;
}
