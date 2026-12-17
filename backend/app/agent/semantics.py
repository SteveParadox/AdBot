"""Bounded DOM context supplementing Playwright's maintained ARIA snapshots.

This does not implement accessible-name computation: native aria_snapshot and
role locators supply that. DOM labels below are disclosed fallback metadata.
"""

CONTROL_SELECTOR = (
    "a[href],button,input:not([type=hidden]),textarea,select,summary,dialog,table,output,[contenteditable=true],"
    "[role],[tabindex],[aria-live]"
)

ACTIVE_MODAL = r"""root => {
 const dialogs=[...root.querySelectorAll('dialog[open],[role=dialog][aria-modal=true],[role=alertdialog][aria-modal=true]')]
   .filter(d=>d.getClientRects().length&&getComputedStyle(d).visibility!=='hidden'&&
     (d.tagName!=='DIALOG'||d.matches(':modal')||d.getAttribute('aria-modal')==='true'));
 // DOM order alone does not establish top-layer authority.
 const active=dialogs.reverse().find(d=>d.contains(root.activeElement))||(dialogs.length===1?dialogs[0]:null);
 return {present:dialogs.length>0,active};
}"""

COHERENT_SCOPE = """s => {
 const modal=(ACTIVE_MODAL)(document);
 return s.document===document&&s.modal.present===modal.present&&s.modal.active===modal.active;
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
 const visible=!!(r.width&&r.height)&&s.visibility!=='hidden'&&s.display!=='none'&&!e.closest('[hidden],[aria-hidden=true]');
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
 let modalBlocked=false,hostBlocked=false;
 for(let node=e;node;node=node.getRootNode().host){
 const root=node.getRootNode();
 if(!root.querySelectorAll){modalBlocked=true;break;}
 if(node!==e && node.closest('[hidden],[aria-hidden=true],[inert],[aria-disabled=true]'))hostBlocked=true;
 const modal=scan?.modals?.get(root)||(ACTIVE_MODAL)(root);
 scan?.modals?.set(root,modal);
 if(modal.present&&!modal.active?.contains(node))modalBlocked=true;
 }
 const sensitive=['password','file','hidden'].includes(type)||((['input','textarea','select'].includes(tag)||e.isContentEditable)&&(/password|credit.?card|card.?number|cvc|cvv|api.?key|access.?token|secret/i.test([fallback_name,e.name,e.autocomplete].join(' '))||/^cc-/.test(e.autocomplete||'')));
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

DOM = r"""(state,budget) => {
 state ||= {nodes:new WeakMap(),next:0};
 budget ||= {nodes:6000, controls:2000};
 const metadata=METADATA_FUNCTION;
 const modal=state.modal=(ACTIVE_MODAL)(document);
 const scope=modal.present?modal.active:document.querySelector('main,article,[role=main]')||document.body||document.documentElement;
 const roots=[[document,0]],elements=[],sensitive_values=[];
 const scan={forms:new WeakMap(),modals:new WeakMap([[document,modal]])};
 const end=performance.now()+500;
 let visited=0,limited=false;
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
     if(!e.matches(CONTROL_QUERY))continue;
     const item=metadata(e,scan);
     if(item.sensitive&&e.value)sensitive_values.push(e.value);
     if(!state.nodes.has(e))state.nodes.set(e,++state.next);
     elements.push({...item,index:elements.length,identity:state.nodes.get(e),shadow_depth:depth});
   }
   if(limited&&(visited>=budget.nodes||elements.length>=budget.controls||performance.now()>end))break;
 }
 // The viewport is a sample of intersecting rendered text runs, not the
 // beginning of the full document. Avoid another walk of child frame text.
 let viewport='',viewport_limited=false,collectionText='';
 const excluded='script,style,textarea,select,[hidden],[inert],[aria-hidden=true],[contenteditable]:not([contenteditable=false])';
 const unavailable=budget.collection?excluded+',form':excluded;
 if(scope&&window===window.top){
   const walker=document.createTreeWalker(scope,NodeFilter.SHOW_TEXT);
   const range=document.createRange();
   let count=0;
   for(let n=walker.nextNode();n;n=walker.nextNode()){
     if(++count>1500||viewport.length>=6000||performance.now()>end){viewport_limited=true;break}
     const p=n.parentElement;
     if(!p||!n.data.slice(0,6001).trim()||p.closest(unavailable)||
       getComputedStyle(p).visibility!=='visible')continue;
     if(budget.collection && !p.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}))continue;
     range.selectNodeContents(n);
     const r=range.getBoundingClientRect();
     if(budget.collection&&r.width&&r.height&&collectionText.length<12000){
       collectionText+=(collectionText?'\n':'')+n.data.slice(0,12000).trim();
     }
     if(r.width&&r.height&&r.bottom>0&&r.top<innerHeight&&r.right>0&&r.left<innerWidth){
       viewport+=(viewport?'\n':'')+n.data.slice(0,6001).trim();
     }
   }
 }
 const headingScope=modal.present?modal.active:document;
 const headings=Array.from(headingScope?.querySelectorAll('h1,h2,h3,[role=heading]')||[]).slice(0,30)
   .filter(e=>!budget.collection || (!e.closest(unavailable) && !e.querySelector(unavailable) &&
     e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})));
 return {source_url:location.href,title:document.title,text:(budget.collection?collectionText:(scope?.innerText||'')).slice(0,12000),viewport_text:viewport.slice(0,6000),
 viewport_limited:viewport_limited||viewport.length>6000,blocking_modal:modal.present,
 headings:headings.map(e=>((budget.collection?e.innerText:e.textContent)||'').slice(0,200)),elements,
 candidate_limit:limited,sensitive_values,visited,open_shadow_roots:roots.length-1,
 scroll:{y:Math.round(scrollY),height:document.documentElement.scrollHeight,viewport:innerHeight,at_end:scrollY+innerHeight>=document.documentElement.scrollHeight-5}};
}""".replace("ACTIVE_MODAL", ACTIVE_MODAL).replace("METADATA_FUNCTION", METADATA).replace(
    "CONTROL_QUERY", __import__("json").dumps(CONTROL_SELECTOR)
)
