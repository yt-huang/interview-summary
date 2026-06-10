const $ = (s) => document.querySelector(s);
let token = localStorage.getItem('interview_token') || '';
let currentId = '';
let interviews = [];

function toast(msg){ const t=$('#toast'); t.textContent=msg; t.classList.add('show'); setTimeout(()=>t.classList.remove('show'),2200); }
async function api(method,path,body){
  const res = await fetch(path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:`Bearer ${token}`}:{})},body:body?JSON.stringify(body):undefined});
  const data = await res.json().catch(()=>({ok:false,error:'响应解析失败'}));
  if(!res.ok && !data.error) data.error = res.statusText;
  return data;
}
function today(){ return new Date().toISOString().slice(0,10); }
function showApp(){ $('#loginPanel').classList.add('hidden'); $('#app').classList.remove('hidden'); loadList(); }
function showLogin(){ $('#loginPanel').classList.remove('hidden'); $('#app').classList.add('hidden'); }

async function tryBoot(){ if(!token) return showLogin(); const r=await api('GET','/api/me'); r.ok ? showApp() : showLogin(); }

$('#loginBtn').onclick = async () => {
  const r = await api('POST','/api/auth/login',{username:$('#username').value.trim(),password:$('#password').value});
  if(!r.ok){ $('#authMsg').textContent=r.error||'登录失败'; return; }
  token=r.token; localStorage.setItem('interview_token',token); toast('登录成功'); showApp();
};
$('#registerBtn').onclick = async () => {
  const r = await api('POST','/api/auth/register',{username:$('#username').value.trim(),password:$('#password').value});
  $('#authMsg').textContent = r.ok ? '注册成功，可以登录' : (r.error || '注册失败');
};

function resetForm(){
  currentId=''; $('#interviewId').value=''; $('#formTitle').textContent='新增面试总结';
  ['company','position','round_name','interview_type','jd_text','raw_notes'].forEach(id=>$('#'+id).value='');
  $('#interview_date').value=today(); $('#result_status').value='进行中'; $('#score').textContent='--';
  $('#analysisBox').className='analysis-grid empty'; $('#analysisBox').innerHTML='<p>保存面试记录后点击「分析优化」。这里会生成：匹配度评分、关键词、优势、短板、后续行动和每题优化回答。</p>';
  $('#questionsBox').innerHTML=''; addQuestion('','');
  document.querySelectorAll('.item').forEach(x=>x.classList.remove('active'));
}
$('#newBtn').onclick = resetForm;
$('#addQuestionBtn').onclick = () => addQuestion('','');

