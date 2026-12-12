const $ = id => document.getElementById(id);
let token, items=[], page=0, selected=null, factor=1, delay=0, lastStamp;
let sortedKey=null, direction=1, visibleItems=[], expanded=null;
const collator=new Intl.Collator(undefined,{numeric:true,sensitivity:'base'});
const columnDefs=[
 ['name','Item'],['unit','Unit'],['on','On hand'],['reserved','Reserved'],['pending_issue','Pending Issue'],['free','Free'],
 ['total','Total consumption'],['use_days','Use days'],['frequency','Usage frequency'],
 ['po_count','Open PO'],['open_po_qty','Open PO Qty'],['pr_count','Open PR'],['open_pr_qty','Open PR Qty'],['short','Shortage'],['shortage_qty','Shortage Qty · Day 60'],['next','Confirmed receipt'],['risk','Status']
];
const numericCols=new Set(['on','reserved','pending_issue','free','total','use_days','frequency','open_po_qty','open_pr_qty','shortage_qty']);
const MONTHS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
// Show dates as dd-mmm-yyyy (no time); ISO values stay unchanged for sorting and maths.
const fd=v=>typeof v==='string'?v.replace(/\b(\d{4})-(\d{2})-(\d{2})(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:[+-]\d{2}:\d{2}|Z)?)?/g,(_,y,m,d)=>`${d}-${MONTHS[+m-1]}-${y}`):v;
const esc=v=>String(fd(v)??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num=v=>v==null?'—':new Intl.NumberFormat('en',{maximumFractionDigits:2}).format(v);
const qs=()=>new URLSearchParams({h:$('history').value,n:$('horizon').value,factor,delay});
async function api(url,body){
  const r=await fetch(url,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Local-Token':token},body:JSON.stringify(body)});
  const data=await r.json();
  if(!r.ok) throw Error(data.error||'Request failed');
  return data;
}
function message(e){ $('status').textContent=e.message||e; }
async function queue(){
  const data=await api('/api/items?'+qs());
  items=data.items||[];
  if(lastStamp!==data.stamp)expanded=null;
  lastStamp=data.stamp??null;
  fillStamp(data);
  fillCategories();
  drawQueue();
}
function materialItems(){
  const view = $('material-view').value;
  return view === 'all' ? items : items.filter(item => Boolean(item.non_consumable) === (view === 'non-consumables'));
}
function fillCategories(){
  const previous=$('category').value;
  $('category').replaceChildren(new Option('All',''),...[...new Set(materialItems().map(x=>x.category).filter(Boolean))].sort().map(c=>new Option(c,c)));
  $('category').value=[...$('category').options].some(o=>o.value===previous)?previous:'';
}
function fillStamp(data){
  $('stamp').textContent = data.empty
    ? 'Synthetic demo snapshot unavailable.'
    : 'Synthetic demo data · As of ' + fd(data.stamp);
}
function drawHeaders(){
  $('queue-headers').innerHTML=columnDefs.map(([key,label])=>{
    const active=key===sortedKey;
    if(key==='shortage_qty')label=`Shortage Qty · Day ${$('horizon').value}`;
    return `<th scope="col"${active?` aria-sort="${direction===1?'ascending':'descending'}"`:''}><button data-sort="${key}">${label}<span aria-hidden="true"> ${active?(direction===1?'▲':'▼'):'↕'}</span></button></th>`;
  }).join('');
}
function drawQueue(){
  const text=$('search').value.toLowerCase().trim(),group=$('category').value,risk=$('risk').value;
  const list=materialItems().filter(x=>(!group||group===x.category)&&(!risk||risk===x.risk)&&[x.sku,x.name,x.category].some(v=>v.toLowerCase().includes(text)));
  if(sortedKey)list.sort((a,b)=>{
    const x=a[sortedKey],y=b[sortedKey];
    if(x==null||x==='')return y==null||y===''?0:1;
    if(y==null||y==='')return -1;
    return direction*(typeof x==='number'?x-y:collator.compare(x,y));
  });
  visibleItems=list;
  const perPage=+$('page-size').value, totalPages=Math.max(1,Math.ceil(list.length/perPage));
  page=Math.max(0,Math.min(page,totalPages-1));
  const first=page*perPage,last=Math.min(first+perPage,list.length);
  $('summary').textContent=list.length?`Showing ${num(first+1)}–${num(last)} of ${num(list.length)} items · ${num(list.filter(x=>x.short).length)} projected shortages`:'No matching items.';
  $('export').disabled=!list.length;
  const field=(x,k)=>{
    if(k==='name')return `<button data-id="${x.id}">${x.critical?'★ ':''}${esc(x.name)}</button><br><small>${esc(x.sku)}</small>`;
    if(k==='po_count'||k==='pr_count'){
      const v=x[k],kind=k==='po_count'?'po':'pr';
      return v==null?'Refresh needed':v===0?'0':`<button class="expand-button" data-expand="${kind}" data-item="${x.id}" aria-label="Open ${kind.toUpperCase()} for ${esc(x.name)}" aria-expanded="${expanded?.id===x.id&&expanded?.kind===kind}">${v} ▾</button>`;
    }
    if(numericCols.has(k)){
      const v=k==='frequency'&&x[k]!=null?num(100*x[k])+'%':num(x[k]);
      if(['total','frequency','use_days'].includes(k)){
        const hint=x.days?`${x.observed_from} through ${x.observed_through} · ${x.days} observed days`:'No observed days';
        if(k==='frequency')return `<span title="${esc(hint)}">${v}</span>${x.days<+$('history').value?`<small class="coverage">${x.days?esc(x.observed_from)+' – '+esc(x.observed_through)+' · '+x.days+' days':'No observed days'}</small>`:''}`;
        return `<span title="${esc(hint)}">${v}</span>`;
      }
      return v;
    }
    return esc(x[k]);
  };
  $('queue').innerHTML=list.slice(first,last).map(x=>`<tr>${columnDefs.map(([k])=>`<td class="${numericCols.has(k)?'num':k==='risk'&&x.short?'alert':''}">${field(x,k)}</td>`).join('')}</tr>`+
    (expanded?.id===x.id?`<tr class="purchase-panel"><td colspan="${columnDefs.length}">${expanded.content}</td></tr>`:'')).join('');
  $('page').textContent='of '+totalPages;
  $('page-jump').value=page+1; $('page-jump').max=totalPages; $('page-jump').disabled=!list.length;
  $('previous').disabled=page===0; $('next').disabled=page+1>=totalPages;
}
async function expandPurchase(button){
  const id=+button.dataset.item,kind=button.dataset.expand;
  if(expanded?.id===id&&expanded?.kind===kind){expanded=null;drawQueue();return;}
  const pending={id,kind,content:'<p>Loading purchase records…</p>'};
  expanded=pending;drawQueue();
  try {
    const x=await api('/api/item/'+id+'?'+qs());
    if(expanded!==pending)return;
    const po=x.incoming||[],pr=x.prs||[];
    const status=r=>r.needs_review?'Confirm again':!r.factory?'Factory destination unverified':r.slices.some(([due])=>!due||due<=x.points[0].date)?'Overdue / undated':'Dated Factory receipt';
    const row=values=>'<tr>'+cells(values)+'</tr>';
    if(kind==='po')pending.content='<h3>Confirmed open POs</h3>'+
      table(['PO','Line','PO approval date','Status','Open quantity','Factory eligible','Confirmed quantity','Stock unit'],
        po.map(r=>row([r.po,r.id,r.approved,status(r),num(r.remaining),num(r.factory),num(r.confirmed_qty),x.unit])).join(''));
    else pending.content='<h3>Open purchase records</h3>'+['Purchase requisition','Purchase Request'].map(stage=>{
      const matches=pr.filter(r=>r.stage===stage);
      return '<h4>'+esc(stage)+'</h4>'+(matches.length?table(['Reference','Line','PR approval date','Status','Requested quantity','Remaining quantity','Stock unit'],
        matches.map(r=>row([r.ref,r.line_id,r.approved,r.status,num(r.requested),'—',x.unit])).join('')):'<p>No open records at this stage.</p>');
    }).join('');
  }catch(e){if(expanded===pending)pending.content='<p>'+esc(e.message)+'</p>';}
  if(expanded===pending)drawQueue();
}
async function exportQueue(){
  $('export').disabled=true;
  try{
    const body={ids:visibleItems.map(x=>x.id),stamp:lastStamp,h:+$('history').value,n:+$('horizon').value,
      view:{'Material view':$('material-view').selectedOptions[0].text,Search:$('search').value,Category:$('category').value,Risk:$('risk').value,Sort:sortedKey?columnDefs.find(c=>c[0]===sortedKey)[1]+(direction===1?' ascending':' descending'):'Critical first, then shortage urgency'}};
    const result=await fetch('/api/export',{method:'POST',headers:{'Content-Type':'application/json','X-Local-Token':token},body:JSON.stringify(body)});
    if(!result.ok)throw Error((await result.json()).error);
    const link=document.createElement('a'), url=URL.createObjectURL(await result.blob());
    link.href=url;link.download=result.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1]||'Stock-Outlook-Demo.xlsx';
    document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(e){message(e);}finally{$('export').disabled=!visibleItems.length;}
}
function chart(x,history){
  const data=history?x.history.map(([date,v])=>({date,v})):x.points;
  if(!data.length)return '<p>No observed data.</p>';
  const val=history?data.map(d=>d.v):data.flatMap(d=>[d.confirmed,d.erp,d.before]);
  const lo=Math.min(0,...val), hi=Math.max(1,...val,history?0:x.threshold||0);
  const xp=i=>48+(data.length<2?0:i*(468/(data.length-1)));
  const yp=v=>155-(v-lo)*128/(hi-lo);
  const line=(field,color)=>`<polyline points="${data.map((d,i)=>xp(i)+','+yp(d[field])).join(' ')}" fill="none" stroke="${color}" stroke-width="2"/>`;
  const shapes=history?data.map((d,i)=>`<rect x="${xp(i)-1}" y="${yp(d.v)}" height="${yp(0)-yp(d.v)}" width="${Math.min(10,455/data.length)}" fill="#247f73"><title>${fd(d.date)}: ${num(d.v)}</title></rect>`).join(''):
    line('erp','#5265ac')+line('confirmed','#006c62')+data.map((d,i)=>d.project||d.expected||d.receipts||d.date===x.short?`<circle cx="${xp(i)}" cy="${yp(d.date===x.short?d.before:d.confirmed)}" r="4" fill="${d.date===x.short?'#c23925':d.project?'#9c431e':'#5265ac'}"><title>${fd(d.date)} · before receipt ${num(d.before)} · with ERP ${num(d.expected)} · confirmed receipt ${num(d.receipts)} · project ${num(d.project)}</title></circle>`:'').join('');
  return `<svg viewBox="0 0 550 185" role="img" aria-label="${history?'Daily consumption':'Projected daily free stock'}"><line x1="48" x2="520" y1="${yp(0)}" y2="${yp(0)}" stroke="#769088"/>${!history&&x.threshold!=null?`<line x1="48" x2="520" y1="${yp(x.threshold)}" y2="${yp(x.threshold)}" stroke="#9c431e" stroke-dasharray="5 4"/>`:''}${shapes}<g fill="#38524f" font-size="10"><text x="4" y="28">${num(hi)}</text><text x="4" y="159">${num(lo)}</text><text x="48" y="176">${fd(data[0].date)}</text><text x="520" y="176" text-anchor="end">${fd(data.at(-1).date)}</text></g></svg>`;
}
function table(headers,body){return `<div class="scroll"><table><thead><tr>${headers.map(h=>'<th>'+esc(h)+'</th>').join('')}</tr></thead><tbody>${body}</tbody></table></div>`;}
const cells=values=>values.map(v=>'<td>'+esc(v)+'</td>').join('');
async function detail(){
  if(!selected)return;
  const itemId=selected;
  const x=await api('/api/item/'+itemId+'?'+qs());
  if(x.empty||selected!==itemId)return;
  const s=x.settings;
  const d=$('detail'); d.hidden=false;
  d.innerHTML=`<div class="headline"><div><small>${esc(x.sku)} · ${esc(x.unit)}</small><h2>${esc(x.name)}</h2></div><button id="close">Close</button></div>
  <div class="metrics">${[['On hand',num(x.on)],['Reserved',num(x.reserved)],['Pending Issue',num(x.pending_issue)],['Free',num(x.free)],['Daily use',num(x.rate)],['First zero',x.zero],['First shortage',x.short],['With dated ERP receipts',x.alt],['Buffer / threshold',num(x.buffer)+' / '+num(x.threshold)]].map(([k,v])=>`<div>${k}<strong>${esc(v)}</strong></div>`).join('')}</div>
  <p>${x.use_days} use days across ${x.days} observed days · ${num(x.total)} recorded · ${esc(x.lead_basis)}${x.lead==null?'':' · '+x.lead+' calendar days'}. Same-day demand is applied before receipts.</p>
  <form id="scenario" class="tools"><label>Usage % <input name="factor" required type="number" min="0" max="500" step="1" value="${Math.round(factor*100)}"></label><label>Delay days <input name="delay" required type="number" min="0" max="120" value="${delay}"></label><button>Apply what-if</button><button type="button" id="reset">Reset</button></form>
  <div class="plots"><div class="plot"><h3>Recorded consumption</h3>${chart(x,true)}</div><div class="plot"><h3>Projected free stock</h3>${chart(x,false)}<p class="legend">Teal: confirmed only · Blue: includes dated ERP receipts · Dashed: threshold · Red: shortage before receipt</p></div></div>
  <h3>Stock by location</h3><p>Location balances are shown before pending issue deductions.</p>${table(['Location','On hand','Reserved','After reservations'],x.stock.map(r=>'<tr>'+cells([r.name,num(r.on),num(r.reserved),num(r.on-r.reserved)])+'</tr>').join('')||'<tr><td colspan="4">No ERP stock records for this item.</td></tr>')}
  <h3>Incoming purchase lines</h3>${table(['PO','PO approval date','Open qty','Eligible Factory','Counted confirmed','Status'],x.incoming.map(r=>'<tr>'+cells([r.po,r.approved,num(r.remaining),num(r.factory),num(r.confirmed_qty),r.needs_review?'Confirm again':!r.factory?'Factory destination unverified':r.slices.some(([due])=>!due||due<=x.points[0].date)?'Overdue / undated Factory quantity':'Dated Factory receipt'])+'</tr>').join('')||'<tr><td colspan="6">No open purchase lines.</td></tr>')}
  ${x.incoming.some(r=>r.factory>0)?`<form id="eta" class="tools"><label>PO line <select name="line">${x.incoming.filter(r=>r.factory>0).map(r=>`<option value="${r.id}">${esc(r.po)} · line ${r.id}${r.confirmation?' · '+esc(r.confirmation.date):''}</option>`).join('')}</select></label><label>Confirmed date <input name="date" type="date"></label><label>Quantity <input name="qty" type="number" min="0" step="any"></label><button value="save">Save ETA</button><button value="remove">Clear ETA</button></form>`:''}
  ${(x.retired_etas||[]).map(id=>`<p class="banner">Saved ETA for line ${esc(id)} is no longer linked to an open purchase line. <button data-retired="${esc(id)}">Clear confirmation</button></p>`).join('')}
  <h3>Planner inputs</h3><form id="flags" class="tools"><label><input name="critical" type="checkbox" ${s.critical?'checked':''}> Critical</label><label><input name="project_only" type="checkbox" ${s.project_only?'checked':''}> Project only</label><label>Local minimum <input name="minimum" type="number" min="0" step="any" value="${esc(s.minimum??'')}"></label><button>Save settings</button></form>
  <form id="project" class="tools"><label>Need date <input name="date" required type="date"></label><label>Quantity <input name="qty" required type="number" min="0" step="any"></label><label>Note <input name="note" maxlength="160"></label><label><input name="verified" type="checkbox" required> Incremental and unreserved</label><button>Add project need</button></form>
  ${(s.projects||[]).map(r=>`<p>${esc(r.date)} · ${num(r.qty)} · ${esc(r.note)} <button data-remove="${r.id}">Remove</button></p>`).join('')}
  <details><summary>ERP issue requests for reference (${x.requests.length})</summary>${table(['Request','Date','Open qty','State'],x.requests.map(r=>'<tr>'+cells([r.name,r.date,num(r.qty),r.state])+'</tr>').join(''))}</details>`;
  $('close').onclick=()=>{selected=null;d.hidden=true;$('search').focus();};
  $('scenario').onsubmit=e=>{e.preventDefault();factor=+e.target.elements.factor.value/100;delay=+e.target.elements.delay.value;detail().catch(message);};
  $('reset').onclick=()=>{factor=1;delay=0;detail().catch(message);};
  function bind(id,make){const form=$(id);if(form)form.onsubmit=e=>{e.preventDefault();save(make(new FormData(form),e.submitter));};}
  bind('flags',v=>({action:'flags',critical:v.has('critical'),project_only:v.has('project_only'),minimum:v.get('minimum')===''?null:+v.get('minimum')}));
  bind('eta',(v,b)=>({action:'eta',line:+v.get('line'),date:v.get('date'),qty:+v.get('qty'),remove:b.value==='remove'}));
  bind('project',v=>({action:'project',date:v.get('date'),qty:+v.get('qty'),note:v.get('note'),verified:v.has('verified')}));
  d.querySelectorAll('[data-retired]').forEach(b=>b.onclick=()=>save({action:'eta',line:+b.dataset.retired,remove:true}));
  d.querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>save({action:'project',remove:b.dataset.remove}));
}
async function save(body){try{await api('/api/settings/'+selected,body);await queue();await detail();message('Saved on this PC');}catch(e){message(e);}}
$('queue').onclick=e=>{const exp=e.target.closest('[data-expand]');if(exp){expandPurchase(exp);return;}const b=e.target.closest('[data-id]');if(b){selected=b.dataset.id;factor=1;delay=0;detail().then(()=>$('detail').scrollIntoView({block:'start'})).catch(message);}};
$('material-view').onchange=()=>{
  page=0; expanded=null; selected=null; factor=1; delay=0;
  $('detail').hidden=true;
  fillCategories();
  drawQueue();
};
for(const id of ['search','risk','category'])$(id).addEventListener(id==='search'?'input':'change',()=>{page=0;expanded=null;drawQueue();});
for(const id of ['history','horizon'])$(id).onchange=()=>{page=0;expanded=null;if(id==='horizon')drawHeaders();queue().then(detail).catch(message);};
$('previous').onclick=()=>{page--;drawQueue();};$('next').onclick=()=>{page++;drawQueue();};
$('queue-headers').onclick=e=>{
  const b=e.target.closest('[data-sort]');if(!b)return;
  direction=sortedKey===b.dataset.sort?-direction:1;sortedKey=b.dataset.sort;
  page=0;expanded=null;drawHeaders();drawQueue();
  $('queue-headers').querySelector('[data-sort="'+sortedKey+'"]').focus();
};
$('reset-sort').onclick=()=>{sortedKey=null;direction=1;page=0;drawHeaders();drawQueue();};
$('page-size').onchange=()=>{page=0;drawQueue();};
function jumpPage(){page=(+$('page-jump').value||1)-1;drawQueue();}
$('page-go').onclick=jumpPage;
$('page-jump').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();jumpPage();}};
$('export').onclick=exportQueue;
drawHeaders();
api('/api/status').then(status => {
  token = status.token;
  return queue();
}).catch(message);
