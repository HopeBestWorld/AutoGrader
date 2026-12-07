import test from 'node:test';
import assert from 'node:assert/strict';
import {runWorkerJob,prepareWorkerRequest,splitReviewResult,canRetryInterrupted,planInterruptedRetries,latestPagesBuild,
 normalizeCanvasOrigin,checkBrowserCanvasLinks,syntaxReviewPayload} from '../web/worker-client.mjs';

function harness(){
 let time=0,sequence=0;const tasks=new Map(),workers=[];
 const timers={setTimeout(fn,ms){const id=++sequence;tasks.set(id,{at:time+ms,fn});return id;},clearTimeout(id){tasks.delete(id);}};
 const advance=ms=>{const end=time+ms;while(true){const next=[...tasks].filter(([,t])=>t.at<=end).sort((a,b)=>a[1].at-b[1].at)[0];if(!next)break;time=next[1].at;tasks.delete(next[0]);next[1].fn();}time=end;};
 class FakeWorker{
  constructor(url){this.url=url;this.terminated=false;workers.push(this);}
  postMessage(payload){this.payload=payload;}
  terminate(){this.terminated=true;}
  progress(phase){this.onmessage({data:{type:'progress',phase}});}
  result(result){this.onmessage({data:{ok:true,result}});}
 }
 const run=options=>runWorkerJob({url:'worker.js',payload:{mode:'run',entry:'main.py'},WorkerClass:FakeWorker,timers,now:()=>time,startupTimeoutMs:1000,executionTimeoutMs:100,automaticRetry:false,retryDelayMs:0,...options});
 return {workers,tasks,advance,run};
}

test('loading and execution have separate clocks and workers always close',async()=>{
 const h=harness();const promise=h.run();const worker=h.workers[0];
 worker.progress('loading_packages');h.advance(900);
 assert.equal(worker.terminated,false);
 worker.progress('running_code');h.advance(90);
 worker.result({file:'main.py',status:'BROWSER RUN SUCCEEDED'});
 const result=await promise;
 assert.equal(result.browser_runtime.startup_ms,900);
 assert.equal(result.browser_runtime.execution_ms,90);
 assert.equal(worker.terminated,true);assert.equal(worker.onmessage,null);assert.equal(h.tasks.size,0);
});

test('startup timeout identifies that submitted code never started',async()=>{
 const h=harness();const promise=h.run();h.advance(1000);const result=await promise;
 assert.equal(result.failure_kind,'browser_startup_timeout');
 assert.equal(result.browser_runtime.execution_started,false);
 assert.match(result.outcome.answer,/loading time limit/);assert.equal(h.workers[0].terminated,true);
});

test('execution timeout is inconclusive and does not automatically run code twice',async()=>{
 const h=harness();const promise=h.run({automaticRetry:true});h.workers[0].progress('running_code');h.advance(100);
 const result=await promise;assert.equal(result.failure_kind,'browser_execution_timeout');
 assert.equal(h.workers.length,1);assert.equal(result.retryable,true);assert.equal(h.tasks.size,0);
});

test('worker crash retries once, records the original error and releases resources',async()=>{
 const h=harness();const promise=h.run({automaticRetry:true});const first=h.workers[0];first.progress('loading_packages');
 first.onerror({message:'Error',filename:'worker.js',lineno:42,preventDefault(){}});
 await Promise.resolve();await Promise.resolve();
 assert.equal(h.workers.length,2);assert.equal(first.terminated,true);assert.equal(first.onerror,null);
 h.workers[1].progress('running_code');h.workers[1].result({file:'main.py',status:'BROWSER RUN SUCCEEDED'});
 const result=await promise;assert.match(result.infrastructure_history[0].log,/loading packages/);
 assert.match(result.infrastructure_history[0].log,/worker.js:42/);assert.equal(result.status,'BROWSER RUN SUCCEEDED');
 assert.equal(h.tasks.size,0);
});

test('a second infrastructure failure ends the retry without a third worker',async()=>{
 const h=harness();const promise=h.run({automaticRetry:true});h.workers[0].onmessageerror();
 await Promise.resolve();await Promise.resolve();h.workers[1].onmessageerror();
 const result=await promise;assert.equal(h.workers.length,2);assert.equal(result.infrastructure_history.length,1);
 assert.equal(result.failure_kind,'browser_message_error');assert.ok(h.workers.every(w=>w.terminated));
});

test('student exceptions and invalid input do not trigger infrastructure retries',async()=>{
 const h=harness();const promise=h.run({automaticRetry:true});h.workers[0].progress('running_code');
 h.workers[0].result({file:'main.py',status:'MOCK BROWSER EXECUTION ERROR',retryable:false,exception_type:'NameError'});
 const result=await promise;assert.equal(result.exception_type,'NameError');assert.equal(h.workers.length,1);
 const other=harness();const second=other.run({automaticRetry:true});
 other.workers[0].onmessage({data:{ok:false,error:'Unsafe ZIP entry',retryable:false}});
 const invalid=await second;assert.equal(other.workers.length,1);assert.match(invalid.log,/Unsafe ZIP entry/);
 assert.equal(canRetryInterrupted(invalid),false);
});

