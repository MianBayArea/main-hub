"""Read-only summary for the current employee. Never return answers or attachments."""
import json
from urllib.parse import urlencode
from certificates import registry
from workflow import STANDARD_CERTS, PRIVATE_DOCS, normalize, route

def summary(c,u,decode):
    name=u["name"]
    w=c.execute("""select w.data,v.config,i.store,i.dept,i.role from wizard_done z
        join wizard w using(token) join wizard_version_map m using(token)
        join wizard_versions v on v.id=m.version join original_assignment i on i.user=z.user
        where z.user=?""",(name,)).fetchone()
    info=c.execute("select data from intake where user=?",(name,)).fetchone()
    personal=json.loads(info[0]) if info else {}
    answers=decode(w["data"]) if w else personal
    cfg=route(normalize(w["config"]),w,answers) if w else []
    documents={d['name']:d for s in cfg if s['kind']!='deposit' or answers.get('direct_deposit')=='yes' for d in s['docs']}
    if not w:
        documents={k:dict(required=k in ('I-9','W-4'),certificate=k in STANDARD_CERTS) for k in ('I-9','W-4',*STANDARD_CERTS,*PRIVATE_DOCS)}
    submissions={r[0]:r[1] for r in c.execute("select kind,status from submissions where user=? order by id",(name,))}
    certs=registry(c,u,name)
    for _,k in certs:documents.setdefault(k,dict(certificate=True))
    private={r[0] for r in c.execute('select kind from private_docs where user=?',(name,))}
    for k in private:documents.setdefault(k,{})
    tasks=[]
    def add(title,label,mode,link):
        tasks.append(dict(title=title,label=label,mode=mode,link=link))
    book=c.execute("select d.lang,d.id from submissions s join documents d on d.id=s.document where s.user=? and s.kind='Handbook' order by s.id desc limit 1",(name,)).fetchone()
    later=c.execute("select lang from handbook_later where user=? and signed is null",(name,)).fetchone()
    lang=book[0] if book else later[0] if later else 'en'
    new=c.execute("select id,lang from documents where kind='Handbook' order by (lang=?) desc,id desc limit 1",(lang,)).fetchone()
    if new:
        signed=bool(book and book[1]==new[0])
        add('Employee Handbook','Signed' if signed else 'Signature required','done' if signed else 'action','/onboarding?lang='+new[1]+'#handbook')
    if info:add('Employee Information','Completed','done','/onboarding')
    pay=c.execute("select status,choice from deposit_requests where user=? order by id desc limit 1",(name,)).fetchone()
    if pay:
        status=pay[0]
        add('Direct Deposit',status,'review' if status=='Pending Review' else 'action' if status in ('Returned','Rejected') else 'done','/deposit')
    elif answers.get('direct_deposit') in ('yes','no'):
        add('Direct Deposit','Paper check' if answers['direct_deposit']=='no' else 'Submitted','done','/deposit')
    for k,d in documents.items():
        status=submissions.get(k)
        required=d.get('required')
        if d.get('certificate'):
            url='/certificates?'+urlencode(dict(kind=k))
            item=certs.get((name,k))
            if not item or not item['latest']['present']:
                add(k,'Upload' if required else 'If applicable','action' if required else 'optional',url)
            elif status=='Returned':add(k,'Returned','action',url)
            elif item['latest']['state']=='Expired':add(k,'Expired','action',url)
            elif status=='Pending Review':add(k,status,'review',url)
            elif item['latest']['state']=='Due soon':add(k,'Due soon','action',url)
            elif item['latest']['state']=='Date needed':add(k,'Date needed','review',url)
            else:add(k,'Completed','done',url)
        elif k in PRIVATE_DOCS:
            if k in private or status:add(k,'Submitted','done','/other-document')
            else:add(k,'Upload' if required else 'Optional','action' if required else 'optional','/other-document')
        elif status=='Pending Review':add(k,status,'review','/onboarding')
        elif status in ('Returned','Rejected'):add(k,status,'action','/onboarding')
        elif status:add(k,'Completed','done','/onboarding')
        elif required:add(k,'Contact HR','action','/onboarding')
    grouped={mode:[t for t in tasks if t['mode']==mode] for mode in ('action','review','done','optional')}
    total=len(tasks)-len(grouped['optional'])
    submitted=total-len(grouped['action'])
    return dict(groups=grouped,total=total,submitted=submitted,percent=round(submitted*100/total) if total else 0)

CARD="""
<section id="my-progress" aria-labelledby="progress-label">
<div class="progress-head"><h2 id="progress-label">Onboarding Progress</h2><b>{{p.submitted}} / {{p.total}}</b></div>
{% if p.total %}<div class="progress-track" role="progressbar" aria-valuemin="0" aria-valuenow="{{p.submitted}}" aria-valuemax="{{p.total}}"><i style="width:{{p.percent}}%"></i></div>
<div class="progress-stats"><span>Submitted</span><span><b>{{p.groups.review|length}}</b> <span>Pending Review</span></span></div>{% endif %}
{% if not p.groups.action %}<p class="clear-line">✓ <span>No action needed</span></p>{% endif %}
{% for key,caption in [('action','Your next steps'),('review','Waiting for review'),('done','Completed'),('optional','Other items')] %}
{% set group=p.groups[key] %}{% if group %}
{% if key=='action' %}<h3>{{caption}}</h3>{% else %}<details><summary><span>{{caption}}</span> · {{group|length}}</summary>{% endif %}
{% for t in group %}<a class="task-row {{key}} {% if t.title=='Employee Handbook' and key=='action' %}notice{% endif %}" href="{{t.link}}">
<span class="task-icon" aria-hidden="true">{{{'action':'!','done':'✓','review':'…','optional':'+'}[key]}}</span><span>{{t.title}}</span><small>{{t.label}}</small><span aria-hidden="true">›</span></a>{% endfor %}
{% if key!='action' %}</details>{% endif %}{% endif %}{% endfor %}
</section>
"""
