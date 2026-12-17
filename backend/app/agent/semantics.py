"""Bounded DOM context supplementing Playwright's maintained ARIA snapshots.

This does not implement accessible-name computation: native aria_snapshot and
role locators supply that. DOM labels below are disclosed fallback metadata.
"""

from .collection_state import RENDERED_EVIDENCE

CONTROL_SELECTOR = (
    "a[href],button,input:not([type=hidden]),textarea,select,summary,dialog,table,output,[contenteditable=true],"
    "[role],[tabindex],[aria-live]"
)

ACTIVE_MODAL = r"""doc => {
 // An open shadow dialog can block the entire document, including sibling
 // frames. Use the same bounded open roots as the control observer.
 const roots=[[doc,0]],dialogs=[];
 const selector='dialog[open],[role=dialog][aria-modal=true],[role=alertdialog][aria-modal=true]';
 let visited=0;
 for(let i=0;i<roots.length;i++){
   const [root,depth]=roots[i];
   for(const d of root.querySelectorAll(selector)){
     if(d.getClientRects().length && getComputedStyle(d).visibility==='visible' &&
        (d.tagName!=='DIALOG'||d.matches(':modal')||d.getAttribute('aria-modal')==='true'))dialogs.push(d);
     if(dialogs.length>32)return {present:true,active:null};
   }
   if(depth>=4 || roots.length>=33)continue;
   const walker=doc.createTreeWalker(root,NodeFilter.SHOW_ELEMENT);
   for(let n;visited<6000 && roots.length<33 && (n=walker.nextNode());){
     visited++;
     if(n.shadowRoot)roots.push([n.shadowRoot,depth+1]);
   }
 }
 let focus=doc.activeElement;
 for(let i=0;i<4&&focus?.shadowRoot?.activeElement;i++)focus=focus.shadowRoot.activeElement;
 for(let n=focus;n;n=n.getRootNode().host){
   const dialog=n.closest?.(selector);
   if(dialogs.includes(dialog))return {present:true,active:dialog};
 }
 return {present:dialogs.length>0,active:dialogs.length===1?dialogs[0]:null};
}"""

COHERENT_SCOPE = """s => {
 const modal=(ACTIVE_MODAL)(document);
 return s.document===document&&(!s.root||s.root===document.documentElement)&&
   s.modal.present===modal.present&&s.modal.active===modal.active;
}""".replace("ACTIVE_MODAL", ACTIVE_MODAL)

ORDINARY_LINK = """e=>e.matches('a[href]:not([download]):not([onclick]):not([role=button])')
    && (!e.target || e.target==='_self') && !e.closest('form,dialog,[role=dialog],[role=alertdialog]')"""

