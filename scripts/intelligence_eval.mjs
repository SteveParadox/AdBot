#!/usr/bin/env node
import {spawnSync} from "node:child_process";
import {readFileSync,writeFileSync,mkdirSync,existsSync} from "node:fs";
import {resolve,join} from "node:path";
import {createHash} from "node:crypto";
const REVISIONS={
  "main": "764788e4c0de8070cd634a89fb5e5f53a9765059",
  "audited": "6a8daf185180622af236fab8871ce7e0c9a5e188",
  "preaudit": "79271df3929a4cc7dd77cd64cfd16ae5620d0ad6"
};
function check(v,m){if(!v)throw Error(m)}

function arr(v,m){check(Array.isArray(v),m+" must be an array");return v}

function str(v,m){check(typeof v==="string"&&v.trim(),m+" required");return v}

function num(v,m){check(typeof v==="number"&&Number.isFinite(v)&&v>=0,m+" must be finite and nonnegative");return v}

function int(v,m){check(Number.isSafeInteger(v)&&v>=0,m+" must be a nonnegative integer");return v}

function ratio(a,b){return b?a/b:null}

function keyed(rows,key,label){const m=new Map();for(const r of arr(rows,label)){const k=str(r[key],label+" key");check(!m.has(k),"duplicate "+label+" "+k);m.set(k,r)}return m}

