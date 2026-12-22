"""Bounded DOM context supplementing Playwright's maintained ARIA snapshots.

This does not implement accessible-name computation: native aria_snapshot and
role locators supply that. DOM labels below are disclosed fallback metadata.
"""

from .dom_context import ACTIVE_MODAL, RECORD_CONTEXT, RELATION_IDENTITY
from .rendering import PAINTED_LABEL

CONTROL_SELECTOR = (
    "a[href],button,input:not([type=hidden]),textarea,select,summary,dialog,table,output,[contenteditable=true],"
    "[role],[tabindex],[aria-live]"
)

COHERENT_SCOPE = """s => {
 const modal=(ACTIVE_MODAL)(document);
 return s.document===document&&(!s.root||s.root===document.documentElement)&&
   s.modal.present===modal.present&&s.modal.active===modal.active;
}""".replace("ACTIVE_MODAL", ACTIVE_MODAL)

ORDINARY_LINK = """e=>e.matches('a[href]:not([download]):not([onclick]):not([role=button])')
    && (!e.target || e.target==='_self') && !e.closest('form,dialog,[role=dialog],[role=alertdialog]')"""

FIELD_INVALID = """x=>!!(x.willValidate&&!x.validity.valid)||
   !['','false'].includes((x.getAttribute('aria-invalid')||'').trim().toLowerCase())"""

FORM_INVALID_COUNT = """form=>{
 const invalid=FIELD_INVALID;
 const fields=new Set(form.elements);
 for(const field of form.querySelectorAll('[aria-invalid]')){
   if(!field.form||field.form===form)fields.add(field);
 }
 let count=0;
 for(const field of fields){
   if(invalid(field)&&!field.matches(':disabled')&&!field.closest('[aria-disabled=true]'))count++;
 }
 return count;
}""".replace("FIELD_INVALID", FIELD_INVALID)

# Pressing Enter in a text field can activate an entirely different node,
# including an external submitter associated with the form by its ID.
SAFE_IMPLICIT_SUBMIT = """e=>{
 if(!e.form||!e.matches('input')||['button','submit','image','reset'].includes(e.type))return true;
 const candidates=e.getRootNode().querySelectorAll('button,input[type=submit],input[type=image]');
 if(candidates.length>1024)return false;
 let count=0;
 for(const b of candidates){
   if(b.form!==e.form||!['submit','image'].includes(b.type))continue;
   if(++count>1||b.type==='image'||b.matches(':disabled,[aria-disabled=true]')||
      ['formaction','formmethod','formtarget','formenctype','formnovalidate'].some(a=>b.hasAttribute(a)))return false;
 }
 return true;
}"""


