const $=s=>document.querySelector(s);const $$=s=>document.querySelectorAll(s);let state={summary:null};
const esc=v=>String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'}[m]));
function toast(msg){const t=$('#toast');t.textContent=msg;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),2800)}
async function api(url,opts={}){const r=await fetch(url,opts);const d=await r.json();if(!r.ok){const detail=(d.file_errors||[]).map(x=>`${x.file}: ${x.error}`).join(' | ');throw new Error([d.error||'Request failed',detail].filter(Boolean).join(' — '))}return d}
function tag(text,kind=''){return `<span class="tag ${kind}">${esc(text)}</span>`}
function renderMetrics(s){const x=s.summary||{};const cards=[['Records',x.records_before||0,'Input records'],['Quality',`${x.quality_after??'—'}%`,'Verified post-healing'],['Issues',x.issues||0,'Detected by rules'],['ML anomalies',x.anomalies||0,'Isolation Forest'],['Healed',x.healed||0,'Automatic repairs'],['Loaded',x.loaded||0,'Warehouse records']];$('#metricCards').innerHTML=cards.map(c=>`<div class="metric"><div class="label">${c[0]}</div><strong>${esc(c[1])}</strong><small>${c[2]}</small></div>`).join('')}
function renderStages(stages){const vals=Object.values(stages||{});$('#stageList').innerHTML=vals.length?vals.map(v=>`<div class="stage ${v.status==='COMPLETED'?'done':''} ${v.status==='FAILED'?'fail':''}"><div class="stage-dot"></div><div class="stage-main"><b>${esc(v.name)}</b><small>${esc(v.message)}</small></div><div class="stage-status">${esc(v.status)}</div></div>`).join(''):`<div class="stage"><div class="stage-dot"></div><div class="stage-main"><b>Awaiting pipeline run</b><small>Run the sample dataset or upload a CSV.</small></div></div>`}
function renderDashboard(data){state.summary=data;if(!data.has_run){renderMetrics({summary:{}});renderStages({});$('#runBadge').textContent='NO RUN';$('#qBefore').textContent='—';$('#qAfter').textContent='—';$('#qualityBar').style.width='0%';return}const x=data.summary;renderMetrics(data);renderStages(data.stages);$('#runBadge').textContent=data.status;$('#qBefore').textContent=`${x.quality_before}%`;$('#qAfter').textContent=`${x.quality_after}%`;$('#qualityBar').style.width=`${x.quality_after}%`;$('#qualityNote').textContent=x.remaining_errors===0?`Verification passed. ${x.loaded} cleaned record(s) are available in the warehouse.`:`Verification left ${x.remaining_errors} error(s) for review.`}
function renderPipeline(stages){const vals=Object.values(stages||{});$('#pipelineBoard').innerHTML=(vals.length?vals:[{name:'Data Ingestion',status:'PENDING',message:'No run yet.'}]).map((v,i)=>`<div class="pipeline-card ${v.status==='COMPLETED'?'done':''}"><div class="num">STAGE ${String(i+1).padStart(2,'0')} · ${esc(v.status)}</div><h3>${esc(v.name)}</h3><p>${esc(v.message)}</p></div>`).join('')}
async function loadTables(){const [issues,heal,anom,ware,runs]=await Promise.all([api('/api/issues'),api('/api/healing'),api('/api/anomalies'),api('/api/warehouse'),api('/api/runs')]);$('#issuesTable').innerHTML=issues.length?issues.map(x=>`<tr><td>${tag(x.issue_type,x.status==='RESOLVED'?'ok':'warn')}</td><td>${esc(x.column_name||'—')}</td><td>${tag(x.severity,x.severity==='HIGH'||x.severity==='CRITICAL'?'bad':'warn')}</td><td>${esc(x.message)}</td><td>${tag(x.status,x.status==='RESOLVED'?'ok':'warn')}</td></tr>`).join(''):`<tr><td colspan="5">No quality findings yet.</td></tr>`;$('#anomaliesTable').innerHTML=anom.length?anom.map(x=>`<tr><td>${x.row_index}</td><td class="mono">${Number(x.score).toFixed(4)}</td><td>${tag(x.decision,x.decision==='REVIEW'?'warn':'bad')}</td><td class="record mono">${esc(JSON.stringify(x.record))}</td></tr>`).join(''):`<tr><td colspan="4">No ML anomalies recorded.</td></tr>`;$('#healingTable').innerHTML=heal.length?heal.map(x=>`<tr><td>${tag(x.issue_type,x.status==='HEALED'||x.status==='PROPOSED'?'ok':'warn')}</td><td>${esc(x.column_name||'—')}</td><td>${esc(x.action)}</td><td>${tag(x.status,x.status==='HEALED'?'ok':'warn')}</td><td>${x.confidence==null?'—':Math.round(x.confidence*100)+'%'}</td></tr>`).join(''):`<tr><td colspan="5">No healing actions recorded.</td></tr>`;const healed=heal.filter(x=>x.status==='HEALED'||x.status==='PROPOSED').length, flagged=heal.filter(x=>x.status==='FLAGGED').length;$('#healingCards').innerHTML=[['Repairs (incl. awaiting approval)',healed],['Flagged',flagged],['Audit records',heal.length]].map(x=>`<div class="metric"><div class="label">${x[0]}</div><strong>${x[1]}</strong><small>Latest recorded actions</small></div>`).join('');$('#warehouseTable').innerHTML=ware.length?ware.map(x=>`<tr><td>${x.id}</td><td>#${x.run_id}</td><td class="mono">${x.record_hash.slice(0,18)}…</td><td class="record mono">${esc(JSON.stringify(x.record))}</td><td>${tag(x.status,'ok')}</td></tr>`).join(''):`<tr><td colspan="5">Warehouse is empty.</td></tr>`;$('#runsTable').innerHTML=runs.length?runs.map(x=>`<tr><td>#${x.id}</td><td>${esc(x.file_name)}</td><td>${tag(x.status,x.status==='COMPLETED'?'ok':'bad')}</td><td>${x.records_before} → ${x.records_after}</td><td>${x.quality_before}% → ${x.quality_after}%</td><td>${x.healed}</td><td>${esc(x.started_at)}</td><td>${x.status==='COMPLETED'?`<button class="ghost" onclick="rollbackRun(${x.id})">Rollback</button>`:'—'}</td></tr>`).join(''):`<tr><td colspan="7">No pipeline runs yet.</td></tr>`}
async function refresh(){try{const [h,s]=await Promise.all([api('/api/health'),api('/api/summary')]);$('#health').textContent=h.status==='healthy'?'Services healthy':'Service warning';renderDashboard(s);renderPipeline(s.stages);await loadTables()}catch(e){$('#health').textContent='Service unavailable';toast(e.message)}}
async function runPipeline(file){
 const fd=new FormData();if(file)fd.append('file',file);else fd.append('file','data/sample_sales.csv');
 ['#sampleBtn','#sampleBtn2','#confirmUploadBtn'].forEach(id=>{const el=$(id);if(el)el.disabled=true});
 toast('Pipeline is running…');
 try{const result=await api('/api/run',{method:'POST',body:fd});toast('Pipeline completed. Review the proposal before warehouse loading.');await refresh();return result}
 catch(e){toast('Pipeline failed: '+e.message);throw e}
 finally{['#sampleBtn','#sampleBtn2','#confirmUploadBtn'].forEach(id=>{const el=$(id);if(el)el.disabled=false})}
}
function csvShape(text){
 const rows=[];let row=[],field='',quoted=false;
 for(let i=0;i<text.length;i++){const ch=text[i];if(ch==='"'){if(quoted&&text[i+1]==='"'){field+='"';i++}else quoted=!quoted}
 else if(ch===','&&!quoted){row.push(field);field=''}
 else if((ch==='\n'||ch==='\r')&&!quoted){if(ch==='\r'&&text[i+1]==='\n')i++;row.push(field);if(row.some(v=>v.trim()!==''))rows.push(row);row=[];field=''}else field+=ch;}
 row.push(field);if(row.some(v=>v.trim()!==''))rows.push(row);
 return {columns:rows.length?rows[0].length:0,records:Math.max(0,rows.length-1)};
}
function closeUploadDialog(){ $('#uploadModal').hidden=true;$('#fileInput').value=''; }
function showUploadDialog(file){
 const modal=$('#uploadModal');$('#uploadedFileName').textContent=file.name;
 $('#uploadedFileSize').textContent=file.size<1024?`${file.size} bytes`:`${(file.size/1024).toFixed(1)} KB`;
 $('#uploadedFileRows').textContent='Reading…';$('#uploadedFileColumns').textContent='Reading…';
 $('#uploadRunProgress').hidden=true;$('#confirmUploadBtn').disabled=false;$('#cancelUploadBtn').disabled=false;modal.hidden=false;
 const reader=new FileReader();reader.onload=()=>{const shape=csvShape(String(reader.result||''));$('#uploadedFileRows').textContent=shape.records.toLocaleString();$('#uploadedFileColumns').textContent=shape.columns.toLocaleString()};
 reader.onerror=()=>{$('#uploadedFileRows').textContent='Unavailable';$('#uploadedFileColumns').textContent='Unavailable'};reader.readAsText(file);
 $('#confirmUploadBtn').onclick=async()=>{
  $('#confirmUploadBtn').disabled=true;$('#cancelUploadBtn').disabled=true;$('#uploadRunProgress').hidden=false;
  try{await runPipeline(file);modal.hidden=true;$('#fileInput').value='';toast('CSV processed. Check Approval & Preview before loading to the warehouse.')}
  catch(e){$('#uploadRunProgress').hidden=true;$('#confirmUploadBtn').disabled=false;$('#cancelUploadBtn').disabled=false}
 };
 $('#cancelUploadBtn').onclick=closeUploadDialog;
}
$$('.nav-item').forEach(b=>b.onclick=()=>{$$('.nav-item').forEach(x=>x.classList.remove('active'));b.classList.add('active');$$('.page').forEach(p=>p.classList.remove('active-page'));$('#'+b.dataset.page).classList.add('active-page');$('#page-title').textContent=b.textContent.trim();});
$('#sampleBtn').onclick=()=>runPipeline().catch(()=>{});$('#sampleBtn2').onclick=()=>runPipeline().catch(()=>{});
$('#fileInput').onchange=e=>{const file=e.target.files[0];if(!file)return;if(!file.name.toLowerCase().endsWith('.csv')){toast('Please select a .csv file.');e.target.value='';return}if(file.size===0){toast('The selected CSV file is empty.');e.target.value='';return}showUploadDialog(file)};
$('#resetBtn').onclick=async()=>{if(confirm('Reset all local demo data?')){await api('/api/reset',{method:'POST'});toast('Demo data reset.');refresh()}};refresh().catch(e=>toast(e.message));

