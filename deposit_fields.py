"""Shared fields for enrollment and subsequent payroll changes."""
FIELDS = """
<div class="bank-grid">
<label>Bank Name<input name="bank" value="{{d.get('bank','')}}" required autocomplete="off"></label>
<label>Account Holder Name<input name="holder" value="{{d.get('holder','')}}" required autocomplete="off"></label>
<label class="bank-wide">Account Type<select name="account_type" required>
<option value="">Select account type</option>
{% for opt in ['Checking','Savings'] %}<option value="{{opt}}" {% if d.get('account_type','')|lower in [opt|lower,'saving' if opt=='Savings' else 'checking'] %}selected{% endif %}>{{opt}}</option>{% endfor %}</select></label>
{% for key,title in [('routing','Routing Number'),('account','Account Number')] %}
{% for confirm in [false,true] %}
<label>{{'Confirm ' if confirm else ''}}{{title}}
<input name="{{'confirm_' if confirm else ''}}{{key}}" value="{{'' if confirm else d.get(key,'')}}" type="text" autocomplete="off" spellcheck="false" inputmode="numeric" required pattern="{{'[0-9]{9}' if key=='routing' else '[0-9]{4,17}'}}" data-number="{{key}}" {{'data-confirm' if confirm else ''}}>
<small>{{'Exactly 9 digits' if key=='routing' else '4–17 digits'}}</small></label>
{% endfor %}{% endfor %}
</div>
<p class="bank-warning" aria-live="polite"></p>
<script>
(()=>{
 const box=document.currentScript.parentElement,form=box.closest('form'),msg=box.querySelector('.bank-warning');
 function validate(){
 let first='';
 for(const key of ['routing','account']){
 const a=form.elements[key],b=form.elements['confirm_'+key];
 for(const el of [a,b]){
 const pattern=key==='routing'?/^[0-9]{9}$/:/^[0-9]{4,17}$/;
 let issue=!el.value?'':!pattern.test(el.value)?(key==='routing'?'Routing Number must be exactly 9 digits.':'Account Number must contain 4–17 digits.'):el===b&&a.value!==b.value?(key==='routing'?'Routing numbers do not match.':'Account numbers do not match.'):'';
 if(el.matches(':disabled'))issue='';
 el.setCustomValidity(window.mianText?window.mianText(issue):issue);
 if(issue&&!first)first=issue;
 }}
 msg.textContent=first;
 }
 form.addEventListener('input',validate);
 form.addEventListener('change',validate);
 document.addEventListener('mian-language',validate);
 form.addEventListener('submit',e=>{if(e.submitter?.formNoValidate)return;validate();if(!form.reportValidity()){e.preventDefault();e.stopImmediatePropagation()}},true);
})();
</script>
"""
