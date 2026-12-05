import EmbeddedPostgres from 'embedded-postgres';
import {existsSync,readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {randomBytes} from 'node:crypto';
const root=fileURLToPath(new URL('../../',import.meta.url));
const envFile=root+'.env';
if (!existsSync(envFile)) {
  const password=randomBytes(36).toString('hex');
  writeFileSync(envFile,[
    'APP_ENV=development','POSTGRES_USER=acharya','POSTGRES_DB=acharya',
    'POSTGRES_HOST=127.0.0.1','POSTGRES_PORT=55439','POSTGRES_PASSWORD='+password,''
  ].join('\n'),{flag:'wx',mode:0o600});
}
const config=Object.fromEntries(readFileSync(envFile,'utf8').split(/\r?\n/).filter(s=>s.includes('=')).map(s=>[s.slice(0,s.indexOf('=')),s.slice(s.indexOf('=')+1)]));
if(config.POSTGRES_HOST!=='127.0.0.1'||config.APP_ENV!=='development') throw new Error('Local PostgreSQL needs a project development .env with a loopback host.');
const dir=root+'.runtime/postgres';
mkdirSync(root+'.runtime',{recursive:true});
const pg=new EmbeddedPostgres({databaseDir:dir,user:config.POSTGRES_USER,password:config.POSTGRES_PASSWORD,
  port:Number(config.POSTGRES_PORT),persistent:true,authMethod:'scram-sha-256',postgresFlags:['-c','listen_addresses=127.0.0.1']});
if(!existsSync(dir+'/PG_VERSION')) await pg.initialise();
await pg.start();
const client=pg.getPgClient('postgres');
await client.connect();
if(!(await client.query('select 1 from pg_database where datname=$1',[config.POSTGRES_DB])).rowCount){
  if(config.POSTGRES_DB!=='acharya') throw new Error('Unexpected development database name.');
  await pg.createDatabase('acharya');
}
await client.end();
console.log('Project database ready on loopback port '+config.POSTGRES_PORT);
for(const signal of ['SIGINT','SIGTERM']) process.once(signal,async()=>{await pg.stop();process.exit(0);});
