/* Workflow UI: no client-generated actual timestamps, fences, caregiver or schedule assignments. */
(function(){
'use strict';
const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
const WORK_FIELDS=[['work_id','工时编号'],['schedule_id','班次编号'],['dispatch_id','派单编号'],['order_id','订单编号'],['check_in_time','签到时间'],['check_out_time','签退时间'],['check_in_location','签到位置'],['check_out_location','签退位置'],['fence_result','围栏结果'],['review_status','审核状态'],['effective_minutes','有效分钟'],['review_note','审核说明']];
const fmtTime=v=>{if(!v)return '—';const formatted=window.M3Schedules?.displayTime(v);return formatted&&formatted!=='未提供'?formatted:v;};
function openWorkDetail(d){
  const dlg=document.getElementById('workDetail');if(!dlg)return;
  const body=document.getElementById('workDetailBody');body.replaceChildren();
  for(const [key,label]of WORK_FIELDS){
    let v=d[key]??'—';
    if((key==='check_in_time'||key==='check_out_time')&&v!=='—')v=fmtTime(v);
    body.append(node('dt',label),node('dd',String(v)));
  }
  const prog=document.getElementById('workProgress');prog.replaceChildren();
  const reviewDone=d.review_status==='通过';
  const reviewRejected=d.review_status==='驳回'||d.review_status==='不通过';
  const reviewLabel=reviewDone?'审核·已通过':(reviewRejected?'审核·已驳回':'审核中');
  const steps=[['签到',!!d.check_in_time],['签退',!!d.check_out_time],['围栏',d.fence_result==='通过'],[reviewLabel,reviewDone]];
  const bar=node('div');bar.className='progress-steps';
  steps.forEach(([label,done],i)=>{const s=node('span',label);if(done)s.className='done';if(i===steps.length-1)s.className+=' current';bar.append(s);});
  prog.append(bar);
  if(typeof dlg.showModal==='function')dlg.showModal();else dlg.setAttribute('open','');
}
const button=(text,fn)=>{const b=node('button',text);b.className='btn btn-soft';b.type='button';b.onclick=fn;return b;};
window.addEventListener('m3-ready',({detail:{api,identity}})=>{
const flow=api.mode==='mock'?M3WorkMock.create():api;
const root=document.getElementById('m3-work-content');root.replaceChildren();
let active=true, busy=false, workPage=1;
const allowed=action=>api.mode==='mock'||identity.permissions?.includes(action);
const status=node('p');status.setAttribute('role','status');root.append(status);
const dispatch=node('input');dispatch.type='number';dispatch.min='1';dispatch.placeholder='真实派单编号';dispatch.setAttribute('aria-label','派单编号');
const location=node('input');location.placeholder='位置必填：WGS84 纬度,经度，最长200码元';location.setAttribute('aria-label','位置');
root.append(dispatch,location);
const records=node('div'); records.className='table-wrap';
async function action(fn){if(!active||busy)return;busy=true;root.querySelectorAll('button').forEach(b=>b.disabled=true);status.textContent='处理中…';try{await fn();if(active)status.textContent='';}catch(e){status.textContent=`${e.status||e.code||''} ${e.message||'请求失败'} ${e.details?JSON.stringify(e.details):''}`;}finally{busy=false;if(active)root.querySelectorAll('button').forEach(b=>b.disabled=b.dataset.denied==='true');}}
for(const [label,kind,permission]of [['签到','check-in','work:checkin'],['签退','check-out','work:checkout']]){const b=button(label,()=>action(async()=>{if(!Number.isInteger(Number(dispatch.value))||Number(dispatch.value)<1)throw Error('请选择有效派单编号');await flow.check(Number(dispatch.value),kind,M3API.locationValue(location.value));await load();}));b.dataset.denied=String(!allowed(permission));b.disabled=!allowed(permission);root.append(b);}
async function load(){const result=await flow.list('work',{page:workPage,page_size:20});records.replaceChildren();
const table=node('table'),head=node('tr');['工时/派单','签到','签退','围栏','审核','有效分钟','操作'].forEach(t=>head.append(node('th',t)));table.append(head);
for(const r of result.items){
const tr=node('tr');
tr.append(node('td',`${r.work_id} / ${r.dispatch_id}`),node('td',fmtTime(r.check_in_time)),node('td',r.check_out_time?fmtTime(r.check_out_time):'未签退'));
const fence=node('td');fence.append(node('span',r.fence_result??'—','badge '+(r.fence_result==='通过'?'success':r.fence_result==='不通过'?'danger':'warning')));tr.append(fence);
const reviewCell=node('td');reviewCell.append(node('span',r.review_status??'—','badge '+({通过:'success',待审核:'warning',驳回:'danger',不通过:'danger'}[r.review_status]||'muted')));tr.append(reviewCell);
tr.append(node('td',r.review_status==='通过'?r.effective_minutes:'未认可'));
const td=node('td');
const detail=button('工时详情',()=>action(async()=>{const detail=api.mode==='mock'?r:await flow.detail('work',r.work_id);openWorkDetail(detail);}));detail.className='btn btn-sm';
const review=button('审核',()=>editor(r));review.className='btn btn-sm btn-soft';review.disabled=!allowed('work:review')||r.review_status!=='待审核'||r.can_review===false||!r.check_out_time;review.dataset.denied=String(review.disabled);review.title='仅待审核且已签退可提交；终态订单及M5引用由后端复核并可能返回409';
td.append(detail,review);tr.append(td);table.append(tr);
}records.append(table);const prev=button('上一批工时',()=>action(async()=>{workPage--;await load();})),next=button('下一批工时',()=>action(async()=>{workPage++;await load();}));prev.disabled=workPage<=1;next.disabled=workPage*20>=result.total;prev.dataset.denied=String(prev.disabled);next.dataset.denied=String(next.disabled);records.append(node('p',`共 ${result.total} 条 · 第 ${workPage} 页`),prev,next);}
function editor(r){if(!active||busy)return;const form=node('form'),decision=node('select');decision.append(new Option('通过','true'),new Option('驳回','false'));const minutes=node('input');minutes.type='number';minutes.min='0';minutes.step='1';minutes.placeholder='认可分钟';minutes.setAttribute('aria-label','认可分钟');const note=node('input');note.maxLength=255;note.placeholder='审核说明';note.setAttribute('aria-label','审核说明');const save=node('button','提交审核');save.type='submit';save.className='btn';form.append(decision,minutes,note,save);records.append(form);form.onsubmit=e=>{e.preventDefault();action(async()=>{const approved=decision.value==='true',n=Number(minutes.value);if(approved&&(!minutes.value||!Number.isInteger(n)||n<0||n>2147483647))throw Error('通过须填写非负整数认可分钟');if(approved&&Number.isFinite(Date.parse(r.check_in_time))&&Number.isFinite(Date.parse(r.check_out_time))&&n*60>Date.parse(r.check_out_time)/1000-Date.parse(r.check_in_time)/1000)throw Error('认可分钟不得超过实际服务时长的完整分钟');if(approved&&(r.fence_result!=='通过'||!r.check_in_location||!r.check_out_location)&&!note.value.trim())throw Error('异常认可必须填写说明，保留原围栏结果');await flow.review(r.work_id,{approved,effective_minutes:approved?n:null,note:note.value.trim()||null});await load();});};}
root.append(button('刷新工时',()=>action(load)),records);
action(load);
window.addEventListener('m3-session-expired',()=>{active=false;records.replaceChildren();dispatch.value='';location.value='';root.querySelectorAll('button').forEach(b=>b.disabled=true);status.textContent='会话失效，已清理工时与身份相关数据';},{once:true});
});})();