METADATA = r"""(e,scan) => {
""" + PAINTED_LABEL + r"""
 const text = v => String(v||'').trim().replace(/\s+/g,' ').slice(0,200);
 const refs = a => (e.getAttribute(a)||'').split(/\s+/).filter(Boolean);
 const labels = [...(e.labels||[])].map(l=>text(l.textContent));
 const type=(e.type||'').toLowerCase(),tag=e.tagName.toLowerCase();
 const fallback_name=text(refs('aria-labelledby').map(id=>e.getRootNode().getElementById(id)?.textContent||'').join(' ')||e.getAttribute('aria-label')||labels.join(' ')||e.getAttribute('alt')||e.innerText||e.getAttribute('placeholder')||(type==='submit'?e.value:'')||e.title);
 const role=e.getAttribute('role')?.split(/\s+/)[0]||({a:e.hasAttribute('href')?'link':'generic',button:'button',textarea:'textbox',select:e.multiple||e.size>1?'listbox':'combobox',summary:'button',dialog:'dialog'}[tag])||(tag==='input'?({checkbox:'checkbox',radio:'radio',number:'spinbutton',range:'slider',search:'searchbox',button:'button',submit:'button',reset:'button'}[type]||'textbox'):e.isContentEditable?'textbox':'generic');
 const r=e.getBoundingClientRect();
 const named=e.matches('button,a[href],summary,[role=button],[role=link],[role=menuitem],[role=tab],[role=option]');
 const visible=!e.closest('[hidden],[aria-hidden=true]') && (named?paintedLabel(e,true):painted(e));
 const bool=a=> e.hasAttribute(a)?e.getAttribute(a)==='true':null;
 const form=e.form||e.closest('form');
 const submitter=form && e.matches('button,input') && ['submit','image'].includes(type);
 const method=submitter && e.hasAttribute('formmethod') ? e.formMethod : form?.method;
 const action=submitter && e.hasAttribute('formaction') ? e.formAction : form?.action;
 const target=submitter && e.hasAttribute('formtarget') ? e.formTarget : form?.target;
 const invalid=FIELD_INVALID;
 // Share form summaries only within a single synchronous observation.
 let invalidCount=scan?.forms?.get(form);
 if(form&&invalidCount===undefined){
   invalidCount=(FORM_INVALID_COUNT)(form);
   scan?.forms?.set(form,invalidCount);
 }
 const readable=node=>node&&paintedLabel(node)&&
   !node.closest('[hidden],[inert],[aria-hidden=true],input,textarea,select,[contenteditable=true]')&&
   !node.querySelector('input,textarea,select,[contenteditable=true]');
 const searchScope=e.closest('search,[role=search]');
 const searchName=[fallback_name,e.getAttribute('placeholder'),e.getAttribute('name')].filter(Boolean).join(' ');
 const searchSemantics=role==='searchbox'||type==='search'||!!searchScope||
   (/\b(search|find|lookup|look up|query)\b/i.test(searchName)&&! /\b(password|login|register|email|payment|address)\b/i.test(searchName));
 const landmark=e.closest('dialog,[role=dialog],[role=alertdialog],form,section[aria-label],section[aria-labelledby],section:has(> :is(h1,h2,h3,h4,h5,h6,[role=heading])),[role=region],article,nav,main');
 const heading=landmark?.querySelector(':scope > :is(h1,h2,h3,h4,h5,h6,[role=heading])')||
   landmark?.querySelector('h1,h2,h3,h4,h5,h6,[role=heading]');
 let context=landmark?{tag:landmark.tagName.toLowerCase(),id:landmark.id||null,role:landmark.getAttribute('role')||({form:'form',dialog:'dialog',nav:'navigation',main:'main',article:'article'}[landmark.tagName.toLowerCase()])||'region',name:text((landmark.getAttribute('aria-labelledby')||'').split(/\s+/).map(id=>e.getRootNode().getElementById(id)?.textContent||'').join(' ')||landmark.getAttribute('aria-label')),heading:text(heading?.textContent)}:null;
 const local=(RECORD_CONTEXT)(e,readable,text);
 if(Object.keys(local).length)context={name:'',heading:'',...context,...local};
 const modal=scan?.modal || (ACTIVE_MODAL)(document);
 let modalBlocked=modal.present,hostBlocked=false;
 for(let node=e;node;node=node.getRootNode().host){
   if(node!==e && node.closest('[hidden],[aria-hidden=true],[inert],[aria-disabled=true]'))hostBlocked=true;
   if(modal.active?.contains(node))modalBlocked=false;
 }
 const sensitive=['password','file','hidden'].includes(type)||((['input','textarea','select'].includes(tag)||e.isContentEditable)&&(/password|credit.?card|card.?number|cvc|cvv|api.?key|access.?token|secret/i.test([fallback_name,e.name,e.autocomplete].join(' '))||/^cc-/.test(e.autocomplete||'')));
 const messages=(field,alertOnly=false)=>refs(field).slice(0,4)
   .map(id=>e.getRootNode().getElementById(id))
   .filter(n=>readable(n)&&(!alertOnly||n.matches('[role=alert],[aria-live=assertive]')))
   .map(n=>text(n.innerText)).join(' ');
 const error=invalid(e)&&!sensitive?(messages('aria-errormessage')||messages('aria-describedby',true)):'';
 const disabled=hostBlocked||!!e.matches(':disabled')||!!e.closest('[aria-disabled=true],[inert]');
 const readonly=!!e.readOnly||e.getAttribute('aria-readonly')==='true';
 const value=sensitive?'[redacted]':text(e.value??e.getAttribute('aria-valuenow')??(e.isContentEditable?e.textContent:''));
 const nativeRange=tag==='input'&&type==='range';
 const slider=role==='slider'&&!sensitive?{
   native:nativeRange,min:text(nativeRange?e.min:e.getAttribute('aria-valuemin'))||'0',
   max:text(nativeRange?e.max:e.getAttribute('aria-valuemax'))||'100',
   step:text(nativeRange?(e.step||'1'):e.getAttribute('step')||e.dataset.step)||null,
   base:nativeRange?text(e.min||e.defaultValue||'0'):null,
   current:nativeRange?e.value:text(e.getAttribute('aria-valuenow')),
   value_text:text(e.getAttribute('aria-valuetext'))}:null;
 return {...(slider?{slider}:{}),role,name:fallback_name,accessible_name:fallback_name,text:['status','alert','dialog','alertdialog','tabpanel','progressbar'].includes(role)||e.hasAttribute('aria-live')?text(e.innerText):'',description:text(refs('aria-describedby').map(id=>e.getRootNode().getElementById(id)?.textContent||'').join(' ')||e.getAttribute('aria-description')),labels,placeholder:text(e.getAttribute('placeholder')),tag,type,visible,disabled,enabled:!disabled,readonly,sensitive,
 focusable:(e.tabIndex>=0||e.hasAttribute('tabindex')||e.isContentEditable)&&!disabled,tabbable:e.tabIndex>=0&&!disabled,focused:e.getRootNode().activeElement===e,
 expanded:tag==='summary'&&e.parentElement?.tagName==='DETAILS'?e.parentElement.open:bool('aria-expanded'),
 pressed:e.getAttribute('aria-pressed'),checked:e.hasAttribute('aria-checked')?e.getAttribute('aria-checked'):['checkbox','radio'].includes(type)?e.checked:null,selected:e.hasAttribute('aria-selected')?bool('aria-selected'):tag==='option'?e.selected:null,
 required:!!e.required||e.getAttribute('aria-required')==='true',invalid:invalid(e),validation_message:sensitive?'':text(error||e.validationMessage),value,
 controls:refs('aria-controls'),labelledby:refs('aria-labelledby'),describedby:refs('aria-describedby'),active_descendant:e.getAttribute('aria-activedescendant'),busy:bool('aria-busy'),live:e.getAttribute('aria-live')||(['status','alert'].includes(role)?role:null),
 href:tag==='a'?e.href:null,rel:tag==='a'?(e.getAttribute('rel')||''):'',dom_id:e.id||null,test_id:e.getAttribute('data-testid'),context,
 ...(tag==='a'?{ordinary_link:(ORDINARY_LINK)(e)}:{}),
 // The wire name may differ from both label and accessible name. Only
 // compare it privately. The public view gets a scoped restriction digest.
 ...((e.form&&searchSemantics&&['input','textarea'].includes(tag)&&
    ['search','text','url','tel','textarea'].includes(type)&&
    e.name&&e.name.length<=1800)?
    {query_parameter:e.name}:{}),
 search_interface:{search_semantics:searchSemantics,editable:!!e.isContentEditable,scope:!!searchScope},
 form:form?{method:String(method||'get').toUpperCase(),action:String(action||location.href),target:text(target),
 search:!!(form.querySelector('input[type=search]')||form.getAttribute('role')==='search'||searchSemantics),name:text(form.getAttribute('aria-label')||form.name),invalid_count:invalidCount}:null,
 safe:e.dataset.adbotSafe==='true',in_view:r.top<innerHeight&&r.bottom>0&&r.left<innerWidth&&r.right>0,
 blocked_by_modal:modalBlocked,
 actionable:visible&&!disabled&&!sensitive&&!modalBlocked&&(e.matches('a[href],button,input,textarea,select,summary,[contenteditable=true],[tabindex]')||['button','link','checkbox','radio','switch','menuitem','menuitemcheckbox','menuitemradio','option','tab','combobox','listbox','slider','spinbutton','treeitem','gridcell'].includes(role)),
 bounds:{x:Math.round(r.x),y:Math.round(r.y),width:Math.round(r.width),height:Math.round(r.height)},
 options:tag==='select'?[...e.options].slice(0,40).map(o=>({label:text(o.label),value:sensitive?'[redacted]':text(o.value),selected:o.selected,disabled:o.disabled||!!o.closest('optgroup[disabled]')})):[]};
}""".replace("ACTIVE_MODAL", ACTIVE_MODAL).replace("ORDINARY_LINK", ORDINARY_LINK).replace(
    "RECORD_CONTEXT", RECORD_CONTEXT
).replace("FIELD_INVALID", FIELD_INVALID).replace("FORM_INVALID_COUNT", FORM_INVALID_COUNT)