test('legacy interruptions can retry while dependency and code failures stay separate',()=>{
 assert.equal(canRetryInterrupted({status:'BROWSER RUNTIME BLOCKED'}),true);
 assert.equal(canRetryInterrupted({status:'BROWSER TIMEOUT — INCONCLUSIVE'}),true);
 assert.equal(canRetryInterrupted({status:'MOCK BLOCKED / UNSUPPORTED IN BROWSER',retryable:false}),false);
 assert.equal(canRetryInterrupted({status:'MOCK BROWSER EXECUTION ERROR'}),false);
});

test('execution sends only the selected student archive; exports carry no source archives',()=>{
 const inputs={archive:'COHORT',instructions:'ASSIGNMENT',preset:'8',shared_archive:'COURSE',student_resources_archive:'ALL_STUDENT_RESOURCES'};
 const selected={one:{archive:'STUDENT',sha256:'SHA'}};
 const payload=prepareWorkerRequest({payload:{mode:'run',student:'one',entry:'main.py'},inputs,studentArchives:selected,bundle:'app.json'});
 assert.equal(payload.submission_archive,'STUDENT');assert.equal(payload.submission_sha256,'SHA');
 assert.equal(payload.protocol_version,2);
 assert.equal('archive' in payload,false);assert.equal('instructions' in payload,false);
 assert.equal('shared_archive' in payload,false);assert.equal('student_resources_archive' in payload,false);
 const reviewed=prepareWorkerRequest({payload:{mode:'review'},inputs,bundle:'app.json'});
 assert.equal(reviewed.shared_archive,'COURSE');assert.equal(reviewed.student_resources_archive,'ALL_STUDENT_RESOURCES');
 const split=splitReviewResult({students:[{student:'one'}],_execution_archives:selected});
 assert.equal('_execution_archives' in split.report,false);assert.equal(split.studentArchives,selected);
 const exported=prepareWorkerRequest({payload:{mode:'export',report:split.report},inputs,studentArchives:selected,bundle:'app.json'});
 assert.equal('archive' in exported,false);assert.equal('submission_archive' in exported,false);
 assert.equal(JSON.stringify(exported).includes('STUDENT'),false);
});

test('retry planning retains completed and code-error attempts for the same file',()=>{
 const passed={file:'main.py',status:'BROWSER RUN SUCCEEDED'};
 const failed={file:'main.py',status:'BROWSER EXECUTION ERROR',retryable:false};
 const timeout={file:'main.py',status:'BROWSER EXECUTION TIMEOUT',retryable:true};
 const plan=planInterruptedRetries([passed,failed,timeout]);
 assert.deepEqual(plan.retained,[passed,failed]);assert.deepEqual(plan.entries,['main.py']);
 assert.deepEqual(plan.previous.get('main.py'),[timeout]);
});

test('an expired app bundle requests refresh without retrying or failing student code',async()=>{
 const h=harness();const promise=h.run({automaticRetry:true});h.workers[0].progress('loading_application');
 h.workers[0].onmessage({data:{ok:false,error:'Application bundle unavailable (404)',failure_kind:'browser_app_version_unavailable',action:'Save the report and refresh.',retryable:false}});
 const result=await promise;assert.equal(h.workers.length,1);assert.equal(result.outcome.category,'unknown');
 assert.equal(result.failure_kind,'browser_app_version_unavailable');assert.match(result.outcome.next_step,/refresh/);
});

test('Pages build comparison reads the advertised build without reusing cached HTML',async()=>{
 const build=await latestPagesBuild('/AutoGrader/',async(page,options)=>{
  assert.equal(page,'/AutoGrader/');
  assert.equal(options.cache,'no-store');
  assert.equal(options.redirect,'error');
  assert.ok(options.signal instanceof AbortSignal);
  return new Response('<script type="module">\n  window.APP_BUILD="0f74c8787b616066";\n</script>');
 });
 assert.equal(build,'0f74c8787b616066');
 const missing=await latestPagesBuild('/AutoGrader/',async()=>new Response('<html>Legacy page</html>'));
 const unavailable=await latestPagesBuild('/AutoGrader/',async()=>new Response(null,{status:503}));
 const offline=await latestPagesBuild('/AutoGrader/',async()=>{throw Error('network unavailable');});
 assert.deepEqual([missing,unavailable,offline],[null,null,null]);
});