METADATA = r"""(e,scan) => {
 const text = v => String(v||'').trim().replace(/\s+/g,' ').slice(0,200);
 const refs = a => (e.getAttribute(a)||'').split(/\s+/).filter(Boolean);
 const labels = [...(e.labels||[])].map(l=>text(l.textContent));
 const type=(e.type||'').toLowerCase(),tag=e.tagName.toLowerCase();
 const fallback_name=text(refs('aria-labelledby').map(id=>e.getRootNode().getElementById(id)?.textContent||'').join(' ')||e.getAttribute('aria-label')||labels.join(' ')||e.getAttribute('alt')||e.innerText||e.getAttribute('placeholder')||(type==='submit'?e.value:'')||e.title);
 const role=e.getAttribute('role')?.split(/\s+/)[0]||({a:e.hasAttribute('href')?'link':'generic',button:'button',textarea:'textbox',select:e.multiple||e.size>1?'listbox':'combobox',summary:'button',dialog:'dialog'}[tag])||(tag==='input'?({checkbox:'checkbox',radio:'radio',number:'spinbutton',range:'slider',search:'searchbox',button:'button',submit:'button',reset:'button'}[type]||'textbox'):e.isContentEditable?'textbox':'generic');
 const r=e.getBoundingClientRect(),s=getComputedStyle(e);
 const visible=!!(r.width&&r.height)&&s.visibility==='visible'&&s.display!=='none'&&!e.closest('[hidden],[aria-hidden=true]')&&
   e.checkVisibility({checkOpacity:true,opacityProperty:true,checkVisibilityCSS:true,visibilityProperty:true});
 const bool=a=> e.hasAttribute(a)?e.getAttribute(a)==='true':null;
 const form=e.form||e.closest('form');
 const invalid=x=>!!(x.willValidate&&!x.validity.valid)||
   !['','false'].includes((x.getAttribute('aria-invalid')||'').trim().toLowerCase());
 // Share form summaries only within a single synchronous observation.
 let invalidCount=scan?.forms?.get(form);
 if(form&&invalidCount===undefined){
   const fields=new Set(form.elements);
   for(const field of form.querySelectorAll('[aria-invalid]')){
     if(!field.form||field.form===form)fields.add(field);
   }
   invalidCount=0;
   for(const field of fields){
     if(invalid(field)&&!field.matches(':disabled')&&!field.closest('[aria-disabled=true]'))invalidCount++;
   }
   scan?.forms?.set(form,invalidCount);
 }
 const readable=node=>node&&node.getClientRects().length&&getComputedStyle(node).visibility==='visible'&&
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
 const row=e.closest('tr,[role=row]'), item=e.closest('[aria-posinset]');
 const legend=e.closest('fieldset')?.querySelector(':scope > legend');
 const local={};
 if(row){
   const headers=row.querySelectorAll(':scope > th[scope=row],:scope > [role=rowheader]');
   if(headers.length===1&&readable(headers[0]))local.row_header=text(headers[0].innerText);
   if(row.hasAttribute('aria-rowindex'))local.row_index=text(row.getAttribute('aria-rowindex'));
 }
 if(item){
   local.position=text(item.getAttribute('aria-posinset'));
   local.set_size=text(item.getAttribute('aria-setsize'));
 }
 if(readable(legend))local.legend=text(legend.innerText);
 if(Object.keys(local).length)context={name:'',heading:'',...context,...local};
 const modal=scan?.modal || (ACTIVE_MODAL)(document);
 let modalBlocked=modal.present,hostBlocked=false;
 for(let node=e;node;node=node.getRootNode().host){
   if(node!==e && node.closest('[hidden],[aria-hidden=true],[inert],[aria-disabled=true]'))hostBlocked=true;
   if(modal.active?.contains(node))modalBlocked=false;
 }
 const credentialHint=[fallback_name,e.name,e.autocomplete,e.id].join(' ').replace(/[_-]+/g,' ');
 // A generic accessible name must not suppress a more specific field hint.
 // Match whole hints to avoid hiding ordinary searches about authentication.
 const credentialField = () => [fallback_name,e.name,e.id,e.placeholder,e.title,e.getAttribute('aria-label'),
   e.getAttribute('autocomplete'),...labels].some(hint=>{
     const field=text(hint).replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[_\s-]+/g,' ');
     return /^(?:(?:enter|paste|your|current|new|confirm|repeat) )*(?:authorization(?: header| code)?|(?:auth|refresh|access|session|api|id|bearer)? ?token|pass ?(?:word|code)|private ?key|api ?key|otp|pin|one ?time ?code|secret)\s*[:*]?$/i.test(field);
   });
 const sensitive=['password','file','hidden'].includes(type)||((['input','textarea','select'].includes(tag)||e.isContentEditable)&&
   (/password|passcode|credit.?card|card.?number|cvc|cvv|api.?key|private.?key|access.?token|secret|\b(?:otp|pin|one time code)\b/i.test(credentialHint)||
    /(?:^|\s)cc-/.test(e.autocomplete||'')||credentialField()));
 const error=invalid(e)&&!sensitive?refs('aria-errormessage').slice(0,4)
   .map(id=>e.getRootNode().getElementById(id)).filter(readable).map(n=>text(n.innerText)).join(' '):'';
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
 search_interface:{search_semantics:searchSemantics,editable:!!e.isContentEditable,scope:!!searchScope},
 form:form?{method:(form.method||'get').toUpperCase(),action:form.action||location.href,search:!!(form.querySelector('input[type=search]')||form.getAttribute('role')==='search'||searchSemantics),name:text(form.getAttribute('aria-label')||form.name),invalid_count:invalidCount}:null,
 safe:e.dataset.adbotSafe==='true',in_view:r.top<innerHeight&&r.bottom>0&&r.left<innerWidth&&r.right>0,
 blocked_by_modal:modalBlocked,
 actionable:visible&&!disabled&&!sensitive&&!modalBlocked&&(e.matches('a[href],button,input,textarea,select,summary,[contenteditable=true],[tabindex]')||['button','link','checkbox','radio','switch','menuitem','menuitemcheckbox','menuitemradio','option','tab','combobox','listbox','slider','spinbutton','treeitem','gridcell'].includes(role)),
 bounds:{x:Math.round(r.x),y:Math.round(r.y),width:Math.round(r.width),height:Math.round(r.height)},
 options:tag==='select'?[...e.options].slice(0,40).map(o=>({label:text(o.label),value:sensitive?'[redacted]':text(o.value),selected:o.selected,disabled:o.disabled||!!o.closest('optgroup[disabled]')})):[]};
}""".replace("ACTIVE_MODAL", ACTIVE_MODAL).replace("ORDINARY_LINK", ORDINARY_LINK)

