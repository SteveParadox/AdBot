"""Bounded structural observations and private relationship identity in the live DOM.

The public context carries short rendered labels. The binding check runs in the
document's execution context and returns only opaque revision numbers. Form
contents, including hidden values, never enter the binding receipt.
"""


FOCUSED_CONTROL = """doc => {
 let e=doc.activeElement;
 for(let i=0;i<4&&e?.shadowRoot?.activeElement;i++)e=e.shadowRoot.activeElement;
 return e;
}"""


ACTIVE_MODAL = r"""doc => {
 // A shadow modal belongs to its document. Checking only the target's own
 // ancestors would leave light-DOM controls and sibling frames available.
 const roots=[[doc,0]],dialogs=[];
 const selector='dialog[open],[role=dialog][aria-modal=true],[role=alertdialog][aria-modal=true]';
 let visited=0;
 for(let i=0;i<roots.length;i++){
   const [root,depth]=roots[i];
   for(const d of root.querySelectorAll(selector)){
     if(d.getClientRects().length && getComputedStyle(d).visibility==='visible' &&
        (d.tagName!=='DIALOG'||d.matches(':modal')||d.getAttribute('aria-modal')==='true'))dialogs.push(d);
     if(dialogs.length>32)return {present:true,active:null,focused:null,dialogs,roots};
   }
   if(depth>=4 || roots.length>=33)continue;
   const walker=doc.createTreeWalker(root,NodeFilter.SHOW_ELEMENT);
   for(let n;visited<6000 && roots.length<33 && (n=walker.nextNode());){
     visited++;
     if(n.shadowRoot)roots.push([n.shadowRoot,depth+1]);
   }
 }
 // Follow actual focus through open roots. DOM order is not top-layer order.
 const focus=(FOCUSED_CONTROL)(doc);
 let focused=null;
 for(let n=focus;n;n=n.getRootNode().host){
   const dialog=n.closest?.(selector);
   if(dialogs.includes(dialog)){focused=dialog;break;}
 }
 return {present:dialogs.length>0,active:focused||(dialogs.length===1?dialogs[0]:null),focused,dialogs,roots};
}""".replace("FOCUSED_CONTROL", FOCUSED_CONTROL)


# Checking layout and accessibility separately prevents hidden status strings
# and text from a background scope from becoming action confirmations.
RENDERED_SURFACE = r"""(mode='text') => {
 const modal=(ACTIVE_MODAL)(document);
 let busy=modal.present&&!modal.active;
 const excluded='script,style,template,textarea,select,[hidden],[inert],[aria-hidden=true],[aria-busy=true],[contenteditable]:not([contenteditable=false])'+
   (mode==='search'?',input,button,label,[role=button],[role=listbox],[role=menu],[role=status],[role=progressbar]':'');
 const parts=[],range=document.createRange();
 const controls=[];
 let count=0,total=0;
 for(const [root] of modal.roots){
   let scope=root===document ? document.body : root;
   if(!scope)continue;
   let allowed=!modal.present;
   if(root===modal.active?.getRootNode()){scope=modal.active;allowed=true;}
   for(let host=root.host;host;host=host.getRootNode().host){
     if(host.closest(excluded)){allowed=false;break;}
     if(modal.active?.contains(host))allowed=true;
   }
   if(!allowed)continue;
   if(mode==='search'){
     // Results may be inside the search landmark. Ignore the input and
     // transient menu/status text, while respecting the current modal.
     busy||=!!scope.matches?.('[aria-busy=true]')||!!scope.querySelector('[aria-busy=true]');
     if(!modal.present)scope=scope.querySelector('main,[role=main]')||scope;
   }else if(mode==='interaction'&&controls.length<250){
     // State comparisons never need the contents of form fields.
     const nodes=scope.querySelectorAll('input,textarea,select,button,[role],[aria-expanded],[aria-busy]');
     for(const e of nodes){
       if(controls.length>=250)break;
       controls.push([e.tagName,e.selectedIndex,e.checked,e.disabled,e===e.getRootNode().activeElement,
         e.getAttribute('aria-expanded'),e.getAttribute('aria-checked'),e.getAttribute('aria-selected'),
         e.getAttribute('aria-valuenow'),e.getAttribute('aria-activedescendant'),e.getAttribute('aria-busy'),
         !!e.getClientRects().length]);
     }
   }
   const walker=document.createTreeWalker(scope,NodeFilter.SHOW_TEXT);
   for(let n;count<6000 && total<18000 && (n=walker.nextNode());){
     count++;
     const e=n.parentElement || root.host, run=n.data.slice(0,18000).trim();
     if(!run || !e || e.closest(excluded) || getComputedStyle(e).visibility!=='visible')continue;
     if(e.checkVisibility && !e.checkVisibility({checkOpacity:true,opacityProperty:true,
                                                 checkVisibilityCSS:true,visibilityProperty:true}))continue;
     range.selectNodeContents(n);
     const r=range.getBoundingClientRect();
     if(!r.width || !r.height)continue;
     parts.push(run);
     total+=run.length+1;
   }
 }
 const text=parts.join('\n').slice(0,18000);
 if(mode==='search')return {text,url:location.href,busy};
 if(mode==='interaction'){
   const e=(FOCUSED_CONTROL)(document);
   return JSON.stringify({url:location.href,ready:document.readyState,text,controls,
     y:Math.round(scrollY),height:document.documentElement.scrollHeight,
     focus:[e?.tagName,e?.id,e?.getAttribute('aria-label')]});
 }
 return text;
}""".replace("ACTIVE_MODAL", ACTIVE_MODAL).replace("FOCUSED_CONTROL", FOCUSED_CONTROL)


