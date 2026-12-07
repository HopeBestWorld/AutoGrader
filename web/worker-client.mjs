/* Worker lifecycle and bounded infrastructure recovery; student errors are results. */
const phaseLabels={loading_runtime:'loading Python',loading_packages:'loading packages',loading_application:'loading the app',preparing_files:'preparing files',running_code:'running submitted code',reviewing_submissions:'reviewing submissions',checking_canvas_links:'checking Canvas-linked Python syntax',exporting_report:'creating the report'};
export const canRetryInterrupted=result=>result?.retryable===false?false:Boolean(result?.retryable)||/^(BROWSER (?:STARTUP |EXECUTION )?TIMEOUT|BROWSER RUNTIME BLOCKED)/.test(result?.status||'');

export async function latestPagesBuild(page,fetchPage=globalThis.fetch) {
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),2000);
 try {
  const response=await fetchPage(page,{cache:'no-store',redirect:'error',signal:controller.signal});
  if(!response.ok)return null;
  const html=await response.text();
  return html.match(/^\s*window\.APP_BUILD\s*=\s*["']([a-f0-9]{16})["']\s*;/m)?.[1]||null;
 }catch{return null;}
 finally{clearTimeout(timeout);}
}

export function prepareWorkerRequest({payload,inputs,studentArchives,bundle}) {
 const request={...payload,bundle,protocol_version:2};
 if(payload.mode==='review')return {...inputs,...request};
 if(payload.mode==='run') {
  const archive=studentArchives?.[payload.student];
  if(archive)Object.assign(request,{submission_archive:archive.archive,submission_sha256:archive.sha256});
  else request.archive=inputs.archive; // Compatibility with older review workers.
 }
 return request;
}

export function splitReviewResult(result) {
 const {_execution_archives,...report}=result;
 return {report,studentArchives:_execution_archives||null};
}

export function normalizeCanvasOrigin(address) {
 if(!address.trim())return '';
 try {
  const url=new URL(address);
  const canvasHost=url.hostname==='canvas.cornell.edu'||url.hostname.endsWith('.instructure.com');
  if(url.protocol==='https:'&&canvasHost&&!url.username&&!url.password&&!url.port)return url.origin;
 }catch{}
 return null;
}

function syntaxRecord({file,status,detail,marimo_line,evidence_profile_digest,checklist_evidence}) {
 const record={file,status,detail};
 if(status==='Parsed successfully'&&Number.isSafeInteger(marimo_line)&&marimo_line>=0)record.marimo_line=marimo_line;
 if(status==='Parsed successfully'&&typeof evidence_profile_digest==='string'&&checklist_evidence&&typeof checklist_evidence==='object'&&!Array.isArray(checklist_evidence)){
  record.evidence_profile_digest=evidence_profile_digest;
  record.checklist_evidence=checklist_evidence;
 }
 return record;
}

export function syntaxReviewPayload(report) {
 return {
  archive_sha256:report.archive_sha256,
  assignment_digest:report.assignment_digest,
  browser_resources:report.browser_resources,
  syntax_only:true,
  linked_python_syntax_checked:true,
  students:report.students.map(row=>({
   student:row.student,
   linked_python_syntax:(row.linked_python_syntax||[]).map(syntaxRecord),
  })),
 };
}

async function readLinkedSource(response,maxBytes) {
 if(Number(response.headers.get('Content-Length'))>maxBytes)return null;
 if(!response.body)return new Uint8Array();
 const reader=response.body.getReader(),chunks=[];
 let length=0;
 try {
  while(true) {
   const {value,done}=await reader.read();
   if(done)break;
   length+=value.byteLength;
   if(length>maxBytes)return null;
   chunks.push(value);
  }
 }finally{reader.releaseLock();}
 const source=new Uint8Array(length);
 let offset=0;
 for(const chunk of chunks){source.set(chunk,offset);offset+=chunk.byteLength;}
 return source;
}

export async function checkBrowserCanvasLinks(links,{
 origin,allowedDownload,parseSource,fetchFile=globalThis.fetch,maxBytes=20*1024**2,
 timeoutMs=8000,batchTimeoutMs=45000,concurrency=4,timers=globalThis,
}) {
 const batch=new AbortController(),results=new Array(links.length);
 const batchTimer=timers.setTimeout(()=>batch.abort(),batchTimeoutMs);
 let next=0;
 async function check(link) {
  const unavailable=detail=>({file:link.file,status:'Unavailable',detail});
  const batchLimit='The browser reached its time limit for checking Canvas links.';
  if(batch.signal.aborted)return unavailable(batchLimit);
  const download=new AbortController();
  const abort=()=>download.abort();
  batch.signal.addEventListener('abort',abort);
  const timer=timers.setTimeout(abort,timeoutMs);
  try {
   if(!allowedDownload(origin,link.url))return unavailable('The Canvas download address is unsupported.');
   const response=await fetchFile(link.url,{
    mode:'cors',credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store',signal:download.signal,
   });
   if(!response.ok)return unavailable(response.status
    ? `Canvas download returned HTTP ${response.status}.`
    : 'The browser could not read the Canvas download.');
   if(!allowedDownload(origin,response.url||link.url))return unavailable('Canvas redirected to an unsupported file host.');
   const source=await readLinkedSource(response,maxBytes);
   if(source===null)return unavailable('The linked Python file exceeds the browser size limit.');
   return syntaxRecord(parseSource(source,link.file,response.headers.get('Content-Type')||''));
  }catch{
   if(batch.signal.aborted)return unavailable(batchLimit);
   if(download.signal.aborted)return unavailable('The Canvas download timed out.');
   return unavailable('The browser could not read the Canvas download. Canvas access or browser cross-origin permissions may be required.');
  }finally {
   timers.clearTimeout(timer);batch.signal.removeEventListener('abort',abort);abort();
  }
 }
 async function checkQueue() {
  while(next<links.length) {
   const index=next++,link=links[index];
   results[index]={student:link.student,...await check(link)};
  }
 }
 try {
  await Promise.all(Array.from({length:Math.min(concurrency,links.length)},checkQueue));
  return results;
 }finally{timers.clearTimeout(batchTimer);}
}

export function planInterruptedRetries(execution) {
 const previous=new Map();
 for(const result of execution)if(result.file&&canRetryInterrupted(result)) {
  if(!previous.has(result.file))previous.set(result.file,[]);
  previous.get(result.file).push(result);
 }
 return {previous,entries:[...previous.keys()],retained:execution.filter(result=>!result.file||!canRetryInterrupted(result))};
}

export async function runWorkerJob({url,payload,onProgress=()=>{},executionTimeoutMs=120000,startupTimeoutMs=180000,automaticRetry=true,retryDelayMs=350,WorkerClass=globalThis.Worker,timers=globalThis,now=()=>performance.now()}) {
 const history=[];
 const attempt=()=>new Promise(resolve=>{
  let worker,timer,done=false,phase='loading_runtime',executionStarted=false,executionAt=null;
  const started=now();
  const cleanup=()=>{
   timers.clearTimeout(timer);
   if(worker){worker.onmessage=null;worker.onerror=null;worker.onmessageerror=null;worker.terminate();}
  };
  const finish=result=>{
   if(done)return;done=true;cleanup();
   if(payload.mode==='run')result.browser_runtime={phase,execution_started:executionStarted,startup_ms:Math.round((executionAt??now())-started),execution_ms:executionAt===null?0:Math.round(now()-executionAt),startup_limit_ms:startupTimeoutMs,execution_limit_ms:executionTimeoutMs};
   resolve(result);
  };
  const interrupted=(kind,detail)=>{
   const timeout=kind.includes('timeout');
   const status=timeout?(executionStarted?'BROWSER EXECUTION TIMEOUT — INCONCLUSIVE':'BROWSER STARTUP TIMEOUT — INCONCLUSIVE'):'BROWSER RUNTIME BLOCKED';
   const reason=timeout?(executionStarted?'Submitted code reached its execution time limit.':'Python or package loading reached the startup time limit.'):`Browser worker stopped while ${phaseLabels[phase]||phase}: ${detail}`;
   finish({file:payload.entry||'',status,failure_kind:kind,runtime_phase:phase,retryable:true,log:reason+'\n'+detail,
    outcome:{answer:timeout?(executionStarted?'Unknown — code time limit':'Unknown — loading time limit'):'Unknown — browser runtime stopped',category:'unknown',inputs:'Not verified',reason,next_step:executionStarted?'Retry interrupted runs. If the limit persists, inspect performance or use native Python.':'Retry interrupted runs; check browser memory and connectivity if startup keeps failing.'}});
  };
  const arm=(limit,kind)=>{timers.clearTimeout(timer);timer=timers.setTimeout(()=>interrupted(kind,`${limit/1000}-second ${executionStarted?'execution':'startup'} deadline.`),limit);};
  arm(startupTimeoutMs,'browser_startup_timeout');
  try {
   worker=new WorkerClass(url);
   worker.onmessage=({data})=>{
    if(!data||typeof data!=='object'){interrupted('browser_message_error','Worker returned an invalid message.');return;}
    if(data.type==='progress') {
     phase=data.phase;
     if(phase==='running_code'&&!executionStarted){executionStarted=true;executionAt=now();arm(executionTimeoutMs,'browser_execution_timeout');}
     onProgress({phase,label:phaseLabels[phase]||phase});return;
    }
    if(data.ok&&data.result&&typeof data.result==='object')finish(data.result);
    else {
     const detail=data.error||'The worker did not return error details.';
     if(data.retryable===false)finish({file:payload.entry||'',status:'BROWSER RUNTIME BLOCKED',failure_kind:data.failure_kind||'browser_job_error',action:data.action,retryable:false,runtime_phase:phase,log:detail,
      outcome:{answer:data.failure_kind==='browser_app_version_unavailable'?'Unknown — app refresh needed':'Unknown — browser job blocked',category:'unknown',inputs:'Not verified',reason:detail,next_step:data.action||'Inspect the reported input error and review the current uploads again.'}});
     else interrupted('browser_worker_error',detail);
    }
   };
   worker.onerror=event=>{
    event.preventDefault?.();
    const parts=[event.message,event.error?.stack,event.filename&&`${event.filename}:${event.lineno||0}:${event.colno||0}`].filter(Boolean);
    interrupted('browser_worker_error',parts.join('\n')||'The browser supplied no further error detail.');
   };
   worker.onmessageerror=()=>interrupted('browser_message_error','The browser could not transfer the worker result.');
   worker.postMessage(payload);
  }catch(error){interrupted('browser_worker_error',error?.stack||String(error));}
 });
 let result=await attempt();
 // Ordinary code errors do not request retry; infrastructure/resource limits may.
 // Execution timeouts require the explicit retry control; a fresh load may retry once.
 if(automaticRetry&&result.retryable&&result.failure_kind!=='browser_execution_timeout') {
  history.push(result);
  onProgress({phase:'retrying',label:'retrying once in a fresh worker'});
  if(retryDelayMs)await new Promise(resolve=>timers.setTimeout(resolve,retryDelayMs));
  result=await attempt();
 }
 if(history.length)result.infrastructure_history=[...(result.infrastructure_history||[]),...history];
 return result;
}