# Playwright resolves the locator in CSS/composed order and supplies the nodes.
# Compare with the private document-local tokens rather than re-creating DOM
# handles for all observed elements. A role/name match alone is insufficient.
MATCH_CONTROL = """(nodes,[state,token]) => nodes.length===1 &&
 state.document===document && state.root===document.documentElement &&
 nodes[0].isConnected && nodes[0].ownerDocument===document && state.nodes.get(nodes[0])===token &&
 (state.pins===null||state.pins[token]===nodes[0])"""

# Recheck *after* the asynchronous native accessibility and locator queries.
# Share summaries only within this single synchronous pass of at most 80 nodes.
INSPECT_CONTROLS = """(nodes,[state,targets])=>{
 if(!(COHERENT_SCOPE)(state))return null;
 // A control added outside the selected window can make a previously
 // unique choice ambiguous. Only compare counts after a complete scan.
 if(state.controlCount!==null&&state.controlCount!==nodes.length)return targets.map(()=>null);
 const metadata=METADATA_FUNCTION, bindings=RELATION_IDENTITY;
 const scan={forms:new WeakMap(),modal:state.modal}, versions=new WeakMap();
 // Retain the same physical nodes as private observation-scoped references.
 // No node identifiers or attributes are added to the page.
 const pins=state.pins={__proto__:null};
 const end=performance.now()+500;
 return targets.map(([index,token])=>{
   const e=nodes[index];
   if(performance.now()>end||!e?.isConnected||e.ownerDocument!==document||state.nodes.get(e)!==token)return null;
   const item=metadata(e,scan);
   if(item.sensitive)return null;
   pins[token]=e;
   return [item,bindings(e,state,versions)];
 });
}""".replace("COHERENT_SCOPE", COHERENT_SCOPE).replace("METADATA_FUNCTION", METADATA).replace(
    "RELATION_IDENTITY", RELATION_IDENTITY
)

