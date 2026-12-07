const {runWorkerJob,prepareWorkerRequest,splitReviewResult,canRetryInterrupted,planInterruptedRetries,
 normalizeCanvasOrigin,syntaxReviewPayload,latestPagesBuild}=await import('./worker-client.mjs?build='+encodeURIComponent(window.APP_BUILD||window.APP_BUNDLE));
const panel=document.getElementById('browser-runner');
panel.innerHTML=`<h2>Check submissions — free browser execution</h2>
<p>Upload a Canvas ZIP and assignment instructions. No AI or account is required. Supported Python code runs in a fresh browser worker. Native packages, Jupyter kernels, interactive notebook features and unknown helper APIs may be unsupported.</p>
<p>Each student’s bundled documents are used first. Mocks fill supported missing inputs. Supplied file references and substitutions are listed separately in the TA report.</p>
<p>Reviewed package/model setup and system SSL calls can use labeled browser adaptations. These test application code; the original native setup remains unverified. A mismatched supplied URL-document alias may retry once with a separate synthetic input, retaining the earlier attempt.</p>
<label>Submissions ZIP <input id="run-zip" type="file" accept=".zip"></label>
<label>Shared course-files ZIP (optional) <input id="run-shared" type="file" accept=".zip"></label>
<label>Student-specific files ZIP (optional) <input id="run-resources" type="file" accept=".zip"></label>
<label>Assignment instructions <input id="run-instructions" type="file" accept=".pdf,.txt,.md,.json"></label>
<label>Fallback checklist <select id="run-preset"><option value="7">Assignment 7</option><option value="8">Assignment 8</option></select></label>
<label><input id="run-mock" type="checkbox" checked>Retry with mocks if a supported input is missing (original inputs unverified)</label>
<label><input id="run-model-mock" type="checkbox" checked>Use the supported model-API test double when needed (synthetic replies, no real AI; model behavior unverified)</label>
<label>Synthetic corpus word target <input id="run-mock-words" type="number" min="100" max="200000" value="30000"> (increase for hard-coded passage indices; does not recreate the original text)</label>
<label>Code execution time limit <input id="run-timeout" type="number" min="15" max="600" value="120"> seconds</label>
<p>Python/package loading has a separate 3-minute deadline. Interrupted startup can retry once automatically.</p>
<p>Only upload code you are authorized to test. Browser workers are isolated from the review app but code can access the network. Mock or browser success does not verify original-data/native behavior or assignment completion.</p>
<button id="run-review">1. Extract parts and review ZIP</button> <button id="run-code" disabled>2. Run detected entrypoints</button> <button id="run-retry" disabled>Retry interrupted runs</button> <button id="run-handoff" disabled>Download TA handoff ZIP</button> <button id="run-download" disabled>Download combined report</button>
<p>The TA handoff ZIP includes an offline readable report and per-part spreadsheets. Use the main Streamlit downloads to include completion decisions you recorded there.</p>
<p id="run-status" role="status" aria-live="polite"></p>
<h3 id="advanced-submission-results-heading" hidden><span class="submission-results-ready">Submission results</span><span class="submission-results-progress">Submission results in progress</span></h3>
<div id="run-results"></div>`;
let report=null, inputs=null, studentArchives=null, activeReview=false, activeExecution=false, importingReport=false, inputVersion=0;
let pendingCanvasFile=null,handlingAction=false,staleBuild=false;
const staleBuildMessage='A newer version of AutoGrader is available. Save any reports you need, then refresh this page before starting browser checks.';
const canvasOriginKey='autograder-canvas-origin';
let canvasOrigin='',canvasSettingMessage='';
try{canvasOrigin=normalizeCanvasOrigin(localStorage.getItem(canvasOriginKey)||'')||'';}catch{}
const canvasSetup=()=>document.querySelector('#root .st-key-browser-canvas-setup');
const canvasOriginInput=()=>canvasSetup()?.querySelector('[data-testid="stTextInput"] input, input[aria-label="Canvas address"]')||
 document.querySelector('#root input[aria-label="Canvas address"]');
