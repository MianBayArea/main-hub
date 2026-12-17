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
function syncDate(input){
 const b=input.nextElementSibling;
 if(!b?.matches('.calendar-open'))return;
 b.textContent=input.value?new Date(input.value+'T12:00:00').toLocaleDateString(document.documentElement.lang,{year:'numeric',month:'short',day:'numeric'}):'Select date';
 b.classList.toggle('empty',!input.value);
 b.setAttribute('aria-label',tr('Select date')+' '+(input.value||''));
}
document.addEventListener('change',e=>{if(e.target.matches('.mian-date input[type=date]'))syncDate(e.target)});
document.addEventListener('mian-language',()=>document.querySelectorAll('.mian-date input[type=date]').forEach(syncDate));
function dateFields(){
 if(!mobile.matches)return;
 for(const el of document.querySelectorAll('main input[type=date]:not([readonly])')){
  if(el.closest('.mian-date'))continue;
  const wrap=document.createElement('span');wrap.className='mian-date';el.before(wrap);wrap.append(el);
  const b=button(wrap,'',null,'calendar-open');b.setAttribute('aria-label',tr('Select date'));b.setAttribute('aria-haspopup','dialog');el.tabIndex=-1;syncDate(el);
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

STYLE+="""
<style>
#my-progress{padding:18px;margin:0 0 14px;border-radius:15px;border:1px solid #eadcd8;background:white;box-shadow:0 4px 12px #59272106}
.progress-head,.progress-stats{display:flex;align-items:center;justify-content:space-between;gap:10px}
#my-progress h2{margin:0;font-size:19px;line-height:1.25;color:#281b1a}
.progress-head>b{font-size:17px;color:#902f30;white-space:nowrap;font-variant-numeric:tabular-nums}
.progress-track{margin:14px 0 6px;height:8px;background:#f1e8e5;border-radius:12px;overflow:hidden}.progress-track i{display:block;height:100%;background:#942f30;border-radius:12px}
.progress-stats{font-size:12px;color:#715c58}.clear-line{color:#206750;font-weight:600;margin:12px 0}
#my-progress h3{font-size:14px;margin:16px 0 6px}#my-progress summary{padding:12px 0;cursor:pointer;font-weight:600;font-size:14px}
#my-progress details{border-top:1px solid #eee6e4}#my-progress details:last-child summary{padding-bottom:4px}
main .task-row,#my-progress .task-row{display:grid;grid-template-columns:24px minmax(0,1fr) auto 10px;gap:9px;align-items:center;padding:11px 8px;font-size:14px;font-weight:600;color:#302423;border-radius:9px;margin:0 0 6px;line-height:1.35;text-decoration:none}
#my-progress .action{background:#fff2ee;color:#882c2b}.task-row small{font-weight:500;color:inherit;font-size:12px;max-width:120px;text-align:right}
.task-icon{display:grid;place-content:center;border-radius:50%;background:#eee;color:#555;width:23px;height:23px}.action .task-icon{background:#942f30;color:white}.done .task-icon{color:#165b47;background:#e2f5ec}.review .task-icon{background:#fff0ce;color:#825500}
.team-progress .review-item{display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap;border-top:1px solid #efe8e6;padding:10px 0;font-size:14px}
.review-item span{border-radius:7px;background:#f4efed;padding:4px 7px;font-size:12px}.review-item span[data-state="Completed"]{background:#e5f5ec;color:#195a3e}.review-item span[data-state="Pending Review"]{background:#fff1cf;color:#795015}
.review-item a{border:1px solid #e0cbc7;padding:7px 9px;border-radius:7px}
#menu-button{display:none}
.secret-line{position:relative;display:flex;align-items:center;min-width:0}
#wizard .secret-line input{margin:0!important;padding-right:78px!important}
#wizard .secret-line button{position:absolute;right:3px;top:50%;transform:translateY(-50%);padding:7px 8px;min-height:36px;margin:0;background:white;color:#942f30;font-size:13px}
.account-block{border-top:1px solid #eadeda;margin-top:16px;padding-top:4px}
.account-block label{display:block;margin:11px 0 4px}
.account-block small{color:#736866;font-size:13px}
@media(max-width:760px),(pointer:coarse){
body{ -webkit-text-size-adjust:100%}
body.public .shell,body.employee .shell{padding:8px!important}
body.public .shell main,body.employee .shell main{padding:8px 5px calc(90px + env(safe-area-inset-bottom))!important}
body main input:not([type=radio]):not([type=checkbox]):not([type=hidden]):not([type=file]),body main textarea,body main select,body #wizard .grid input,body #wizard .secret-line input{
 box-sizing:border-box!important;min-width:0!important;max-width:100%!important;width:100%;font-size:16px!important;min-height:46px!important;scroll-margin:70px 0 110px}
body #wizard input:not([type=checkbox]):not([type=file]):not([type=radio]),body #wizard select{height:46px!important;padding:9px 11px;margin:4px 0 5px}
body main input[type=time],body main input[type=date],body main input[type=month]{-webkit-appearance:none;appearance:none;display:block;height:46px!important;text-align:left;line-height:24px}
body main input::-webkit-date-and-time-value{text-align:left;margin:0;min-height:22px}
body main .mian-date{width:100%;min-width:0;max-width:100%;height:46px;margin:4px 0 7px;display:block;box-sizing:border-box}
body main .mian-date input[type=date],body #wizard .mian-date input[type=date]{position:absolute!important;inset:0;margin:0!important;opacity:0;pointer-events:none;padding:0!important;max-height:46px;box-sizing:border-box}
body main .mian-date>.calendar-open,body #wizard .mian-date>.calendar-open{display:flex;align-items:center;justify-content:space-between;background:white!important;color:#251f1e!important;border:1px solid #d8d4d2!important;border-radius:9px;box-sizing:border-box!important;min-width:0;max-width:100%;font:400 16px/1.3 system-ui;padding:0 11px!important;text-align:left}
.mian-date>.calendar-open:after{content:'';width:15px;height:15px;border:1.5px solid #8d4d46;border-radius:4px;background:linear-gradient(transparent 3px,#8d4d46 3px 4px, transparent 4px)}
body #wizard .secret-line input{padding-right:80px!important;margin:0!important}
body main .mian-date>.calendar-open.empty{color:#78726f!important}
.mian-date:focus-within{outline:2px solid #a33d36;outline-offset:2px;border-radius:9px}
body main fieldset,body main .shift,body main .grid>*,body main .upload-row,body main .bank-grid>*,body main label,body main form{min-width:0;min-inline-size:0;max-width:100%;box-sizing:border-box}
body #wizard .grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 12px}
body #wizard .grid .long-field{grid-column:1/-1}
body #wizard section{padding:14px;margin:10px 0}body #wizard .upload-row{padding:12px;margin:0 0 12px}
body #wizard .upload-row h2{margin:0 0 9px}body #wizard label{font-size:14px}body #wizard .upload-row small{display:block;margin-bottom:6px}
body main .shift{grid-template-columns:minmax(0,1fr);gap:1px}
body main .shift label{display:block;margin-top:4px}
body main h1{font-size:22px;line-height:1.25;margin:10px 0 12px}
body main .nav-actions button{min-height:46px;margin:0}
body.editing .bottomnav{display:none!important}
body.editing:after{display:block;content:'';height:var(--typing-space,45vh);pointer-events:none}
body #my-progress{padding:14px}
body #my-progress .task-row{grid-template-columns:23px minmax(0,1fr) 12px;gap:3px 9px}
#my-progress .task-row small{grid-column:2;grid-row:2;text-align:left;max-width:none}
#my-progress .task-row .task-icon,#my-progress .task-row>span:last-child{grid-row:1/3}
#my-progress .task-row>span:last-child{grid-column:3}
}
@media(max-width:760px){
body .shell nav#account-menu{display:none!important}body .shell nav#account-menu.open{display:block!important}#menu-button{display:inline-flex;align-items:center;gap:6px;border:0;border-radius:8px;padding:9px 12px;margin:0;background:#f5ebe8;color:#862c2b}
body:not(.public) header{display:flex!important;justify-content:space-between}
body:not(.public) header>span{font-size:13px;line-height:1.25}
body:not(.public) header b{font-size:14px}
}
@media(max-width:520px){
body #wizard .grid{grid-template-columns:minmax(0,1fr)!important}
body #wizard .grid>div>label{display:block;margin:0}
body #wizard .bank-grid{grid-template-columns:minmax(0,1fr)}
}
@media(max-width:380px){body:not(.public) header b{font-size:12px}body:not(.public) header{padding:9px!important}}
</style>"""

SCRIPT+=r"""
;(()=>{
 const viewport=window.visualViewport;
 const active=()=>document.activeElement;
 const editing=e=>e&&e.matches('main textarea,main input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=date]):not([type=time]):not([type=file]):not([readonly])');
 let timers=[],frame=0;
 function reveal(){
  const el=active();
  if(!editing(el)||!matchMedia('(max-width:760px),(pointer:coarse)').matches)return;
  const height=viewport?.height||innerHeight;
  const top=viewport?.offsetTop||0;
  const room=Math.max(0,innerHeight-height);
  document.body.style.setProperty('--typing-space',Math.max(room+100,innerHeight*.46)+'px');
  document.body.classList.add('editing');
  const r=el.getBoundingClientRect(),threshold=Math.min(50,height*.2);
  const bottom=top+height-Math.min(72,height*.22);
  if(r.top<top+threshold||r.bottom>bottom){
    const y=top+Math.max(12,Math.min(height*.32,(height-r.height)/2));
    window.scrollBy({top:r.top-y,behavior:'instant'});
  }
 }
 function queue(){
   cancelAnimationFrame(frame);frame=requestAnimationFrame(reveal);
 }
 document.addEventListener('focusin',e=>{
   timers.forEach(clearTimeout);timers=[];
   if(!editing(e.target))return
   queue();timers=[120,340,650].map(t=>setTimeout(queue,t));
 });
 document.addEventListener('focusout',()=>setTimeout(()=>{if(!editing(active()))document.body.classList.remove('editing')},380));
 viewport?.addEventListener('resize',queue);
 window.addEventListener('resize',queue);
 window.addEventListener('orientationchange',()=>setTimeout(queue,350));
 document.querySelectorAll('.secret-line button').forEach(b=>{
   const el=b.previousElementSibling;
   b.onpointerdown=e=>e.preventDefault();
   b.onclick=()=>{const shown=el.type==='password';el.type=shown?'text':'password';b.textContent=shown?'Hide':'Show';b.setAttribute('aria-pressed',String(shown));queue()};
 });
 const first=document.querySelector('#wizard input[name=password]'),second=document.querySelector('#wizard input[name=confirm_password]');
 if(first&&second){
   function verify(){
     const mismatch=second.value&&first.value!==second.value;
     second.setCustomValidity(mismatch?window.mianText('Passwords do not match.'):'');
     document.getElementById('password-warning').textContent=mismatch?'Passwords do not match.':'';
   }
   first.oninput=second.oninput=verify;
   first.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();second.focus()}};
   document.addEventListener('mian-language',verify);
 }
 const menu=document.querySelector('#menu-button');
 if(menu)menu.onclick=()=>{const open=document.getElementById('account-menu').classList.toggle('open');menu.setAttribute('aria-expanded',String(open))};
})();
"""