# At dispatch the observed token, live unique locator and exact bound handle
# must all agree in the same browser turn. Recompute modal and form state.
BOUND_METADATA = """(nodes,[state,token,original])=>{
 if(!state.pins||!(MATCH_CONTROL)(nodes,[state,token])||nodes[0]!==original)return null;
 const item=(METADATA_FUNCTION)(original);
 return item.sensitive?null:[item,(RELATION_IDENTITY)(original,state)];
}""".replace("MATCH_CONTROL", MATCH_CONTROL).replace("METADATA_FUNCTION", METADATA).replace(
    "RELATION_IDENTITY", RELATION_IDENTITY
)

DOM = r"""(state,budget) => {
 state ||= {nodes:new WeakMap(),next:0};
 state.pins=null;
 budget ||= {nodes:6000, controls:2000};
 const metadata=METADATA_FUNCTION;
 const bindings=RELATION_IDENTITY, formVersions=new WeakMap();
 const modal=state.modal=(ACTIVE_MODAL)(document);
 const scope=modal.present?modal.active:document.querySelector('main,article,[role=main]')||document.body||document.documentElement;
 const roots=[[document,0]],elements=[],sensitive_values=[];
 const scan={forms:new WeakMap(),modal};
 const end=performance.now()+500;
 let visited=0,limited=false,deadline=false;
 for(let i=0;i<roots.length;i++){
   const [root,depth]=roots[i];
   const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT);
   for(let e=walker.nextNode();e;e=walker.nextNode()){
     if(visited>=budget.nodes||elements.length>=budget.controls){limited=true;break;}
     if(performance.now()>end){limited=true;deadline=true;break;}
     visited++;
     if(e.shadowRoot){
       if(depth<4&&roots.length<33)roots.push([e.shadowRoot,depth+1]);
       else limited=true;
     }
     if(!e.matches(CONTROL_QUERY))continue;
     const item=metadata(e,scan);
     if(item.sensitive&&e.value)sensitive_values.push(e.value);
     // Submitters can override form action and method, even outside the
     // form's subtree. Bind by actual owner within this document.
     if(e.form&&(item.query_parameter||['submit','image'].includes(item.type))){
       if(!state.nodes.has(e.form))state.nodes.set(e.form,++state.next);
       item.query_owner=state.nodes.get(e.form);
     }
     if(!state.nodes.has(e))state.nodes.set(e,++state.next);
     elements.push({...item,index:elements.length,identity:state.nodes.get(e),shadow_depth:depth,
                    association:item.sensitive?null:bindings(e,state,formVersions)});
   }
   if(limited&&(visited>=budget.nodes||elements.length>=budget.controls||deadline))break;
 }
 state.controlCount=limited?null:elements.length;
 // The viewport is a sample of intersecting rendered text runs, not the
 // beginning of the full document. Avoid another walk of child frame text.
 let viewport='',viewport_limited=false;
 if(scope&&window===window.top){
   const walker=document.createTreeWalker(scope,NodeFilter.SHOW_TEXT);
   const range=document.createRange();
   let count=0;
   for(let n=walker.nextNode();n;n=walker.nextNode()){
     if(++count>1500||viewport.length>=6000||performance.now()>end){viewport_limited=true;break}
     const p=n.parentElement;
     if(!p||!n.data.slice(0,6001).trim()||p.closest('script,style,textarea,select,[hidden],[inert],[aria-hidden=true],[contenteditable=true]')||
       getComputedStyle(p).visibility!=='visible')continue;
     range.selectNodeContents(n);
     const r=range.getBoundingClientRect();
     if(r.width&&r.height&&r.bottom>0&&r.top<innerHeight&&r.right>0&&r.left<innerWidth){
       viewport+=(viewport?'\n':'')+n.data.slice(0,6001).trim();
     }
   }
 }
 const headingScope=modal.present?modal.active:document;
 return {source_url:location.href,title:document.title,text:(scope?.innerText||'').slice(0,12000),viewport_text:viewport.slice(0,6000),
 viewport_limited:viewport_limited||viewport.length>6000,blocking_modal:modal.present,
 headings:Array.from(headingScope?.querySelectorAll('h1,h2,h3,[role=heading]')||[]).slice(0,30).map(e=>e.textContent.slice(0,200)),elements,
 candidate_limit:limited,...(deadline?{control_deadline:true}:{}),sensitive_values,visited,open_shadow_roots:roots.length-1,
 scroll:{y:Math.round(scrollY),height:document.documentElement.scrollHeight,viewport:innerHeight,at_end:scrollY+innerHeight>=document.documentElement.scrollHeight-5}};
}""".replace("ACTIVE_MODAL", ACTIVE_MODAL).replace("METADATA_FUNCTION", METADATA).replace(
    "RELATION_IDENTITY", RELATION_IDENTITY
).replace(
    "CONTROL_QUERY", __import__("json").dumps(CONTROL_SELECTOR)
)
