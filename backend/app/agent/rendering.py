"""Bounded browser visibility checks shared by evidence, controls and confirmations."""

# Use the same conservative test for the cache stamp and evidence itself.
# checkVisibility() alone accepts zero-area boxes and transparent glyphs.
# Unknown clip geometry cannot prove that the underlying text was rendered.
PAINTED_EVIDENCE = r"""
 const paintBounds=new WeakMap(),paintedNodes=new WeakMap();
 const bounds=(node,depth=0)=>{
   if(!node)return [-Infinity,-Infinity,Infinity,Infinity];
   if(paintBounds.has(node))return paintBounds.get(node);
   if(depth>=64)return null;
   const parent=node.parentElement || node.getRootNode().host;
   let area=bounds(parent,depth+1);
   if(area){
     const s=getComputedStyle(node);
     if(s.contentVisibility==='hidden'||(s.clipPath&&s.clipPath!=='none')||(s.clip&&s.clip!=='auto')||
        /\bopacity\(0(?:\.0+)?%?\)/i.test(s.filter))area=null;
     else{
       const x=/^(?:hidden|clip)$/.test(s.overflowX),y=/^(?:hidden|clip)$/.test(s.overflowY);
       if(x||y){
         const r=node.getBoundingClientRect();
         area=[x?Math.max(r.left,area[0]):area[0],y?Math.max(r.top,area[1]):area[1],
               x?Math.min(r.right,area[2]):area[2],y?Math.min(r.bottom,area[3]):area[3]];
       }
     }
   }
   paintBounds.set(node,area);
   return area;
 };
 const painted=e=>{
   if(paintedNodes.has(e))return paintedNodes.get(e);
   const area=e.checkVisibility({checkOpacity:true,opacityProperty:true,
     checkVisibilityCSS:true,visibilityProperty:true})&&bounds(e);
   let ok=false;
   if(area){
     const box=e.getBoundingClientRect(),style=getComputedStyle(e);
     const ink=style.webkitTextFillColor||style.color;
     ok=Math.min(box.right,area[2])>Math.max(box.left,area[0]) &&
        Math.min(box.bottom,area[3])>Math.max(box.top,area[1]) && parseFloat(style.fontSize)>0 &&
        !/^(?:transparent|rgba\([^)]*,\s*0(?:\.0+)?\)|.*\/\s*0(?:\.0+)?%?\))$/i.test(ink);
   }
   paintedNodes.set(e,ok);
   return ok;
 };
"""


# Search labels must agree with their visible words. Accessible control names
# can omit decorative icons, while hidden label text cannot identify a target.
PAINTED_LABEL = PAINTED_EVIDENCE + r"""
 const paintedLabel=(node,allowDecorations=false)=>{
   if(!painted(node))return false;
   const descendants=node.querySelectorAll('*');
   if(descendants.length>64)return false;
   for(const n of descendants){
     if(!n.innerText?.trim()||!n.getClientRects().length)continue;
     if(allowDecorations&&n.closest('[aria-hidden=true]'))continue;
     if(!painted(n)||n.closest('[hidden],[inert],[aria-hidden=true]'))return false;
   }
   return true;
 };
"""