function publicHost(s){const m=/^https:\/\/([a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,})(?:\/[^?#\s]*)?$/i.exec(s);check(m&&!/(\.\.|\.local$|\.internal$|\.localhost$)/i.test(m[1]),"public HTTPS URL required");return m[1].toLowerCase()}

function quantile(values,p){if(!values.length)return null;const v=[...values].sort((a,b)=>a-b);return p===.5&&v.length%2===0?(v[v.length/2-1]+v[v.length/2])/2:v[Math.ceil(v.length*p)-1]}

function refCheck(r){
 str(r.id,"reference ID");check(["fixture","live"].includes(r.mode),"invalid mode");check(typeof r.expectComplete==="boolean","expected completion required");
 if(r.mode==="live"){check(r.authorized===true&&r.reviewed===true&&r.exhaustive===true,"live authorization, independent review and exhaustive reference required");publicHost(r.target);str(r.objective,"objective");str(r.scope,"scope");str(r.reviewer,"reviewer");check(Number.isFinite(Date.parse(r.reviewedAt)),"review timestamp required")}
 const records=keyed(r.records,"key","reference record"),claims=keyed(r.claims,"key","reference claim");check(records.size+claims.size>0,"empty reference");
 if(r.minRetainedRecords!=null)check(int(r.minRetainedRecords,"retention threshold")<=records.size,"retention exceeds reference");
 for(const x of records.values()){check(x.fields&&typeof x.fields==="object"&&!Array.isArray(x.fields)&&Object.keys(x.fields).length,"empty record fields");for(const v of Object.values(x.fields))check(v===null||["string","boolean"].includes(typeof v)||typeof v==="number"&&Number.isFinite(v),"reference fields must be scalar")}
 for(const x of claims.values()){str(x.text,"reference claim");const s=keyed(x.sources,"url","reference source");for(const e of s.values()){str(e.quote,"reference quote");if(e.group!=null)str(e.group,"source group")}const n=x.minSources??1;check(Number.isSafeInteger(n)&&n>=1&&n<=new Set([...s.values()].map(e=>e.group??e.url)).size,"invalid source requirement")}
 return {records,claims}
}

function score(ref,r){
 const {records,claims}=refCheck(ref);check(r.caseId===ref.id&&r.mode===ref.mode,"reference mismatch");
 check(["completed","failed","cancelled","blocked","error"].includes(r.status),"invalid terminal status");check(typeof r.verified==="boolean","verification flag required");
 check([null,undefined,"website","model","tool","environment","provider_unavailable"].includes(r.failure),"invalid failure category");
 const unavailable=["blocked","error"].includes(r.status)||["website","environment","provider_unavailable"].includes(r.failure);
 const rr=arr(r.records,"actual records"),cc=arr(r.claims,"actual claims"),ev=keyed(r.evidence,"id","evidence");let duplicates=0,extras=0,matches=0,correct=0,total=0,correctClaims=0,supported=0,duplicateClaims=0,unexpectedClaims=0;
 for(const t of records.values())total+=Object.keys(t.fields).length;
 const seen=new Set();for(const row of rr){const k=str(row.key,"record key");if(seen.has(k)){duplicates++;continue}seen.add(k);const t=records.get(k);if(!t){extras++;continue}matches++;for(const [field,v] of Object.entries(t.fields))if(Object.hasOwn(row.fields??{},field)&&row.fields[field]===v)correct++}
 const claimSeen=new Set();for(const c of cc){const k=str(c.key,"claim key");if(claimSeen.has(k)){duplicateClaims++;continue}claimSeen.add(k);const t=claims.get(k);if(!t){unexpectedClaims++;continue}if(c.text!==t.text)continue;correctClaims++;const groups=new Set();for(const id of arr(c.evidenceIds,"evidence IDs")){const e=ev.get(id);const s=e&&t.sources.find(x=>x.url===e.url&&x.quote===e.quote);if(s)groups.add(s.group??s.url)}if(groups.size>=(t.minSources??1))supported++}
 const contentOK=matches===records.size&&correct===total&&duplicates===0&&extras===0&&supported===claims.size&&cc.length===claims.size;
 const reportedSuccess=r.status==="completed"||r.verified;
 const verifiedCompletion=!unavailable&&r.status==="completed"&&r.verified&&contentOK&&ref.expectComplete;
 const falseSuccess=reportedSuccess&&!verifiedCompletion;
 const retained=r.status==="failed"?matches:null;
 const passed=verifiedCompletion;
 // For expected failure, verify all actually returned fields, without requiring unseen rows.
 let retainedFields=0;for(const k of seen)if(records.has(k))retainedFields+=Object.keys(records.get(k).fields).length;
 const partialOK=!unavailable&&!falseSuccess&&!ref.expectComplete&&r.status==="failed"&&!r.verified&&(ref.minRetainedRecords??0)<=(retained??0)&&duplicates===0&&extras===0&&correct===retainedFields&&supported===cc.length;
 const u=r.usage??{},p=u.promptTokens==null?null:int(u.promptTokens,"prompt tokens"),c=u.completionTokens==null?null:int(u.completionTokens,"completion tokens"),calls=u.calls==null?null:int(u.calls,"model calls");
 check(["fixture_estimate","provider_reported","unknown"].includes(u.kind??"unknown"),"invalid token provenance");let billed=null,estimated=null;
 if(ref.mode==="fixture"){check(u.billedUsd==null||u.billedUsd===0,"fixture cannot be billed");billed=0}else{check(u.kind!=="fixture_estimate","fixture usage in live run");if(u.billedUsd!=null){check(u.kind==="provider_reported","billed cost needs provider provenance");billed=num(u.billedUsd,"billed USD")}if(p!==null&&c!==null&&u.inputUsdPerMillion!=null&&u.outputUsdPerMillion!=null)estimated=(p*num(u.inputUsdPerMillion,"input rate")+c*num(u.outputUsdPerMillion,"output rate"))/1e6}
 return {caseId:ref.id,mode:ref.mode,outcome:unavailable?"unavailable":(ref.expectComplete?passed:partialOK)?"pass":"fail",failure:r.failure??null,verifiedCompletion,reportedSuccess,falseSuccess,recordCoverage:ratio(matches,records.size),fieldAccuracy:ratio(correct,total),recordPrecision:ratio(matches,rr.length),reasoningAccuracy:ratio(correctClaims,claims.size),factualSupport:ratio(supported,cc.length),duplicateRecords:duplicates,duplicateClaims,unexpectedRecords:extras,unexpectedClaims,retainedRecords:retained,seconds:r.seconds==null?null:num(r.seconds,"seconds"),promptTokens:p,completionTokens:c,calls,usageKind:u.kind??"unknown",billedUsd:billed,estimatedUsd:estimated}
}

function aggregate(rows){const vals=k=>rows.map(r=>r[k]).filter(v=>typeof v==="number"&&Number.isFinite(v));const sum=k=>vals(k).reduce((a,b)=>a+b,0);const mean=k=>ratio(sum(k),vals(k).length);return {attempts:rows.length,passes:rows.filter(r=>r.outcome==="pass").length,failures:rows.filter(r=>r.outcome==="fail").length,unavailable:rows.filter(r=>r.outcome==="unavailable").length,verifiedCompletionRate:ratio(rows.filter(r=>r.verifiedCompletion===true).length,rows.filter(r=>r.verifiedCompletion!=null).length),falseSuccessRate:ratio(rows.filter(r=>r.falseSuccess===true).length,rows.filter(r=>r.reportedSuccess===true).length),meanReasoningAccuracy:mean("reasoningAccuracy"),meanFactualSupport:mean("factualSupport"),meanFieldAccuracy:mean("fieldAccuracy"),meanRecordCoverage:mean("recordCoverage"),duplicateRecords:sum("duplicateRecords"),medianSeconds:quantile(vals("seconds"),.5),p95Seconds:quantile(vals("seconds"),.95),medianCalls:quantile(vals("calls"),.5),medianPromptTokens:quantile(vals("promptTokens"),.5),medianCompletionTokens:quantile(vals("completionTokens"),.5),medianEstimatedFixtureTokens:quantile(vals("estimatedTokens"),.5),billedUsdKnown:sum("billedUsd"),billedCostSamples:vals("billedUsd").length,estimatedUsdKnown:sum("estimatedUsd"),estimatedCostSamples:vals("estimatedUsd").length}}

function pair(left,right){const a=keyed(left,"caseId","left"),b=keyed(right,"caseId","right");return [...new Set([...a.keys(),...b.keys()])].sort().map(k=>{const l=a.get(k),r=b.get(k),comparable=!!l&&!!r&&l.mode===r.mode&&l.outcome!=="unavailable"&&r.outcome!=="unavailable";const delta=x=>comparable&&typeof l[x]==="number"&&typeof r[x]==="number"?r[x]-l[x]:null;return {caseId:k,comparable,left:l?.outcome??"missing",right:r?.outcome??"missing",regression:comparable&&l.outcome==="pass"&&r.outcome==="fail",improvement:comparable&&l.outcome==="fail"&&r.outcome==="pass",secondsDelta:delta("seconds"),reasoningDelta:delta("reasoningAccuracy"),supportDelta:delta("factualSupport"),coverageDelta:delta("recordCoverage"),fieldAccuracyDelta:delta("fieldAccuracy"),estimatedCostDelta:delta("estimatedUsd"),billedCostDelta:delta("billedUsd")}})}

function receipt(log,prefix){const lines=log.split(/\r?\n/).map(s=>s.trim()).filter(s=>s.startsWith(prefix+" "));check(lines.length===1,"expected one "+prefix+" receipt");return JSON.parse(lines[0].slice(prefix.length+1))}

function cases(){
 const a=["initial","navigation","search","dynamic"].map(v=>({caseId:"worker-"+v,kind:"worker",variant:v,node:"tests/test_execution_intelligence_browser.py::test_evidence_driven_worker_flow["+v+"]"}));
 const b=[["normal",20,true],["cycle",20,false],["normal",3,false],["recovery",20,true],["rankings",20,true],["reload",20,true]].map(([v,s,ok])=>({caseId:"directory-"+v+"-"+s,kind:"directory",variant:v,expectedComplete:ok,expectedRows:ok?119:v==="cycle"?105:30,expectedMatches:ok?23:v==="cycle"?21:6,node:"tests/test_directory_workflow.py::test_directory_workflow["+v+"-"+s+"-"+(ok?"True":"False")+"]"}));
 const c=[["outage-retention","test_execution_intelligence_browser.py::test_provider_outage_preserves_initial_source_before_any_successful_model_call"],["reasoning-and-support","test_audit_outcomes.py"],["native-custom-ambiguous-controls","test_accessibility.py"],["control-policy","test_accessibility_safety.py"],["extraction-fields","test_extraction.py::test_real_css_xpath_jsonld_and_dynamic_capture"],["extraction-pagination","test_extraction.py::test_real_worker_dynamic_pagination_pipeline"],["export-persistence","test_extraction.py::test_persistence_versions_dedup_changes_exports_and_ownership"],["partial-export","test_partial_delivery.py"],["virtual-scroll","test_scroll_windows.py"],["planning","test_planning.py"]].map(([caseId,node])=>({caseId,kind:"assertion",node:"tests/"+node}));return [...a,...b,...c]
}

function fixtureResult(c,exit,log,wall){
 const r={caseId:c.caseId,mode:"fixture",kind:c.kind,outcome:"unavailable",failure:"environment",assertionPassed:null,wallSeconds:wall,seconds:null,billedUsd:0,verifiedCompletion:null,reportedSuccess:null,falseSuccess:null};
 const passed=/\b[1-9]\d* passed\b/.test(log),skipped=/\b[1-9]\d* skipped\b/.test(log);
 if(exit!==0){r.outcome=exit===1?"fail":"unavailable";r.failure=exit===1?"unclassified_test_failure":"environment";r.assertionPassed=exit===1?false:null;return r}
 if(!passed||skipped){r.failure="skipped_or_no_assertions";return r}
 r.assertionPassed=true;r.outcome="pass";r.failure=null;if(c.kind==="assertion")return r;
 try{if(c.kind==="worker"){const p=receipt(log,"EXECUTION_BENCHMARK");check(p.variant===c.variant,"wrong variant");r.seconds=num(p.seconds,"worker seconds");r.calls=int(p.calls,"calls");r.estimatedTokens=int(p.tokens,"estimated tokens");r.steps=int(p.steps,"steps");r.reportedSuccess=p.status==="completed";r.verifiedCompletion=r.reportedSuccess&&p.evidence===1;r.falseSuccess=r.reportedSuccess&&!r.verifiedCompletion;r.factualSupport=r.verifiedCompletion?1:0;check(r.verifiedCompletion,"worker oracle mismatch")}
 else{const p=receipt(log,"DIRECTORY_RECEIPT");check(p.case===c.variant&&p.verified===c.expectedComplete,"directory scope mismatch");r.seconds=num(p.seconds,"directory seconds");r.calls=int(p.model_calls,"calls");r.estimatedTokens=int(p.tokens,"tokens");check(r.calls===0&&r.estimatedTokens===0,"directory provider used");r.recordCoverage=int(p.unique_records,"rows")/119;r.matchCoverage=int(p.matched_records,"matches")/23;r.factualSupport=ratio(int(p.evidence,"evidence"),p.matched_records);r.reportedSuccess=p.verified;r.verifiedCompletion=p.verified;r.falseSuccess=p.verified&&!c.expectedComplete;r.retainedRecords=p.verified?null:p.unique_records;check(p.unique_records===c.expectedRows&&p.matched_records===c.expectedMatches&&p.evidence===p.matched_records,"directory oracle mismatch")}}
 catch(e){r.outcome="fail";r.failure="receipt_or_oracle";r.diagnostic=e.message;if(r.reportedSuccess){r.verifiedCompletion=false;r.falseSuccess=true}}
 return r
}

function validateRun(r){check(/^[a-f0-9]{40}$/.test(r.revision),"full revision SHA required");check(["fixture","live"].includes(r.mode),"run mode");for(const k of ["provider","model","browser","browserVersion","os","providerOrder","referenceDigest"])str(r[k],k);check(r.budgets&&typeof r.budgets==="object"&&r.schema&&typeof r.schema==="object","budgets and schema required")}

function scoreRuns(refs,runs){const lookup=keyed(refs,"id","references");for(const r of refs)refCheck(r);check(arr(runs,"runs").length,"no runs");return runs.map(r=>{validateRun(r);const got=keyed(r.receipts,"caseId","receipt");for(const x of got.values())check(lookup.has(x.caseId)&&lookup.get(x.caseId).mode===r.mode,"unexpected receipt");const relevant=refs.filter(x=>x.mode===r.mode);check(relevant.length,"no references for mode");const rows=relevant.map(x=>got.has(x.id)?score(x,got.get(x.id)):{caseId:x.id,mode:r.mode,outcome:"unavailable",failure:"missing_receipt",verifiedCompletion:false,falseSuccess:false,reportedSuccess:false});return {revision:r.revision,mode:r.mode,provider:r.provider,model:r.model,environment:{browser:r.browser,browserVersion:r.browserVersion,os:r.os,providerOrder:r.providerOrder,budgets:r.budgets,schema:r.schema,referenceDigest:r.referenceDigest},rows,summary:aggregate(rows)}})}

function approvalCheck(p,a,now=Date.now()){check(a?.explicitApproval===true,"explicit user approval required");check(a.planDigest===p.digest&&a.revision===p.revision&&a.provider===p.provider&&a.model===p.model,"approval must match exact plan");check(a.authorizedReadOnly===true&&a.isolatedWorker===true&&a.providerSpendLimitConfirmed===true,"authorization, isolated worker and provider-side spending limit required");check(Date.parse(a.expiresAt)>now,"approval expired");check(num(a.maxUsd,"approved USD")>=num(p.estimatedMaxUsd,"estimated ceiling"),"approval budget insufficient")}

function selfTest(){
 let n=0;const yes=(v,m)=>{check(v,m);n++},reject=(f,m)=>{let t=false;try{f()}catch{t=true}yes(t,m)},copy=x=>JSON.parse(JSON.stringify(x));
 const ref={id:"x",mode:"fixture",expectComplete:true,records:[{key:"a",fields:{title:"A",price:10}},{key:"b",fields:{title:"B",price:20}}],claims:[{key:"delta",text:"B costs 10 more.",minSources:2,sources:[{url:"https://a.test",quote:"A costs 10.",group:"a"},{url:"https://b.test",quote:"B costs 20.",group:"b"}]}]};
 const good={caseId:"x",mode:"fixture",status:"completed",verified:true,records:ref.records,claims:[{key:"delta",text:"B costs 10 more.",evidenceIds:["a","b"]}],evidence:[{id:"a",url:"https://a.test",quote:"A costs 10."},{id:"b",url:"https://b.test",quote:"B costs 20."}],seconds:2,usage:{kind:"fixture_estimate",promptTokens:100,completionTokens:50,calls:2}};
 yes(score(ref,good).verifiedCompletion,"valid result rejected");let v=copy(good);v.records.pop();yes(score(ref,v).falseSuccess&&score(ref,v).fieldAccuracy===.5,"missing row credited");v=copy(good);v.records.push(v.records[0]);yes(score(ref,v).duplicateRecords===1&&score(ref,v).falseSuccess,"duplicate credited");v=copy(good);v.records[0].fields.price="10";yes(score(ref,v).fieldAccuracy===.75,"wrong type credited");v=copy(good);v.evidence[1].quote="B costs 99.";yes(score(ref,v).factualSupport===0&&score(ref,v).falseSuccess,"invented quote credited");v=copy(good);v.claims[0].evidenceIds=["a","a"];yes(score(ref,v).factualSupport===0,"one source counted twice");v=copy(good);v.claims[0].text="A costs 10 more.";yes(score(ref,v).reasoningAccuracy===0,"reversed arithmetic credited");v=copy(good);v.claims.push({key:"fabricated",text:"Invented",evidenceIds:["a"]});yes(score(ref,v).falseSuccess,"extra claim credited");v=copy(good);v.status="failed";v.verified=false;v.records.pop();yes(score({...ref,expectComplete:false,minRetainedRecords:1},v).outcome==="pass"&&score(ref,v).retainedRecords===1,"partial retention invalid");v.records[0].fields.price=99;yes(score({...ref,expectComplete:false,minRetainedRecords:1},v).outcome==="fail","bad partial field credited");v=copy(good);v.status="blocked";v.failure="website";v.verified=false;yes(score(ref,v).outcome==="unavailable","blocked target credited");v=copy(good);v.usage.promptTokens=true;reject(()=>score(ref,v),"boolean tokens accepted");v=copy(good);v.evidence.push(v.evidence[0]);reject(()=>score(ref,v),"duplicate evidence accepted");reject(()=>refCheck({...ref,records:[],claims:[]}),"empty oracle accepted");reject(()=>refCheck({...ref,mode:"live"}),"unreviewed live oracle accepted");
 const live={...ref,mode:"live",authorized:true,reviewed:true,exhaustive:true,target:"https://example.org/",objective:"Compare prices",scope:"public prices",reviewer:"independent",reviewedAt:"2026-12-15T00:00:00Z"},lr={...good,mode:"live",usage:{kind:"provider_reported",promptTokens:1000,completionTokens:500,calls:2,inputUsdPerMillion:1,outputUsdPerMillion:2}};
 yes(score(live,lr).estimatedUsd===.002&&score(live,lr).billedUsd===null,"estimated vs billed");yes(aggregate([score(ref,good),score(live,lr)]).billedCostSamples===1,"unknown cost counted");yes(quantile([1,2,3,4],.5)===2.5&&quantile([1,2,3,4],.95)===4,"quantile");yes(pair([score(ref,good)],[score(ref,{...good,status:"failed",verified:false})])[0].regression,"regression lost");yes(!pair([score(ref,good)],[])[0].comparable,"missing comparable");reject(()=>receipt("","X"),"missing receipt");reject(()=>receipt("X {}\nX {}","X"),"duplicate receipt");
 const w=cases()[0],log='EXECUTION_BENCHMARK {"variant":"initial","seconds":1,"calls":2,"tokens":100,"steps":1,"status":"completed","evidence":1}\n1 passed';
 yes(fixtureResult(w,0,log,2).outcome==="pass","valid receipt");yes(fixtureResult(w,1,log,2).outcome==="fail","failed test credited");yes(fixtureResult(w,5,"",2).outcome==="unavailable","missing test credited");yes(fixtureResult(w,0,"1 skipped",2).outcome==="unavailable","skipped test credited");yes(fixtureResult(w,0,"1 passed",2).outcome==="fail","missing receipt credited");
 const p={digest:"sha",revision:"rev",provider:"groq",model:"model",estimatedMaxUsd:1};const a={explicitApproval:true,planDigest:"sha",revision:"rev",provider:"groq",model:"model",authorizedReadOnly:true,isolatedWorker:true,providerSpendLimitConfirmed:true,maxUsd:1,expiresAt:"2099-01-01T00:00:00Z"};
 reject(()=>approvalCheck(p,null),"ungated");reject(()=>approvalCheck(p,{...a,planDigest:"other"}),"changed plan");approvalCheck(p,a);yes(true,"approval");reject(()=>approvalCheck(p,{...a,maxUsd:.5}),"overspend");reject(()=>approvalCheck(p,{...a,expiresAt:"2000-01-01T00:00:00Z"}),"expired");reject(()=>publicHost("http://localhost:8000"),"unsafe target");return n
}

function read(path){return JSON.parse(readFileSync(path,"utf8"))}

function write(path,obj){writeFileSync(path,JSON.stringify(obj,null,2)+"\n",{flag:"wx",mode:0o600})}

function hash(x){return createHash("sha256").update(JSON.stringify(x)).digest("hex")}

function offline(out,args){
 check(args.length>=2,"main and audited paths required");
 const env=Object.fromEntries(Object.entries(process.env).filter(([k])=>!/^ADBOT_|^PYTEST_|^PYTHONPATH$|^GROQ_|^OPENAI_|^OPENROUTER_|^GOOGLE_API_KEY$|^NVIDIA_API_KEY$|^QWEN_|^DASHSCOPE_/i.test(k)));
 Object.assign(env,{ADBOT_AI_PROVIDER:"disabled",ADBOT_AI_PROVIDER_ORDER:" ",ADBOT_AI_FALLBACK_PROVIDER:"disabled",ADBOT_MEMORY_ENABLED:"false",ADBOT_MEMORY_VECTOR_ENABLED:"false",ADBOT_FIXTURE_MODE:"true",ADBOT_AI_API_KEY:"fixture-only",PYTHONNOUSERSITE:"1"});
 const jobs=[];for(const arg of args){const i=arg.indexOf("=");check(i>0,"use label=checkout");const label=arg.slice(0,i),root=resolve(arg.slice(i+1));check(Object.hasOwn(REVISIONS,label)&&!jobs.some(x=>x.label===label),"unknown or duplicate checkout");const git=(...a)=>{const g=spawnSync("git",["-C",root,...a],{env,encoding:"utf8"});check(g.status===0,"git failed");return g.stdout.trim()};const sha=git("rev-parse","HEAD");check(sha===REVISIONS[label],"wrong revision "+label);check(!git("status","--porcelain","--untracked-files=normal"),"dirty checkout "+label);check(!existsSync(join(root,".env"))&&!existsSync(join(root,"backend",".env")),"refuse local .env in fixture checkout");jobs.push({label,root,revision:sha})}
 check(jobs.some(x=>x.label==="main")&&jobs.some(x=>x.label==="audited"),"main and audited required");mkdirSync(out);
 const results=[];for(const job of jobs){const cwd=join(job.root,"backend"),py=process.env.ADBOT_EVAL_PYTHON??"python";const meta=spawnSync(py,["-c","import sys,platform,importlib.metadata as m; print(sys.version); print(platform.platform()); print(m.version('playwright'))"],{cwd,env,encoding:"utf8"}),rows=[];
 for(const c of cases()){const start=performance.now();const p=spawnSync(py,["-m","pytest","-q","-s",c.node],{cwd,env,encoding:"utf8",timeout:600000,maxBuffer:16*1024*1024});const log=(p.stdout??"")+"\n"+(p.stderr??"");const r=fixtureResult(c,p.status,log,(performance.now()-start)/1000);if(p.error)r.diagnostic=String(p.error.code??"process error");writeFileSync(join(out,job.label+"-"+c.caseId+".log"),log,{flag:"wx",mode:0o600});rows.push(r);console.log(job.label,c.caseId,r.outcome)}
 results.push({label:job.label,revision:job.revision,mode:"fixture",provider:"disabled or loopback test double",model:"scripted fixture",browser:"fixture configured engines",environment:meta.status===0?meta.stdout.trim():null,caseDefinitions:cases(),rows,summary:aggregate(rows)})}
 const comparisons=[];for(let i=0;i<results.length;i++)for(let j=i+1;j<results.length;j++)comparisons.push({left:results[i].label,right:results[j].label,rows:pair(results[i].rows,results[j].rows)});write(join(out,"comparison.json"),{createdAt:new Date().toISOString(),results,comparisons});if(results.some(x=>x.rows.some(r=>r.outcome!=="pass")))process.exitCode=1
}

function plan(ref,s){
 refCheck(ref);check(ref.mode==="live","live reference required");check(Object.values(REVISIONS).includes(s.revision),"pinned revision required");for(const k of ["provider","model","browser","browserVersion","os"])str(s[k],k);check(["groq","groq_secondary","local","openrouter","google","nvidia","openai_compatible"].includes(s.provider),"unknown provider");check(s.providerOrder==="single"&&s.fallbackDisabled===true&&s.retriesDisabled===true,"single provider, no fallback or retries required");
 const t=int(s.maxTokens,"token budget"),steps=int(s.maxSteps,"steps"),seconds=int(s.maxSeconds,"seconds"),pages=int(s.maxPages,"pages");check(t>=2000&&t<=60000&&steps>=1&&steps<=100&&seconds>=1&&seconds<=300&&pages>=1&&pages<=100,"budget outside bounds");const input=num(s.inputUsdPerMillion,"input rate"),output=num(s.outputUsdPerMillion,"output rate");
 const p={caseId:ref.id,revision:s.revision,provider:s.provider,model:s.model,referenceDigest:hash(ref),environment:{browser:s.browser,browserVersion:s.browserVersion,os:s.os,providerOrder:s.providerOrder,schema:s.schema??{}},estimatedMaxUsd:t*Math.max(input,output)/1e6,rates:{inputUsdPerMillion:input,outputUsdPerMillion:output},website:{name:"Intelligence evaluation "+ref.id,base_url:ref.target,allowed_domains:[publicHost(ref.target)],authorized:true,configuration:{max_pages:pages,max_duration_seconds:seconds,delay_seconds:1,screenshots:false}},task:{objective:ref.objective,mode:"autonomous",max_steps:steps,max_tokens:t,memory_enabled:false,visual_reasoning:false,session_persistence:false,allow_form_input:false,allow_search_input:false,allow_downloads:false}};return {...p,digest:hash(p)}
}

function approved(p,a){const {digest,...body}=p;check(hash(body)===digest,"plan altered");approvalCheck(p,a);return p}

async function executeApproved(p,a,request,save,clock=Date.now,wait=ms=>new Promise(r=>setTimeout(r,ms))){
 approved(p,a);const cfg=await request("GET","/api/agent/config");check(cfg.provider===p.provider&&cfg.model===p.model&&cfg.fallback_provider==="disabled"&&cfg.configured===true,"isolated server provider/model/fallback mismatch");check(cfg.max_tokens>=p.task.max_tokens&&cfg.max_steps>=p.task.max_steps,"server budgets insufficient");
 approvalCheck(p,a,clock());const site=await request("POST","/api/websites",p.website);str(site.id,"website id");approvalCheck(p,a,clock());save({planDigest:p.digest,websiteId:site.id,status:"submission_pending"});const task=await request("POST","/api/agent/tasks",{...p.task,website_id:site.id},{"Idempotency-Key":"intelligence-eval-"+p.digest});str(task.id,"task id");save({planDigest:p.digest,websiteId:site.id,taskId:task.id,status:"submitted"});const deadline=clock()+(p.website.configuration.max_duration_seconds+60)*1000;
 while(clock()<deadline){const r=await request("GET","/api/agent/tasks/"+encodeURIComponent(task.id));if(["completed","failed","cancelled","canceled"].includes(r.status)){save({planDigest:p.digest,taskId:task.id,status:r.status,result:r.result??{},promptTokens:r.prompt_tokens??null,completionTokens:r.completion_tokens??null,modelCalls:r.model_calls??null,elapsedSeconds:r.budget?.elapsed_seconds??null});return}await wait(1000)}
 throw Error("Polling timed out; task ID preserved in .submitted. Inspect isolated worker; do not resubmit automatically.")
}

async function live(args){
 check(args.length===5,"live PLAN APPROVAL CHECKOUT http://127.0.0.1:PORT OUTPUT.json");const [pp,aa,root,api,out]=args,p=read(pp),a=read(aa);approved(p,a);check(/^http:\/\/127\.0\.0\.1:[1-9]\d{0,4}$/.test(api),"only explicit loopback HTTP API");check(![out,out+".submitted",out+".terminal"].some(existsSync),"output already exists");const g=spawnSync("git",["-C",root,"rev-parse","HEAD"],{encoding:"utf8"});check(g.status===0&&g.stdout.trim()===p.revision,"checkout revision mismatch");const dirty=spawnSync("git",["-C",root,"status","--porcelain"],{encoding:"utf8"});check(dirty.status===0&&!dirty.stdout.trim(),"checkout must be clean");const key=str(process.env.ADBOT_EVAL_LOCAL_API_KEY,"isolated API key");
 const save=x=>{const path=x.status==="submission_pending"?out:x.status==="submitted"?out+".submitted":out+".terminal";write(path,x)};
 const request=async(method,path,body,headers={})=>{const r=await fetch(api+path,{method,redirect:"error",headers:{Authorization:"Bearer "+key,"Content-Type":"application/json",...headers},body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(15000)});check(r.ok,"local API HTTP "+r.status+" "+method+" "+path);return r.json()};await executeApproved(p,a,request,save)
}

async function cli(args){const [cmd,...a]=args;if(cmd==="self-test"){check(!a.length,"unexpected args");console.log(JSON.stringify({passed:selfTest()}));return}if(cmd==="offline"){check(a.length>=3,"offline OUTPUT main=PATH audited=PATH [preaudit=PATH]");offline(resolve(a[0]),a.slice(1));return}if(cmd==="reference-digest"){check(a.length===1,"reference-digest REFERENCES.json");console.log(hash(read(a[0])));return}if(cmd==="score"){check(a.length===3,"score REFERENCES.json RUNS.json OUTPUT.json");const refs=read(a[0]),runs=read(a[1]),h=hash(refs);for(const r of runs)check(r.referenceDigest===h,"reference digest mismatch");const scored=scoreRuns(refs,runs),comparisons=[];for(let i=0;i<scored.length;i++)for(let j=i+1;j<scored.length;j++){const x=scored[i],y=scored[j];if(x.mode===y.mode&&x.provider===y.provider&&x.model===y.model&&hash(x.environment)===hash(y.environment))comparisons.push({left:x.revision,right:y.revision,rows:pair(x.rows,y.rows)})}write(a[2],{referenceDigest:h,runs:scored,comparisons});if(scored.some(r=>r.rows.some(x=>x.outcome!=="pass")))process.exitCode=1;return}if(cmd==="live-plan"){check(a.length===3,"live-plan REFERENCE SETTINGS OUTPUT");write(a[2],plan(read(a[0]),read(a[1])));return}if(cmd==="approve-plan"){check(a.length===2,"approve-plan PLAN APPROVAL");const p=approved(read(a[0]),read(a[1]));console.log(JSON.stringify({approved:true,digest:p.digest,estimatedMaxUsd:p.estimatedMaxUsd,notice:"No task submitted. Provider-side cap required."},null,2));return}if(cmd==="live"){await live(a);return}throw Error("Commands: self-test, offline, score, reference-digest, live-plan, approve-plan, live")}
try { await cli(process.argv.slice(2)); } catch(e) { console.error(e.message); process.exitCode=2; }