RECORD_ANCHOR = """e => {
 // A host can be part of a table row or card even though DOM ID
 // references and form association never cross the shadow boundary.
 for(let node=e,depth=0;node&&depth<=4;node=node.getRootNode().host,depth++){
   if(node.closest('tr,[role=row],li,[role=listitem],article,[role=article]'))return node;
 }
 return e;
}"""


RECORD_CONTEXT = r"""(e, readable, text) => {
 const anchor=(RECORD_ANCHOR)(e);
 const row=anchor.closest('tr,[role=row]'), item=anchor.closest('[aria-posinset]'), local={};
 const legend=e.closest('fieldset')?.querySelector(':scope > legend');
 // A short passive cell or label is an aid to disambiguation, not a claim.
 // Do not borrow names from adjacent controls, editors or hidden markup.
 const eligible=n=>readable(n) && !n.contains(anchor) &&
    !n.matches('button,a,[tabindex],[role=button],[role=link]') &&
    !n.querySelector('button,a,[tabindex],[role=button],[role=link]') &&
    !!n.innerText?.trim() && n.innerText.trim().length<=180 &&
    n.querySelectorAll('*').length<=32 && [...n.querySelectorAll('*')].every(readable);
 if(row){
   const headers=row.querySelectorAll(':scope > th[scope=row],:scope > [role=rowheader]');
   if(headers.length===1&&readable(headers[0]))local.row_header=text(headers[0].innerText);
   if(row.hasAttribute('aria-rowindex'))local.row_index=text(row.getAttribute('aria-rowindex'));
   if(!headers.length){
     const title=row.querySelector(':scope > :is(td,th,[role=gridcell],[role=cell])');
     if(title && eligible(title))local.item_label=text(title.innerText);
   }
   const cell=anchor.closest('td,th');
   const table=row.closest('table');
   // A simple, explicit column header supports a column-scoped locator.
   // Rowspans and grouped headers need a real grid model. Abstain there.
   if(cell && cell.parentElement===row && table && !table.querySelector('[colspan],[rowspan]')){
     const col=cell.cellIndex+1;
     if(col>0 && col<=128){
       const all=[...table.querySelectorAll('th[scope=col]')].filter(h=>h.closest('table')===table);
       const names=all.filter(h=>h.cellIndex+1===col);
       if(names.length===1 && eligible(names[0]) &&
          !all.some(h=>h!==names[0] && text(h.innerText)===text(names[0].innerText))){
         local.column_header=text(names[0].innerText);
         local.column=col;
       }
     }
   }
 } else {
   const owner=anchor.closest('li,[role=listitem],article,[role=article]');
   if(owner && owner!==anchor){
     const title=owner.querySelector(':scope > :is(h1,h2,h3,h4,h5,h6,[role=heading],strong,span,p)');
     if(title && eligible(title))local.item_label=text(title.innerText);
   }
 }
 if(item){
   local.position=text(item.getAttribute('aria-posinset'));
   local.set_size=text(item.getAttribute('aria-setsize'));
 }
 if(readable(legend))local.legend=text(legend.innerText);
 return local;
}""".replace("RECORD_ANCHOR", RECORD_ANCHOR)


# The same e and all related nodes must still belong to the observed document.
# No selectors or field values below come from a model or an agent command.
RELATION_IDENTITY = r"""(e,state,cache) => {
 const token=n=>{
   if(!n)return 0;
   if(!state.nodes.has(n))state.nodes.set(n,++state.next);
   return state.nodes.get(n);
 };
 const root=e.getRootNode(), keys=[];
 const form=e.form || e.closest('form');
 const owner=(RECORD_ANCHOR)(e).closest('tr,[role=row],li,[role=listitem],article,[role=article]');
 keys.push(token(owner),token(e.closest('fieldset,dialog,[role=dialog]')),token(form),token(root.host),token(e.assignedSlot));
 for(const name of ['aria-labelledby','aria-describedby','aria-controls','aria-owns','aria-errormessage','aria-activedescendant']){
   const refs=e.getAttribute(name);
   if(!refs)continue;
   if(refs.length>1024)return null;
   const ids=refs.trim().split(/\s+/).filter(Boolean);
   if(ids.length>16)return null;
   keys.push(name);
   for(const id of ids){
     // Replacing a controlled node without changing its ID is a stale binding.
     const node=root.getElementById(id);
     if(node&&root.querySelectorAll('#'+CSS.escape(id)).length!==1)return null;
     keys.push(token(node));
   }
 }
 if(e.labels){
   if(e.labels.length>16)return null;
   for(const label of e.labels)keys.push(token(label));
 }
 if(form){
   if(cache?.has(form))keys.push(cache.get(form));
   else{
     if(form.elements.length>128)return null;
     const fields=[];
     let size=0;
     for(const f of form.elements){
       const value=f.value ?? '';
       size+=value.length+String(f.name||'').length;
       if(size>16384)return null;
       fields.push([token(f),f.name,f.type,value,f.checked,f.disabled,f.required,f.readOnly,
                    f.getAttribute('formaction'),f.getAttribute('formmethod'),f.getAttribute('formtarget')]);
     }
     state.forms ||= new WeakMap();
     const signature=JSON.stringify(fields);
     let version=state.forms.get(form);
     if(!version || signature!==version.signature){
       version={signature,revision:++state.next};
       state.forms.set(form,version);
     }
     cache?.set(form,version.revision);
     keys.push(version.revision);
   }
 }
 return keys;
}""".replace("RECORD_ANCHOR", RECORD_ANCHOR)