# Keep full values and owner identity in the document handle, never in the
# public approval fingerprint. A clipped observation cannot authorize reuse.
FORM_REVISION = r"""state=>{
 const fields=[];
 const token=e=>{
   if(!e)return 0;
   if(!state.nodes.has(e))state.nodes.set(e,++state.next);
   return state.nodes.get(e);
 };
 let size=0;
 for(const root of state.formRoots){
   const controls=root.querySelectorAll('form,form button,button[form],input,textarea,select,[contenteditable]:not([contenteditable=false])');
   if(controls.length+fields.length>1000)return ++state.revisionForm;
   for(const e of controls){
     const value=e.isContentEditable ? e.textContent : e.value;
     const selected=e.tagName==='SELECT' ? [...e.selectedOptions].map(o=>o.index) : null;
     const row=[token(e),token(e.form),e.name,e.type,value,e.checked,e.disabled,e.readOnly,e.required,selected,
       e.getAttribute('action'),e.getAttribute('method'),e.getAttribute('target'),e.getAttribute('enctype'),
       e.getAttribute('formaction'),e.getAttribute('formmethod'),e.getAttribute('formtarget'),e.formNoValidate];
     size+=row.reduce((n,v)=>n+(typeof v==='string' ? v.length : 1),0);
     if(size>65536||selected?.length>1000)return ++state.revisionForm;
     fields.push(row);
   }
 }
 const signature=JSON.stringify(fields);
 if(signature!==state.observedFields){
   state.observedFields=signature;
   state.revisionForm++;
 }
 return state.revisionForm;
}"""