function pendingCanvasLinks() {
 return Number(document.querySelector('#root #canvas-links-pending')?.dataset.count)||0;
}
function submissionResultsBusy() {
 return activeReview||activeExecution||importingReport||handlingAction||Boolean(
  canvasOrigin&&pendingCanvasFile&&document.getElementById('run-zip').files[0]===pendingCanvasFile&&pendingCanvasLinks()
 );
}
function syncSubmissionResultsHeading() {
 const busy=submissionResultsBusy();
 document.body.classList.toggle('submission-results-busy',busy);
 document.getElementById('advanced-submission-results-heading').hidden=!report&&!busy;
}
function resumeCanvasReview() {
 if(!pendingCanvasFile)return;
 if(document.getElementById('run-zip').files[0]!==pendingCanvasFile){pendingCanvasFile=null;return;}
 if(!canvasOrigin||activeReview||activeExecution||importingReport||handlingAction||!pendingCanvasLinks())return;
 const button=Array.from(document.querySelectorAll('#root button')).find(item=>item.textContent.trim()==='Review submissions (no code execution)');
 if(!button||button.disabled)return;
 pendingCanvasFile=null;
 button.click();
}
function showSavedCanvasOrigin() {
 const setting=document.querySelector('#root #run-canvas-setting');
 if(!setting)return;
 const pending=pendingCanvasLinks();
 const editing=canvasOriginInput()?.value.trim();
 const saved=canvasOrigin?'Using the saved Canvas address '+canvasOrigin+'.':pending
  ? `Save the Canvas address to check the syntax of ${pending} linked Python ${pending===1?'file':'files'}.`
  : 'Save the address once to check Python files linked from Canvas ZIPs.';
 const message=canvasSettingMessage||(editing&&normalizeCanvasOrigin(editing)!==canvasOrigin
  ? 'Save this change to use it for linked Python syntax checks. '+(canvasOrigin?saved:'')
  : saved);
 if(setting.textContent!==message)setting.textContent=message;
}
showSavedCanvasOrigin();
function saveCanvasOrigin(input) {
 const origin=normalizeCanvasOrigin(input.value);
 canvasSettingMessage='';
 if(!origin){
  if(origin===null||!canvasOrigin)canvasSettingMessage='Enter an HTTPS Canvas course or assignment address.';
  showSavedCanvasOrigin();
  return;
 }
 const changed=origin!==canvasOrigin;
 const busy=activeReview||activeExecution||importingReport||handlingAction;
 if(changed&&!(activeReview&&!canvasOrigin))inputVersion++;
 if((!busy&&pendingCanvasLinks()>0)||(busy&&changed))pendingCanvasFile=document.getElementById('run-zip').files[0]||null;
 canvasOrigin=origin;
 if(input.value!==origin){
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,origin);
  input.dispatchEvent(new Event('input',{bubbles:true}));
 }
 try {
  localStorage.setItem(canvasOriginKey,origin);
  canvasSettingMessage='Saved '+origin+' as the Canvas address.';
 }catch{
  canvasSettingMessage='Using '+origin+' for this tab. Browser storage is unavailable.';
 }
 showSavedCanvasOrigin();
 resumeCanvasReview();
 syncSubmissionResultsHeading();
}
document.addEventListener('input',event=>{
 if(event.target!==canvasOriginInput())return;
 canvasSettingMessage='';
 showSavedCanvasOrigin();
},true);
document.addEventListener('keydown',event=>{
 if(event.key!=='Enter'||event.isComposing||event.target!==canvasOriginInput())return;
 event.preventDefault();event.stopImmediatePropagation();
 saveCanvasOrigin(event.target);
},true);
new MutationObserver(()=>{
 showSavedCanvasOrigin();
 resumeCanvasReview();
 syncSubmissionResultsHeading();
 if(staleBuild)status(staleBuildMessage);
}).observe(document.getElementById('root'),{subtree:true,childList:true,attributes:true,attributeFilter:['data-count']});
const status=message=>{
 const text=staleBuild?staleBuildMessage:message;
 const diagnostics=document.getElementById('run-status');
 if(diagnostics.textContent!==text)diagnostics.textContent=text;
 const live=document.getElementById('submission-run-progress');if(live&&live.textContent!==text)live.textContent=text;
};
async function canStartBrowserChecks() {
 const loaded=window.APP_BUILD;
 if(!loaded)return true;
 const latest=await latestPagesBuild(window.location.pathname);
 if(latest)staleBuild=latest!==loaded;
 if(staleBuild)status(staleBuildMessage);
 return !staleBuild;
}
async function runDiagnosticAction(action) {
 if(activeReview||activeExecution||importingReport||handlingAction)return;
 handlingAction=true;
 syncSubmissionResultsHeading();
 try{if(await canStartBrowserChecks())await action();}
 finally{handlingAction=false;resumeCanvasReview();syncSubmissionResultsHeading();}
}
function waitForReportImport(digest) {
 return new Promise(resolve=>{
  const ready=()=>document.querySelector('#root #browser-report-ready')?.dataset.resultDigest===digest;
  if(ready()){resolve(true);return;}
  const observer=new MutationObserver(()=>{if(ready()){clearTimeout(timer);observer.disconnect();resolve(true);}});
  const timer=setTimeout(()=>{observer.disconnect();resolve(false);},30000);
  observer.observe(document.getElementById('root'),{subtree:true,childList:true,attributes:true});
 });
}
async function importBrowserReport(payload) {
 importingReport=true;
 syncSubmissionResultsHeading();
 try {
  for(const input of document.querySelectorAll('#root input[type=file]')) {
   if(!input.closest('[data-testid="stFileUploader"]')?.textContent.includes('Browser execution results (automatic)'))continue;
   const content=JSON.stringify(payload);
   const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(content))),b=>b.toString(16).padStart(2,'0')).join('');
   const transfer=new DataTransfer();transfer.items.add(new File([content],'browser-results.json',{type:'application/json'}));
   input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));
   return await waitForReportImport(digest);
  }
  return false;
 }finally{importingReport=false;syncSubmissionResultsHeading();}
}
function linkedSyntaxSummary(result) {
 if(result.linked_python_syntax_error)return ' The browser could not check Canvas-linked Python syntax.';
 if(!result.linked_python_syntax_checked){
  const found=result.students.reduce((total,row)=>total+(row.canvas_python_files?.length||0),0);
  return found?` Found ${found} linked Python ${found===1?'file':'files'} awaiting a saved Canvas address.`:'';
 }
 const files=result.students.flatMap(row=>row.linked_python_syntax||[]);
 if(!files.length)return ' No linked Python files were found.';
 const parsed=files.filter(file=>file.status==='Parsed successfully').length;
 const errors=files.filter(file=>file.status==='Syntax error').length;
 return ` Linked Python syntax checks found ${parsed} parsed successfully, ${errors} with syntax errors, and ${files.length-parsed-errors} unavailable.`;
}
async function encoded(file) {
 if(!file)return null;
 const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
 for(let i=0;i<bytes.length;i+=32768)binary+=String.fromCharCode(...bytes.subarray(i,i+32768));
 return btoa(binary);
}
function job(payload) {
 const workerUrl=new URL('./runner-worker.js',import.meta.url);workerUrl.searchParams.set('build',window.APP_BUILD||window.APP_BUNDLE);
 const seconds=Math.min(600,Math.max(15,Number(document.getElementById('run-timeout').value)||120));
 const request=prepareWorkerRequest({payload,inputs,studentArchives,bundle:window.APP_BUNDLE});
 return runWorkerJob({url:workerUrl,payload:request,executionTimeoutMs:seconds*1000,automaticRetry:payload.mode==='run',
  onProgress:progress=>status((payload.mode==='run'?'Running '+payload.student+' / '+payload.entry:payload.mode==='review'?'Review':'Report')+' — '+progress.label+'…')});
}
function updateRetryButton() {
 document.getElementById('run-retry').disabled=activeReview||activeExecution||!report?.students.some(row=>row.execution.some(result=>result.file&&canRetryInterrupted(result)));
}
function plainSummary(row){
 const attempts=row.execution.map(e=>e.outcome||{answer:e.status?.startsWith('NOT RUN')?'Not tested':'Unknown — runtime stopped',category:e.status?.startsWith('NOT RUN')?'not_run':'unknown',inputs:'See run details',reason:e.status||'No result',next_step:'Inspect this run’s log.'});
 if(!row.unmatched && row.scripts.length===0 && attempts.every(a=>a.category==='not_run')){
  return {answer:'No runnable source in ZIP',category:'not_run',inputs:'None',reason:'This submission contains no Python or Jupyter source file.',next_step:'Download the original notebook and its data files from the submission, then review the updated ZIP.'};
 }
 if(!attempts.length)return {answer:'Not tested',category:'not_run',inputs:'None',reason:'No execution attempt yet.',next_step:'Select an entrypoint and run it.'};
 const priority={ran:0,not_run:1,unknown:2,test_error:3};
 const worst=attempts.reduce((a,b)=>priority[a.category]>=priority[b.category]?a:b);
 if(attempts.length===1)return worst;
 const passed=attempts.filter(a=>a.category==='ran').length;
 return {...worst,reason:`${passed}/${attempts.length} attempts finished. `+worst.reason};
}
function render(){
 const root=document.getElementById('run-results');root.replaceChildren();
 for(const student of report.students){
  const row=student;
  row.run_selected ??= !row.unmatched;
  row.browser_entrypoints ??= row.scripts.some(s=>s.marimo)?row.scripts.filter(s=>s.marimo).map(s=>s.file):(row.entrypoints.length===1?row.entrypoints:[]);
  const section=document.createElement('details'),title=document.createElement('summary');
  const found=student.requirements.filter(p=>p.evidence.length&&!p.missing_evidence_types.length).length;
  student.automated_coverage={candidate_parts:found,total_parts:student.requirements.length,completion_verified:false};
  student.run_summary=plainSummary(student);
  title.textContent=student.student+' — '+student.run_summary.answer+' — '+found+'/'+student.requirements.length+' parts with candidate evidence';section.append(title);
  const explanation=document.createElement('p');explanation.textContent='Test inputs: '+student.run_summary.inputs+'. '+student.run_summary.reason+' Next step: '+student.run_summary.next_step;section.append(explanation);
  for(const check of row.linked_python_syntax||[]){
   const item=document.createElement('p');item.textContent=check.file+' · '+check.status+(check.detail?' · '+check.detail:'');section.append(item);
  }
  if(!row.linked_python_syntax?.length&&row.canvas_python_files?.length){
   const item=document.createElement('p');item.textContent='Linked Python files awaiting a syntax check · '+row.canvas_python_files.join(', ');section.append(item);
  }
  const choose=document.createElement('input');choose.type='checkbox';choose.checked=row.run_selected;choose.onchange=()=>row.run_selected=choose.checked;
  const label=document.createElement('label');label.append(choose,document.createTextNode(' Include this student'));section.append(label);
  const entryChoice=document.createElement('select');entryChoice.multiple=true;entryChoice.setAttribute('aria-label','Entrypoints for '+row.student);
  for(const script of row.scripts){const option=document.createElement('option');option.value=script.file;option.textContent=script.file;option.selected=row.browser_entrypoints.includes(script.file);entryChoice.append(option);}
  entryChoice.onchange=()=>row.browser_entrypoints=Array.from(entryChoice.selectedOptions,o=>o.value);section.append(entryChoice);
  const evidencePanel=document.createElement('details');const evidenceTitle=document.createElement('summary');evidenceTitle.textContent='Assignment evidence (separate from execution)';evidencePanel.append(evidenceTitle);
  for(const part of student.requirements){
   const p=document.createElement('p');
   p.textContent=part.title+': '+(part.evidence.length?(part.missing_evidence_types.length?'PARTIAL CANDIDATE EVIDENCE':'CANDIDATE EVIDENCE FOUND'):'NO MATCH FOUND')+' — needs review';evidencePanel.append(p);
   for(const evidence of part.evidence){const pre=document.createElement('pre');pre.textContent=evidence.file+':'+evidence.line+'\n'+evidence.text;evidencePanel.append(pre);}
  }
  section.append(evidencePanel);
  for(const result of student.execution){const details=document.createElement('details');const heading=document.createElement('summary');heading.textContent=(result.file||'(no entrypoint)')+' — technical details and traceback';details.append(heading);const pre=document.createElement('pre');pre.textContent=JSON.stringify(result,null,2);details.append(pre);section.append(details);}
  root.append(section);
 }
 report.execution_counts={ran:0,test_error:0,unknown:0,not_run:0};for(const row of report.students)report.execution_counts[row.run_summary.category]++;updateRetryButton();
}
for(const id of ['run-zip','run-shared','run-resources','run-instructions','run-preset'])document.getElementById(id).addEventListener('change',()=>{inputVersion++;report=null;studentArchives=null;syncSubmissionResultsHeading();updateRetryButton();document.getElementById('run-code').disabled=true;document.getElementById('run-download').disabled=true;document.getElementById('run-handoff').disabled=true;status('Inputs changed. Click Run submissions to check the current files.');});
async function reviewZip(){
 const file=document.getElementById('run-zip').files[0],instructions=document.getElementById('run-instructions').files[0];
 if(!file){status('Choose a submissions ZIP.');return;}
 if(activeReview||activeExecution)return;
 const version=inputVersion,reviewCanvasOrigin=canvasOrigin;activeReview=true;syncSubmissionResultsHeading();updateRetryButton();
 const button=document.getElementById('run-review');button.disabled=true;document.getElementById('run-code').disabled=true;
 try{
  inputs={archive:await encoded(file),shared_archive:await encoded(document.getElementById('run-shared').files[0]),student_resources_archive:await encoded(document.getElementById('run-resources').files[0]),instructions:await encoded(instructions),instructions_name:instructions?.name,preset:document.getElementById('run-preset').value,canvas_origin:reviewCanvasOrigin};
  status('Loading browser Python and extracting assignment parts…');
  const result=await job({mode:'review'});
  if(!result.students)throw Error(result.log||'Review did not complete');
  if(version!==inputVersion){status('Uploads changed; review the current inputs again.');return;}
  const review=splitReviewResult(result);report=review.report;studentArchives=review.studentArchives;render();document.getElementById('run-code').disabled=false;document.getElementById('run-download').disabled=false;document.getElementById('run-handoff').disabled=false;
  status(`Reviewed ${report.students.length} student groups and ${report.assignment.requirements.length} assignment parts. Evidence is a search aid, not a completion verdict.`+linkedSyntaxSummary(report));
 }catch(error){status(String(error));}finally{button.disabled=false;activeReview=false;syncSubmissionResultsHeading();updateRetryButton();}
}
document.getElementById('run-review').onclick=()=>runDiagnosticAction(reviewZip);
async function runCode(retryOnly=false){
 if(!report||activeExecution||activeReview)return;
 const currentReport=report;activeExecution=true;syncSubmissionResultsHeading();updateRetryButton();
 const button=document.getElementById('run-code');button.disabled=true;document.getElementById('run-review').disabled=true;
 document.getElementById('run-handoff').disabled=true;document.getElementById('run-download').disabled=true;
 try{
  const mock=document.getElementById('run-mock').checked;
  for(const row of report.students){
   if(!row.run_selected)continue;
   const plan=retryOnly?planInterruptedRetries(row.execution):null;
   const previous=plan?.previous||new Map();
   if(!retryOnly)row.execution=[];
   if(row.unmatched){row.execution.push({file:'',status:'NOT RUN — UNKNOWN STUDENT GROUP'});continue;}
   const entries=retryOnly?[...previous.keys()]:row.browser_entrypoints;
   if(retryOnly&&!entries.length)continue;
   if(retryOnly)row.execution=plan.retained;
   if(!entries.length)row.execution.push({file:'',status:'NOT RUN — NO UNAMBIGUOUS SUPPORTED ENTRYPOINT'});
   for(const entry of entries){
    status('Running '+row.student+' / '+entry+' in a fresh browser worker…');
    try{
     const result=await job({mode:'run',student:row.student,entry,mock,model_apis:mock&&document.getElementById('run-model-mock').checked,mock_words:Math.min(200000,Math.max(100,Number(document.getElementById('run-mock-words').value)||30000))});
     if(report!==currentReport){status('Uploads changed; stopped the previous batch.');return;}
     if(previous.has(entry)){
      const history=previous.get(entry).flatMap(prior=>{const {infrastructure_history,...record}=prior;return [...(infrastructure_history||[]),record];});
      result.infrastructure_history=[...history,...(result.infrastructure_history||[])].slice(-5);
     }
     row.execution.push(result);
    }catch(error){row.execution.push({file:entry,status:'BROWSER RUNTIME BLOCKED',retryable:true,log:error?.stack||String(error)});}
    render();
    await new Promise(resolve=>setTimeout(resolve,250)); // Allow worker cleanup and UI repaint.
   }
  }
  render();
  status('Browser runs finished. Updating the Streamlit table and TA downloads…');
  const imported=await importBrowserReport(report);
  status(`Browser checks completed. ${currentReport.execution_counts.ran} ran, ${currentReport.execution_counts.test_error} had a test error, ${currentReport.execution_counts.unknown} remain undetermined, ${currentReport.execution_counts.not_run} were not tested. `+(imported?'The Streamlit table and TA downloads are updated.':'Use the downloads in browser diagnostics; the Streamlit import has not been confirmed.')+linkedSyntaxSummary(currentReport));
 }finally{activeExecution=false;button.disabled=false;document.getElementById('run-review').disabled=false;document.getElementById('run-handoff').disabled=!report;document.getElementById('run-download').disabled=!report;updateRetryButton();resumeCanvasReview();syncSubmissionResultsHeading();}
}
document.getElementById('run-code').onclick=()=>runDiagnosticAction(()=>runCode(false));
document.getElementById('run-retry').onclick=()=>runDiagnosticAction(()=>runCode(true));
document.getElementById('run-handoff').onclick=async()=>{
 const button=document.getElementById('run-handoff');button.disabled=true;
 try{
  const result=await job({mode:'export',report});
  const bytes=Uint8Array.from(atob(result.archive),c=>c.charCodeAt(0));
  const url=URL.createObjectURL(new Blob([bytes],{type:'application/zip'}));
  const a=document.createElement('a');a.href=url;a.download='TA-handoff.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  status('TA handoff downloaded. Open TA-report.html from the ZIP, or share the ZIP with another TA. Evidence matches still need review.');
 }catch(error){status('Could not create TA handoff: '+String(error));}finally{button.disabled=false;}
};
document.getElementById('run-download').onclick=()=>{
 const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
 const a=document.createElement('a');a.href=url;a.download='browser-submission-report.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};

// Share the user's existing uploads with the execution panel instead of requiring
// a second ZIP upload. Only user file-selection events inside Stlite are observed.
function mirrorUpload(target, files) {
 const transfer=new DataTransfer();
 for(const file of files) transfer.items.add(file);
 const input=document.getElementById(target);input.files=transfer.files;
 input.dispatchEvent(new Event('change',{bubbles:true}));
}
function copyReviewChecklist() {
 for(const textarea of document.querySelectorAll('#root textarea')) {
  const field=textarea.closest('[data-testid="stTextArea"]');
  if(field?.textContent.includes('Checklist JSON')) {
   try {
    const profile=JSON.parse(textarea.value);
    if(profile.title && Array.isArray(profile.requirements)) {
     mirrorUpload('run-instructions',[new File([JSON.stringify(profile)],'review-checklist.json',{type:'application/json'})]);
     return;
    }
   } catch(error) { /* The editable checklist is temporarily incomplete. */ }
  }
 }
}
function matchingReviewInputs(current,previous) {
 return current&&previous&&current.archive_sha256===previous.archive_sha256&&
  current.assignment_digest===previous.assignment_digest&&
  JSON.stringify(current.browser_resources)===JSON.stringify(previous.browser_resources||{shared_zip_sha256:null,student_resources_sha256:null});
}
document.addEventListener('change',event=>{
 const input=event.target;
 if(!(input instanceof HTMLInputElement)||input.type!=='file')return;
 const uploader=input.closest('#root [data-testid="stFileUploader"]');
 if(!uploader)return;
 const label=uploader.textContent;
 if(label.includes('Canvas submissions ZIP')) {
  mirrorUpload('run-zip',input.files);copyReviewChecklist();
  status(canvasOrigin
   ? 'ZIP ready. Review submissions to check bundled and linked Python syntax.'
   : 'ZIP ready. Review submissions to find linked Python files.');
 } else if(label.includes('Assignment PDF, text checklist')) {
  mirrorUpload('run-instructions',input.files);
 } else if(label.includes('Shared course-files ZIP')) {
  mirrorUpload('run-shared',input.files);
 } else if(label.includes('Student-specific files ZIP')) {
  mirrorUpload('run-resources',input.files);
 }
},true);

document.addEventListener('click',async event=>{
 const button=event.target.closest('button');
 if(!button||!button.closest('#root'))return;
 const label=button.textContent.trim();
 if(label==='Save Canvas address') {
  const setup=canvasSetup(),input=canvasOriginInput();
  if(input&&(!setup||setup.contains(button))){
   event.preventDefault();event.stopImmediatePropagation();
   saveCanvasOrigin(input);
   return;
  }
 }
 const uploader=button.closest('[data-testid="stFileUploader"]')||button.closest('[data-testid="stElementContainer"]');
 if(uploader&&event.target.closest('[data-testid="stFileUploaderDeleteBtn"]')) {
  const text=uploader.textContent;
  if(text.includes('Shared course-files ZIP'))mirrorUpload('run-shared',[]);
  if(text.includes('Student-specific files ZIP'))mirrorUpload('run-resources',[]);
  if(text.includes('Canvas submissions ZIP'))mirrorUpload('run-zip',[]);
 }
 if(submissionResultsBusy()&&button.closest('[data-testid="stDownloadButton"]')){
  event.preventDefault();event.stopImmediatePropagation();
  status('The report is still updating. Download it after the browser checks finish.');
  return;
 }
 const reviewingOnly=label==='Review submissions (no code execution)';
 if(!reviewingOnly&&!['Run submissions','Retry interrupted runs'].includes(label))return;
 if(activeReview||activeExecution||importingReport||handlingAction){event.preventDefault();event.stopImmediatePropagation();return;}
 handlingAction=true;
 syncSubmissionResultsHeading();
 try {
  if(!await canStartBrowserChecks())return;
  if(label==='Retry interrupted runs') {
   if(!report||!studentArchives) {
    let previous=null;
    for(const input of document.querySelectorAll('#root input[type=file]')) {
     if(input.closest('[data-testid="stFileUploader"]')?.textContent.includes('Browser execution results (automatic)')&&input.files[0]) {
      try{previous=JSON.parse(await input.files[0].text());}catch(error){status('Cannot read prior browser results.');return;}
     }
    }
    if(!previous){status('Run submissions first to prepare the execution files.');return;}
    copyReviewChecklist();await reviewZip();
    if(!matchingReviewInputs(report,previous)){status('Previous results belong to different inputs or supporting files. Run the current submissions again.');return;}
    const prior=new Map(previous.students.map(row=>[row.student,row]));
    for(const row of report.students)row.execution=prior.get(row.student)?.execution||[];
   }
   await runCode(true);return;
  }
  const previousReport=report;
  copyReviewChecklist();document.getElementById('run-mock').checked=true;
  const details=document.getElementById('browser-runner-details');if(details&&!reviewingOnly)details.open=false;
  await reviewZip();
  if(reviewingOnly) {
   if(!report?.canvas_python_inventory_checked)return;
   if(matchingReviewInputs(report,previousReport)){
    const prior=new Map(previousReport.students.map(row=>[row.student,row]));
    for(const row of report.students){
     const earlier=prior.get(row.student);
     if(earlier){row.execution=earlier.execution;row.run_selected=earlier.run_selected;row.browser_entrypoints=earlier.browser_entrypoints;}
    }
    render();
   }
   const reviewed=report,payload=syntaxReviewPayload(reviewed);
   payload.canvas_python_inventory_checked=true;
   payload.linked_python_syntax_checked=Boolean(reviewed.linked_python_syntax_checked);
   for(const [index,row] of payload.students.entries())row.canvas_python_files=reviewed.students[index].canvas_python_files||[];
   status('Updating the review table and TA downloads…'+linkedSyntaxSummary(reviewed));
   const imported=await importBrowserReport(payload);
   if(report===reviewed)status((imported?'The review table and TA downloads are updated.':'Use the downloads in browser diagnostics; the Streamlit import has not been confirmed.')+linkedSyntaxSummary(reviewed));
   return;
  }
  if(report&&!document.getElementById('run-code').disabled)await runCode(false);
 }finally{handlingAction=false;resumeCanvasReview();syncSubmissionResultsHeading();}
},true);