function addQuestion(question='',answer='',category='',score=0,opt=''){
  const div=document.createElement('div'); div.className='q-card';
  div.innerHTML=`<div class="q-meta">
    <label>面试问题<input class="q-question" placeholder="例如：Pod Pending 如何排查？" value="${escapeHtml(question)}"></label>
    <label>我的原回答<input class="q-answer" placeholder="先原样记录，不用一开始就完美" value="${escapeHtml(answer)}"></label>
    <label>评分<input class="q-score" type="number" min="0" max="100" value="${score||0}"></label>
    <button type="button" class="small ghost del">删除</button>
  </div>
  <label style="margin-top:10px">优化后回答<textarea class="q-opt" rows="3" placeholder="分析后自动生成，可手动改">${escapeHtml(opt||'')}</textarea></label>
  <input class="q-category" type="hidden" value="${escapeHtml(category||'')}">`;
  div.querySelector('.del').onclick=()=>div.remove(); $('#questionsBox').appendChild(div);
}
function escapeHtml(s){return String(s||'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));}
function collect(){
  return {id:currentId, company:$('#company').value.trim(), position:$('#position').value.trim(), interview_date:$('#interview_date').value,
    round_name:$('#round_name').value.trim(), interview_type:$('#interview_type').value.trim(), result_status:$('#result_status').value,
    jd_text:$('#jd_text').value, raw_notes:$('#raw_notes').value,
    questions:[...document.querySelectorAll('.q-card')].map(q=>({question:q.querySelector('.q-question').value,answer:q.querySelector('.q-answer').value,optimized_answer:q.querySelector('.q-opt').value,category:q.querySelector('.q-category').value,score:Number(q.querySelector('.q-score').value||0)})).filter(q=>q.question.trim()) };
}
$('#interviewForm').onsubmit = async (e)=>{e.preventDefault(); await save();};
async function save(){
  const body=collect(); if(!body.company||!body.position){toast('公司和岗位必填'); return null;}
  const r=await api(currentId?'PUT':'POST', currentId?`/api/interviews/${currentId}`:'/api/interviews', body);
  if(!r.ok){toast(r.error||'保存失败'); return null;} currentId=r.id; $('#interviewId').value=r.id; toast('已保存到 MySQL'); await loadList(); return r.id;
}
$('#analyzeBtn').onclick = async ()=>{
  const id = currentId || await save(); if(!id) return;
  $('#analyzeBtn').textContent='分析中...'; $('#analyzeBtn').disabled=true;
  const r=await api('POST',`/api/interviews/${id}/analyze`,{});
  $('#analyzeBtn').textContent='分析优化'; $('#analyzeBtn').disabled=false;
  if(!r.ok){toast(r.error||'分析失败'); return;} toast('分析完成'); await openInterview(id);
};
async function loadList(){
  const r=await api('GET','/api/interviews'); if(!r.ok){showLogin(); return;}
  interviews=r.items||[]; renderList();
}
function renderList(){
  const total=interviews.length, pass=interviews.filter(x=>x.result_status==='通过').length, avg=Math.round(interviews.reduce((s,x)=>s+(x.overall_score||0),0)/(total||1));
  $('#stats').innerHTML=`<div class="stat"><b>${total}</b><span>面试记录</span></div><div class="stat"><b>${pass}</b><span>已通过</span></div><div class="stat"><b>${avg}</b><span>平均匹配</span></div>`;
  $('#interviewList').innerHTML = interviews.map(x=>`<div class="item ${x.id===currentId?'active':''}" data-id="${x.id}"><b>${escapeHtml(x.company)}</b><span>${escapeHtml(x.position)} · ${escapeHtml(x.round_name||'未标轮次')} · ${escapeHtml(x.result_status||'')}</span><span>${x.interview_date||x.created_at||''} · ${x.overall_score||0}分</span></div>`).join('') || '<p style="color:var(--muted)">暂无记录，先新建一次面试。</p>';
  document.querySelectorAll('.item').forEach(el=>el.onclick=()=>openInterview(el.dataset.id));
}
async function openInterview(id){
  const r=await api('GET',`/api/interviews/${id}`); if(!r.ok||!r.item){toast('读取失败'); return;}
  currentId=id; const it=r.item; $('#interviewId').value=id; $('#formTitle').textContent=`${it.company} · ${it.position}`;
  ['company','position','interview_date','round_name','interview_type','result_status','jd_text','raw_notes'].forEach(k=>{$('#'+k).value=it[k]||''});
  $('#questionsBox').innerHTML=''; (r.questions||[]).forEach(q=>addQuestion(q.question,q.answer,q.category,q.score,q.optimized_answer)); if(!(r.questions||[]).length) addQuestion('','');
  renderAnalysis(it,r.questions||[]); renderList();
}
function renderAnalysis(it,qs){
  $('#score').textContent=it.overall_score||'--';
  const keys = safeJson(it.keywords_json);
  if(!it.optimized_summary && !it.strengths && !it.weaknesses){ $('#analysisBox').className='analysis-grid empty'; $('#analysisBox').innerHTML='<p>还没有分析结果。</p>'; return; }
  $('#analysisBox').className='analysis-grid';
  $('#analysisBox').innerHTML=`<div class="a-card full"><h3>优化总结</h3>${escapeHtml(it.optimized_summary||'')}</div>
    <div class="a-card"><h3>优势</h3>${escapeHtml(it.strengths||'')}</div><div class="a-card"><h3>短板</h3>${escapeHtml(it.weaknesses||'')}</div>
    <div class="a-card full"><h3>关键词</h3><div class="tags">${keys.map(k=>`<span class="tag">${escapeHtml(k)}</span>`).join('')}</div></div>
    <div class="a-card full"><h3>下一步行动</h3>${escapeHtml(it.follow_up_plan||'')}</div>`;
}
function safeJson(v){ try{return typeof v==='string'?JSON.parse(v||'[]'):(v||[])}catch{return[]} }
resetForm(); tryBoot();