DOM = r"""(state,budget) => {
 state ||= {nodes:new WeakMap(),next:0};
 budget ||= {nodes:6000, controls:2000};
""" + RENDERED_EVIDENCE + r"""
 const metadata=METADATA_FUNCTION;
 const visibleLabel=(node,field)=>{
   if(!shownIn(node,modal.active))return '';
   const children=node.querySelectorAll('*');
   if(children.length>64)return '';
   for(const n of children){
     if(n!==field&&(!shownIn(n,modal.active)||n.matches('input,textarea,select,[contenteditable]')))return '';
   }
   return node.innerText||'';
 };
 const modal=state.modal=(ACTIVE_MODAL)(document);
 const scope=modal.present?modal.active:document.querySelector('main,article,[role=main]')||document.body||document.documentElement;
 const roots=[[document,0]],elements=[],sensitive_values=[];
 const scan={forms:new WeakMap(),modal};
 const end=performance.now()+500;
 let visited=0,limited=false,privateEditor=false;
 for(let i=0;i<roots.length;i++){
   const [root,depth]=roots[i];
   const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT);
   for(let e=walker.nextNode();e;e=walker.nextNode()){
     if(visited>=budget.nodes||elements.length>=budget.controls||performance.now()>end){limited=true;break;}
     visited++;
     if(e.shadowRoot){
       if(depth<4&&roots.length<33)roots.push([e.shadowRoot,depth+1]);
       else limited=true;
     }
     const control=e.matches(CONTROL_QUERY);
     if(!control && !(e.hasAttribute('contenteditable')&&e.isContentEditable))continue;
     const item=metadata(e,scan);
     if(item.sensitive&&e.value)sensitive_values.push(e.value);
     if(item.sensitive&&e.isContentEditable){
       // Rich-text editors have no value property. Protect their rendered
       // and DOM representations as well as truncated page-text projections.
       privateEditor=true;
       for(const value of new Set([e.innerText,e.textContent]))if(value)sensitive_values.push(value);
     }
     if(!control)continue;
     if(budget.collection){
       // Accessible names can include editors, hidden linked text or a
       // contenteditable's current value. Keep the raw metadata private.
       const editable=e.matches('input,textarea,select')||e.isContentEditable;
       const nested=e.querySelector('input,textarea,select,[contenteditable]:not([contenteditable=false])');
       const privateReference=item.labelledby.some(id=>{
         const n=e.getRootNode().getElementById(id);
         return !n||!readableIn(n,modal.active);
       });
       const profile={value:'',description:'',validation_message:'',labels:[],options:[]};
       if(item.context?.name && item.context.tag){
         const landmark=e.closest(CSS.escape(item.context.tag));
         if(!landmark || landmark.hasAttribute('aria-labelledby')){
           profile.context={...item.context,name:''};
         }
       }
       if(editable||nested||privateReference||!readableIn(e,modal.active)){
         const labels=[...(e.labels||[])].slice(0,8).map(l=>visibleLabel(l,e));
         const name=e.getAttribute('aria-label') || (!privateReference&&item.labelledby.length ?
           item.name : labels.join(' ')) || item.placeholder ||
           (e.matches('button,a,summary')&&!nested ? visibleLabel(e) : '');
         profile.name=profile.accessible_name=String(name||'').trim().replace(/\s+/g,' ').slice(0,200);
         profile.text='';
       }
       item.publication=profile;
     }
     if(!state.nodes.has(e))state.nodes.set(e,++state.next);
     elements.push({...item,index:elements.length,identity:state.nodes.get(e),shadow_depth:depth});
   }
   if(limited&&(visited>=budget.nodes||elements.length>=budget.controls||performance.now()>end))break;
 }
 state.formRoots=roots.map(([root])=>root);
 state.revisionForm ||= 0;
 state.formReader=FORM_REVISION;
 state.observedForm=state.formReader(state);
 // The viewport is a sample of intersecting rendered text runs, not the
 // beginning of the full document. Avoid another walk of child frame text.
 let viewport='',viewport_limited=false,collectionText='';
 const excluded='script,style,textarea,select,[hidden],[inert],[aria-hidden=true],[contenteditable]:not([contenteditable=false])';
 const unavailable=budget.collection?excluded+',form':excluded;
 const projectText=budget.collection||privateEditor||(limited&&scope?.querySelector('[contenteditable]'));
 if(scope&&window===window.top){
   const walker=document.createTreeWalker(scope,NodeFilter.SHOW_TEXT);
   const range=document.createRange();
   let count=0;
   for(let n=walker.nextNode();n;n=walker.nextNode()){
     if(++count>1500||viewport.length>=6000||performance.now()>end){viewport_limited=true;break}
     const p=n.parentElement;
     if(!p||!n.data.slice(0,6001).trim()||p.closest(unavailable)||
       getComputedStyle(p).visibility!=='visible')continue;
     if(budget.collection && !painted(p))continue;
     range.selectNodeContents(n);
     const r=range.getBoundingClientRect();
     if(projectText&&r.width&&r.height&&collectionText.length<12000){
       collectionText+=(collectionText?'\n':'')+n.data.slice(0,12000).trim();
     }
     if(r.width&&r.height&&r.bottom>0&&r.top<innerHeight&&r.right>0&&r.left<innerWidth){
       viewport+=(viewport?'\n':'')+n.data.slice(0,6001).trim();
     }
   }
 }
 const headingScope=modal.present?modal.active:document;
 const headings=Array.from(headingScope?.querySelectorAll('h1,h2,h3,[role=heading]')||[]).slice(0,30)
   .filter(e=>!budget.collection || readableIn(e,modal.active));
 return {source_url:location.href,title:document.title,text:(projectText?collectionText:(scope?.innerText||'')).slice(0,12000),viewport_text:viewport.slice(0,6000),
 viewport_limited:viewport_limited||viewport.length>6000,blocking_modal:modal.present,
 headings:headings.map(e=>((budget.collection?e.innerText:e.textContent)||'').slice(0,200)),elements,
 candidate_limit:limited,sensitive_values,visited,open_shadow_roots:roots.length-1,form_revisions:[state.observedForm],
 scroll:{y:Math.round(scrollY),height:document.documentElement.scrollHeight,viewport:innerHeight,at_end:scrollY+innerHeight>=document.documentElement.scrollHeight-5}};
}""".replace("ACTIVE_MODAL", ACTIVE_MODAL).replace("METADATA_FUNCTION", METADATA).replace(
    "CONTROL_QUERY", __import__("json").dumps(CONTROL_SELECTOR)
).replace("FORM_REVISION", FORM_REVISION)