// Approval-first workflow: proposed changes are isolated until explicitly approved.
async function renderApproval(){
  const [pending,summary]=await Promise.all([api('/api/pending'),api('/api/summary')]);
  $('#pendingRuns').innerHTML=pending.length?pending.map(r=>`<div class="panel" style="padding:18px;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;gap:14px"><div><b>Run #${r.id} · ${esc(r.file_name)}</b><p>${r.records_before} input rows · quality ${r.quality_before}% → ${r.quality_after}%</p></div><div style="display:flex;gap:8px"><button class="primary" onclick="approveRun(${r.id})">Approve & load</button><button class="ghost" onclick="rejectRun(${r.id})">Reject</button></div></div>`).join(''):'<div class="panel" style="padding:18px;color:var(--muted)">No proposals waiting for approval. Run a dataset to create a proposal.</div>';
  const x=summary.summary||{};
  const table=(rows)=>rows&&rows.length?`<tr>${Object.keys(rows[0]).map(k=>`<th>${esc(k)}</th>`).join('')}</tr>`+rows.map(r=>`<tr>${Object.values(r).map(v=>`<td>${esc(v===null?'NULL':typeof v==='object'?JSON.stringify(v):v)}</td>`).join('')}</tr>`).join(''):'<tr><td>No preview available.</td></tr>';
  $('#beforePreview').innerHTML=table(x.preview_before);$('#afterPreview').innerHTML=table(x.preview_after);$('#schemaDrift').textContent=JSON.stringify(x.schema_drift||{},null,2);
}
async function approveRun(id){if(!confirm(`Approve repairs for run #${id} and load the records into the warehouse?`))return;try{await api(`/api/runs/${id}/approve`,{method:'POST'});toast('Approved. Records loaded and lineage recorded.');await refresh()}catch(e){toast(e.message)}}
async function rejectRun(id){if(!confirm(`Reject proposal #${id}? No records will be loaded.`))return;try{await api(`/api/runs/${id}/reject`,{method:'POST'});toast('Proposal rejected.');await refresh()}catch(e){toast(e.message)}}
async function renderLineage(){const rows=await api('/api/lineage');$('#lineageTable').innerHTML=rows.length?rows.map(r=>`<tr><td>#${r.run_id}</td><td>${esc(r.source_file)}</td><td>${r.source_row}</td><td class="mono">${esc((r.record_hash||'').slice(0,20))}…</td><td>${esc(r.created_at)}</td><td>${tag(r.run_status==='AWAITING_APPROVAL'?'PENDING APPROVAL':'LOADED',r.run_status==='AWAITING_APPROVAL'?'warn':'ok')}</td></tr>`).join(''):'<tr><td colspan="5">No lineage records yet. Upload a CSV and run the pipeline to create lineage.</td></tr>'}
const originalRefresh=refresh;
refresh=async function(){await originalRefresh();try{await renderApproval();await renderLineage()}catch(e){console.error(e)}};

