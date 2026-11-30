import {mkdir,cp,rm,readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
const d=JSON.parse(await readFile('data/snapshot.json','utf8'));
if(!Array.isArray(d.procurement)||!Array.isArray(d.trade)||!Array.isArray(d.sources))throw Error('Invalid data snapshot');
await rm('dist',{recursive:true,force:true});await mkdir('dist/data',{recursive:true});await cp('web','dist',{recursive:true});await cp('data/snapshot.json','dist/data/snapshot.json');
let commit=process.env.CF_PAGES_COMMIT_SHA||process.env.GITHUB_SHA||'local';if(commit==='local')try{commit=execFileSync('git',['rev-parse','HEAD'],{stdio:['ignore','pipe','ignore']}).toString().trim()}catch{}
const digest=createHash('sha256').update(await readFile('dist/app.js')).update(await readFile('dist/style.css')).update(await readFile('dist/data/snapshot.json')).digest('hex');
await writeFile('dist/health.json',JSON.stringify({version:'0.0.1',commit,sha256:digest,generated_at:d.generated_at,procurement:d.procurement.length,trade:d.trade.length,mode:'public-foundation',live_verified:false},null,2));
console.log('ITC build complete',digest);