test('Canvas setup stores only the supported HTTPS campus origin',()=>{
 assert.equal(normalizeCanvasOrigin(' https://canvas.cornell.edu/courses/3?verifier=private#section '),'https://canvas.cornell.edu');
 assert.equal(normalizeCanvasOrigin('https://school.instructure.com:443/a'),'https://school.instructure.com');
 for(const input of ['https://canvas.cornell.edu.evil.test','http://canvas.cornell.edu','https://x@y.instructure.com','https://a.instructure.com:8443']) {
  assert.equal(normalizeCanvasOrigin(input),null);
 }
 assert.equal(normalizeCanvasOrigin(''),'');
});

test('Canvas browser checks limit responses and retain only sanitized syntax outcomes',async()=>{
 const origin='https://canvas.cornell.edu';
 const links=['pass','cors','large','redirect','403'].map(file=>({
  student:'test_1',file:file+'.py',url:`${origin}/${file}?verifier=private`,
 }));
 const parsed=[];
 const outcomes=await checkBrowserCanvasLinks(links,{
  origin,allowedDownload:(expected,target)=>target.startsWith(expected+'/'),maxBytes:6,
  fetchFile:async(url,options)=>{
   assert.ok(url.startsWith(origin+'/'));
   assert.equal(options.mode,'cors');assert.equal(options.credentials,'omit');
   assert.equal(options.referrerPolicy,'no-referrer');
   const name=new URL(url).pathname;
   if(name==='/cors')throw new Error('not visible in report '+url);
   if(name==='/403')return new Response(null,{status:403});
   if(name==='/large')return new Response('too many bytes');
   const response=new Response('p = 1',{headers:{'Content-Type':'text/plain'}});
   if(name==='/redirect')Object.defineProperty(response,'url',{value:'https://example.invalid/file?private'});
   return response;
  },
  parseSource(source,file,mime){
   parsed.push([file,new TextDecoder().decode(source),mime]);
   return {file,status:'Parsed successfully',detail:'',marimo_line:0,source,url:'private'};
  },
 });
 assert.deepEqual(parsed,[['pass.py','p = 1','text/plain']]);
 assert.equal(outcomes[0].marimo_line,0);
 assert.deepEqual(outcomes.map(result=>result.status),['Parsed successfully','Unavailable','Unavailable','Unavailable','Unavailable']);
 assert.match(outcomes[1].detail,/cross-origin/);
 assert.match(outcomes[2].detail,/size limit/);
 assert.match(outcomes[3].detail,/unsupported file host/);
 assert.match(outcomes[4].detail,/HTTP 403/);
 assert.doesNotMatch(JSON.stringify(outcomes),/verifier|private|p = 1|source":/);
});

test('Canvas batch timeout stops starting queued downloads',async()=>{
 const links=Array.from({length:4},(_,i)=>({student:'test_1',file:`${i}.py`,url:`https://canvas.cornell.edu/${i}`}));
 let started=0;
 const outcomes=await checkBrowserCanvasLinks(links,{
  origin:'https://canvas.cornell.edu',allowedDownload:()=>true,parseSource:()=>assert.fail('No response should parse'),
  timeoutMs:1000,batchTimeoutMs:10,concurrency:2,
  fetchFile:(url,{signal})=>new Promise((resolve,reject)=>{
   started++;
   signal.addEventListener('abort',()=>reject(Error('aborted '+url)),{once:true});
  }),
 });
 assert.equal(started,2);
 assert.ok(outcomes.every(result=>result.status==='Unavailable'&&result.detail.includes('time limit')));
});

test('syntax-only upload leaves source, verifiers and execution records out',()=>{
 const checklist_evidence={topic:[{file:'paper.py',line:4,kind:'code',text:'fit(x)',matched_terms:['fit']}]};
 const report={archive_sha256:'archive',assignment_digest:'checklist',browser_resources:{},students:[{
  student:'test_1',execution:[{log:'prior'}],requirements:[{}],
  linked_python_syntax:[{file:'paper.py',status:'Parsed successfully',detail:'',marimo_line:2,
   evidence_profile_digest:'checklist',checklist_evidence,url:'verifier',source:'raw'},
   {file:'legacy.py',status:'Syntax error',detail:'Line 1'}],
 }]};
 const payload=syntaxReviewPayload(report);
 assert.equal(payload.syntax_only,true);
 assert.equal(payload.linked_python_syntax_checked,true);
 assert.deepEqual(payload.students,[{student:'test_1',linked_python_syntax:[
  {file:'paper.py',status:'Parsed successfully',detail:'',marimo_line:2,evidence_profile_digest:'checklist',checklist_evidence},
  {file:'legacy.py',status:'Syntax error',detail:'Line 1'},
 ]}]);
 assert.doesNotMatch(JSON.stringify(payload),/source":|verifier|prior|execution/);
});