async function rollbackRun(id){if(!confirm(`Rollback warehouse records loaded by run #${id}?`))return;try{await api(`/api/runs/${id}/rollback`,{method:'POST'});toast('Run rolled back.');await refresh()}catch(e){toast(e.message)}}

async function retryRun(id){try{await api(`/api/runs/${id}/retry`,{method:'POST'});toast('Retry proposal created.');await refresh()}catch(e){toast(e.message)}}

async function renderOperations(){
 const [m,jobs]=await Promise.all([api('/api/metrics'),api('/api/schedules')]);
 $('#opsMetrics').innerHTML=[['Uptime',Math.floor(m.uptime_seconds/3600)+'h '+Math.floor((m.uptime_seconds%3600)/60)+'m'],['Pipeline runs',m.counts.runs],['Warehouse records',m.counts.warehouse],['Audit events',m.counts.audit_log],['Retry attempts',m.counts.retry_attempts],['Scheduler',m.scheduler_alive?'RUNNING':'STOPPED']].map(x=>`<div class="metric"><div class="label">${esc(x[0])}</div><strong>${esc(x[1])}</strong><small>Live service metric</small></div>`).join('');
 $('#scheduleTable').innerHTML=jobs.length?jobs.map(j=>`<tr><td>${esc(j.name)}</td><td>${esc(j.source_path)}</td><td>${j.interval_minutes} min</td><td>${esc(j.next_run)}</td><td>${esc(j.last_run||'—')}</td><td><button class="ghost" onclick="deleteSchedule(${j.id})">Delete</button></td></tr>`).join(''):'<tr><td colspan="6">No schedules configured.</td></tr>';
}
async function deleteSchedule(id){if(!confirm('Delete this scheduled job?'))return;await api(`/api/schedules/${id}/delete`,{method:'POST'});await renderOperations();toast('Schedule deleted')}
$('#createSchedule').onclick=async()=>{try{await api('/api/schedules',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:$('#scheduleName').value,source_path:$('#schedulePath').value,interval_minutes:Number($('#scheduleInterval').value)})});toast('Schedule created. Runs will still require approval.');await renderOperations()}catch(e){toast(e.message)}};
$('#backupBtn').onclick=async()=>{try{const r=await api('/api/backup',{method:'POST'});toast('Backup created: '+r.backup)}catch(e){toast(e.message)}};
const priorNav=Array.from(document.querySelectorAll('.nav-item'));priorNav.forEach(b=>b.addEventListener('click',()=>{if(b.dataset.page==='operations')renderOperations().catch(e=>toast(e.message))}));


