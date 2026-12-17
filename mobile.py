"""Local mobile controls shared by all pages. Native form inputs remain the source of truth."""
STYLE="""<style>
.mian-date{display:block;position:relative;min-width:0;width:100%}
.mian-date input[type=date]{width:100%!important;min-width:0;max-width:100%;pointer-events:none}
.mian-date>.calendar-open{position:absolute!important;inset:0;width:100%;height:100%;padding:0!important;margin:0!important;display:block;border:0;background:transparent!important;box-shadow:none!important;cursor:pointer}
dialog.mian-picker{color:#292324;border:1px solid #eee0dc;border-radius:18px;padding:16px;width:min(382px,94vw);max-height:92dvh;box-shadow:0 14px 54px #30150d30;font:15px/1.45 system-ui;background:white}
dialog.mian-picker::backdrop{background:#26171966}
.mian-picker button,.mian-picker select{font:inherit;margin:0;border:0;border-radius:9px;padding:9px 5px;background:#f7efed;color:#852c2c;min-height:42px;width:100%;cursor:pointer}
.mian-picker .monthbar{display:grid;align-items:center;grid-template-columns:38px 1fr 88px 38px;gap:5px;margin-bottom:12px}
.mian-picker select{min-width:0;color:#271d1d;font-size:16px;font-weight:600}
.mian-picker .days{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:2px;text-align:center}
.days small{color:#826e6b;padding:6px 0;font-size:12px}
.mian-picker .days button{background:white;color:#282020;padding:4px;min-height:40px;font-variant-numeric:tabular-nums}
.mian-picker .days button.today{box-shadow:inset 0 0 0 1px #a33d36}
.mian-picker .days button[aria-pressed=true],.mian-picker .days button:hover{background:#932e30;color:white}
.mian-picker button:disabled{opacity:.35;cursor:default}
.mian-picker footer{display:flex;gap:7px;margin-top:12px}
.mian-picker .source{display:flex;align-items:center;text-align:left;gap:14px;padding:13px;margin:8px 0;font-size:16px;font-weight:600}
.source svg{height:23px;width:23px;flex-shrink:0}
button.mian-upload,#wizard button.mian-upload{border:1px solid #c59f98;background:white;color:#912d30;padding:9px 15px;border-radius:9px;margin:6px 8px 6px 0;font-size:15px}
.file-count{display:block;overflow-wrap:anywhere;color:#6f5757}
label.defer-book,#wizard label.defer-book{display:flex;gap:12px;align-items:center;padding:14px 12px;margin:14px 0;border-radius:10px;border:1px solid #e4ceca;background:#fff6f3;color:#832a29;font-size:15px}
.defer-book input{flex:none!important;width:21px!important;height:21px!important;margin:0!important}
#sign-now[disabled]{opacity:.45}
</style>"""
SCRIPT=r"""
;(()=>{
if(!window.HTMLDialogElement||!HTMLDialogElement.prototype.showModal)return;
const tr=s=>window.mianText?window.mianText(s):s;
const mobile=matchMedia('(pointer:coarse), (max-width:760px)');
function node(p,t,cls,text){const e=document.createElement(t);if(cls)e.className=cls;if(text)e.textContent=text;p.append(e);return e}
function button(p,title,handler,cls){const b=node(p,'button',cls,title);b.type='button';b.onclick=handler;return b}
function modal(label){
 const d=node(document.body,'dialog','mian-picker');d.setAttribute('aria-label',tr(label));
 d.addEventListener('close',()=>d.remove(),{once:true});
 d.onclick=e=>{if(e.target===d){const r=d.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)d.close()}};
 return d;
}
function fire(input){
 for(const type of ['input','change'])input.dispatchEvent(new Event(type,{bubbles:true}));
}
const pad=n=>String(n).padStart(2,'0');
const iso=(y,m,d)=>String(y).padStart(4,'0')+'-'+pad(m+1)+'-'+pad(d);
function calendar(input){
 if(input.disabled||input.readOnly)return;
 const d=modal('Select date'),locale=document.documentElement.lang;
 const now=new Date(),today=iso(now.getFullYear(),now.getMonth(),now.getDate());
 const dob=input.name==='dob';
 const start=input.value||input.defaultValue||today;
 let year=Number(start.slice(0,4)),month=Number(start.slice(5,7))-1;
 if(!input.value&&dob)year-=25;
 const y0=Math.min(year,now.getFullYear()-120),y1=Math.max(year,now.getFullYear()+30);
 const bar=node(d,'div','monthbar'),prev=button(bar,'‹',()=>move(-1));
 const ms=node(bar,'select'),ys=node(bar,'select'),next=button(bar,'›',()=>move(1));
 ms.setAttribute('aria-label',tr('Month'));ys.setAttribute('aria-label',tr('Year'));
 const dates=node(d,'div','days');
 for(let m=0;m<12;m++)ms.add(new Option(new Date(2024,m,1).toLocaleString(locale,{month:'long'}),m));
 for(let y=y1;y>=y0;y--)ys.add(new Option(String(y),y));
 ms.onchange=()=>{month=+ms.value;draw()};ys.onchange=()=>{year=+ys.value;draw()};
 function move(diff){month+=diff;if(month<0){month=11;year--}if(month>11){month=0;year++}draw()}
 function choose(value){
  input.value=value;d.close();fire(input);
 }
 function draw(){
  dates.replaceChildren();ms.value=String(month);ys.value=String(year);
  prev.disabled=year===y0&&month===0;next.disabled=year===y1&&month===11;
  for(let i=0;i<7;i++)node(dates,'small','',new Date(2024,8,1+i).toLocaleString(locale,{weekday:'short'}));
  for(let i=0;i<new Date(year,month,1).getDay();i++)node(dates,'span');
  const total=new Date(year,month+1,0).getDate();
  for(let day=1;day<=total;day++){
   const val=iso(year,month,day),b=button(dates,String(day),()=>choose(val),val===today?'today':'');
   b.dataset.day=val;b.setAttribute('aria-label',val);b.setAttribute('aria-pressed',String(val===input.value));
   b.disabled=!!((input.min&&val<input.min)||(input.max&&val>input.max));
  }
 }
 draw();const footer=node(d,'footer');
 if(!dob)button(footer,'Today',()=>choose(today)).disabled=!!((input.min&&today<input.min)||(input.max&&today>input.max));
 if(!input.required)button(footer,'Clear',()=>choose(''));
 button(footer,'Cancel',()=>d.close());d.showModal();
}
function dateFields(){
 if(!mobile.matches)return;
 for(const el of document.querySelectorAll('main input[type=date]:not([readonly])')){
  if(el.closest('.mian-date'))continue;
  const wrap=document.createElement('span');wrap.className='mian-date';el.before(wrap);wrap.append(el);
  const b=button(wrap,'',null,'calendar-open');b.setAttribute('aria-label',tr('Select date'));b.setAttribute('aria-haspopup','dialog');
 }
}
document.addEventListener('click',e=>{
 const b=e.target.closest('.calendar-open');
 if(b){e.preventDefault();calendar(b.parentNode.querySelector('input'))}
});
function sources(input){
 const d=modal('Add File');
 node(d,'b','','Add File');
 const paths=['M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0','M3 4h18v16H3z M3 17l5-6 5 5 3-3 5 5 M15 9h.1','M3 5h7l2 3h9v12H3z'];
 function source(label,idx){
  const b=button(d,label,()=>{
    const upload=document.createElement('input');upload.type='file';
    upload.multiple=idx!==0&&input.multiple;
    upload.accept=idx===2?input.accept:'image/jpeg,image/png';
    if(idx===0)upload.setAttribute('capture','environment');
    upload.hidden=true;document.body.append(upload);
    upload.oncancel=()=>upload.remove();
    upload.onchange=()=>{
      if(upload.files.length){
       if(input.multiple&&input.files.length&&window.DataTransfer){
        const transfer=new DataTransfer();for(const f of [...input.files,...upload.files])transfer.items.add(f);
        input.files=transfer.files;
       }else input.files=upload.files;
       fire(input);
      }
      upload.remove();
    };
    d.close();upload.click();
  },'source');
  b.dataset.source=String(idx);
  b.insertAdjacentHTML('afterbegin','<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="'+paths[idx]+'"/></svg>');
 }
 source('Take Photo',0);source('Photo Library',1);source('Browse Files',2);
 button(d,'Cancel',()=>d.close());d.showModal()
}
function uploads(){
 for(const input of document.querySelectorAll('input[data-add-file]')){
  if(input.dataset.ready)continue;
  input.dataset.ready='yes';
  const b=button(input.parentNode,'Add File',()=>sources(input),'mian-upload');input.before(b);
  input.hidden=true;input.required=false;
  if(input.form?.id!=='wizard'){
   const count=node(input.parentNode,'small','file-count');
   const reset=button(input.parentNode,'Clear',()=>{input.value='';fire(input)},'mian-upload');
   reset.hidden=true;
   input.addEventListener('change',()=>{reset.hidden=!input.files.length;count.textContent=input.files.length?tr('Selected files')+' · '+input.files.length:''});
   input.form.addEventListener('submit',e=>{if(!input.files.length){e.preventDefault();count.textContent=tr('Choose a file first.')}});
  }
 }
}
dateFields();uploads();
mobile.addEventListener?.('change',dateFields);
new MutationObserver(changes=>{if(changes.some(c=>[...c.addedNodes].some(n=>n.nodeType===1&&(n.matches('input[type=date]')||n.querySelector('input[type=date]')))))dateFields()}).observe(document.querySelector('main'),{subtree:true,childList:true});
})();
"""