// SmartMark AI: OCR extraction, teacher review, and Excel generation.
let marksheetRows=[];
function renderMarksheetRows(){
 const body=$('#marksheetRows');
 if(!marksheetRows.length){body.innerHTML='<tr><td colspan="11">No extracted records. Upload marksheet photographs to begin.</td></tr>';$('#exportMarksheets').disabled=true;return}
 body.innerHTML=marksheetRows.map((r,i)=>`<tr data-index="${i}">
 <td>${esc(r.source_file)}</td>
 ${[['roll_number',r.roll_number],['student_name',r.student_name],['class',r.class],['division',r.division]].map(([k,v])=>`<td><input class="sm-field" data-field="${k}" value="${esc(v??'')}" aria-label="${k}" /></td>`).join('')}
 <td><input class="sm-field subject-json" data-field="subjects" value="${esc(JSON.stringify(r.subjects||{}))}" title="Edit as JSON, e.g. {&quot;Mathematics&quot;:85}" /></td>
 ${[['total',r.total],['percentage',r.percentage],['result',r.result]].map(([k,v])=>`<td><input class="sm-field" data-field="${k}" value="${esc(v??'')}" /></td>`).join('')}
 <td>${Math.round((Number(r.confidence)||0)*100)}%</td><td>${esc((r.warnings||[]).join(' '))}</td></tr>`).join('');
 $('#exportMarksheets').disabled=false;
}
$('#extractMarksheets').onclick=async()=>{
 const files=$('#marksheetFiles').files;
 if(!files.length){toast('Choose one or more marksheet files (PDF, Word or image) first.');return}
 const fd=new FormData();Array.from(files).forEach(f=>fd.append('files',f));
 $('#extractMarksheets').disabled=true;$('#marksheetStatus').textContent='Reading files (text extraction / OCR)…';
 try{const result=await api('/api/marksheets/extract',{method:'POST',body:fd});marksheetRows=result.records||[];
 const seen=new Set();marksheetRows.forEach(r=>{const key=String(r.roll_number||'').trim().toLowerCase();if(key&&seen.has(key))r.warnings=[...(r.warnings||[]),'Duplicate roll number in this upload batch.'];if(key)seen.add(key)});
 renderMarksheetRows();$('#marksheetStatus').textContent=`Batch #${result.batch_id}: ${marksheetRows.length} extracted · ${result.file_errors.length} file errors`;
 if(result.file_errors.length)toast(result.file_errors.map(x=>x.file+': '+x.error).join(' | '));else toast('Extraction complete. Verify all extracted values before export.');
 }catch(e){$('#marksheetStatus').textContent=e.message;toast(e.message)}finally{$('#extractMarksheets').disabled=false}
};
function collectReviewedMarksheetRows(){
 const rows=[];
 document.querySelectorAll('#marksheetRows tr[data-index]').forEach(tr=>{
  const base=marksheetRows[Number(tr.dataset.index)];const row={source_file:base.source_file,confidence:base.confidence};
  tr.querySelectorAll('[data-field]').forEach(input=>{const key=input.dataset.field;let value=input.value.trim();if(key==='subjects'){try{value=JSON.parse(value);if(!value||Array.isArray(value)||typeof value!=='object')throw new Error()}catch{throw new Error(`Invalid subject marks JSON for ${base.source_file}. Use {"Mathematics":85}.`)}}else if(['total','percentage'].includes(key)&&value!==''){const n=Number(value);if(!Number.isFinite(n)||n<0)throw new Error(`Invalid ${key} for ${base.source_file}.`);value=n}row[key]=value});
  if(!row.student_name)throw new Error(`Student name is required for ${base.source_file}.`);
  row.subjects=row.subjects||{};row.total=row.total??'';row.percentage=row.percentage??'';
  const vals=Object.values(row.subjects).map(Number);if(vals.some(v=>!Number.isFinite(v)||v<0))throw new Error(`Subject marks must be non-negative numbers for ${base.source_file}.`);
  const sum=vals.reduce((a,b)=>a+b,0);if(row.total!==''&&vals.length&&Math.abs(Number(row.total)-sum)>0.01)row.review_warning=`Entered total (${row.total}) differs from subject sum (${sum}).`;
  rows.push(row);
 });
 const seen=new Set();rows.forEach(r=>{const key=String(r.roll_number||'').trim().toLowerCase();if(key&&seen.has(key))r.review_warning=[r.review_warning,'Duplicate roll number in export batch.'].filter(Boolean).join(' ');if(key)seen.add(key)});return rows;
}
$('#exportMarksheets').onclick=async()=>{
 try{const records=collectReviewedMarksheetRows();const warnings=records.filter(r=>r.review_warning);if(warnings.length&&!confirm(`${warnings.length} record(s) have review warnings (such as total mismatch or duplicate roll number). Export anyway?`))return;const response=await fetch('/api/marksheets/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({records,class_name:$('#marksheetClassName').value})});
  if(!response.ok){let msg='Excel export failed.';try{msg=(await response.json()).error||msg}catch{}throw new Error(msg)}
  const blob=await response.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=`${($('#marksheetClassName').value||'Student_Results').replace(/[^A-Za-z0-9_-]+/g,'_')}.xlsx`;document.body.appendChild(a);a.click();a.remove();URL.revokeObjectURL(url);toast('Reviewed student data exported to Excel.');
 }catch(e){toast(e.message)}
};

async function renderMarksheetStatus(){try{const s=await api('/api/marksheets/status');const ready=s.python_ocr_package&&s.tesseract_available;$('#marksheetStatus').textContent=ready?`OCR ready · ${s.tesseract_path}`:(s.diagnostic||'OCR setup needed · install Python requirements and Tesseract OCR');$('#marksheetStatus').className='tag '+(ready?'ok':'warn')}catch(e){$('#marksheetStatus').textContent=e.message}}
priorNav.forEach(b=>b.addEventListener('click',()=>{if(b.dataset.page==='marksheets')renderMarksheetStatus()}));
renderMarksheetStatus();


// Always render lineage, approvals and operations when their page is opened and on first load.
document.querySelectorAll('.nav-item').forEach(b=>b.addEventListener('click',()=>{
  const pg=b.dataset.page;
  if(pg==='lineage')renderLineage().catch(e=>toast(e.message));
  if(pg==='approval')renderApproval().catch(e=>toast(e.message));
  if(pg==='operations')renderOperations().catch(e=>toast(e.message));
}));
renderLineage().catch(e=>console.error(e));
renderApproval().catch(e=>console.error(e));
renderOperations().catch(e=>console.error(e));
