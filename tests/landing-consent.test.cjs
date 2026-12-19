const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
function load(site, saved = {}, path = '/') {
 const storage = new Map(Object.entries(saved)), nodes = [], listeners = {}, counts = [], historyCalls = [], footer = {appendChild(n) { nodes.push(n); }};
 const doc = { visibilityState:'visible',cookie:'',title:'Test',head:{appendChild(n){nodes.push(n)}},body:{dataset:{},appendChild(n){nodes.push(n)}}, createElement(tag){return {tag,dataset:{},style:{},listeners:{},setAttribute(){},addEventListener(name,fn){this.listeners[name]=fn},querySelector(){return {focus(){}}}}},getElementById(id){return id==='brief-config'?{textContent:JSON.stringify({ga4_measurement_id:'G-TEST',adsense:{},is_preview:false})}:{checked:false}},querySelector(selector){return selector.startsWith('footer')?footer:null},querySelectorAll(){return []},addEventListener(name,fn){listeners[name]=fn} };
 const ctx={document:doc,location:{origin:site==='brief'?'https://brief.hamelberg-ai.com':'https://observatory.hamelberg-ai.com',hostname:site==='brief'?'brief.hamelberg-ai.com':'observatory.hamelberg-ai.com',pathname:path,search:'?signal=positive',hash:'#evidence'},navigator:{onLine:true,userAgent:'human'},localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},URL,URLSearchParams,Date,JSON,console,fetch:(url,options)=>{counts.push(JSON.parse(options.body));return Promise.resolve({ok:true})},CustomEvent:function(){},setInterval(){},history:{state:{keep:'state'},replaceState(state,title,url){historyCalls.push({state,url})}},addEventListener(name,fn){listeners[name]=fn},dispatchEvent(){},matchMedia:()=>({matches:false,addEventListener(){}}),BriefCore:{consentValid:()=>false}};ctx.window=ctx;
 vm.runInNewContext(fs.readFileSync('analytics.js','utf8'),ctx);
 const panel=nodes.find(x=>x.className==='aieo-ga-choice'),settings=nodes.find(x=>x.className==='aieo-ga-settings');
 return {ctx,panel,settings,storage,counts,historyCalls,emit(name,event={}){listeners[name]?.(event)},click(value){panel.listeners.click({target:{closest:()=>({dataset:{gaChoice:value}})}})},calls:()=>Array.from(ctx.dataLayer,a=>Array.from(a))};
}
for (const site of ['observatory']) {
 const views=p=>p.calls().filter(a=>a[0]==='event'&&a[1]==='page_view');
 test(site+' sends one page view after a choice and never repeats it on toggles',()=>{
  const p=load(site); assert.equal(views(p).length,0);
  p.click('granted'); assert.equal(views(p).length,1);
  const c=p.calls(); assert.ok(c.findIndex(a=>a[0]==='consent'&&a[1]==='update'&&a[2].analytics_storage==='granted')<c.findIndex(a=>a[0]==='event'&&a[1]==='page_view'));
  p.click('denied');p.click('granted');p.emit('pagehide');assert.equal(views(p).length,1);
 });
 test(site+' sends one denied view when declining or leaving undecided',()=>{
  let p=load(site);p.click('denied');p.emit('pagehide');assert.equal(views(p).length,1);
  p=load(site);p.emit('pagehide');p.emit('pagehide');assert.equal(views(p).length,1);p.click('granted');assert.equal(views(p).length,1);
 });
 test(site+' immediately counts saved choices and cached returns once',()=>{
  for(const choice of ['granted','denied']){const p=load(site,{'aieo-google-analytics-choice-v1':choice});assert.equal(views(p).length,1);p.emit('pagehide');p.emit('pageshow',{persisted:true});p.emit('visibilitychange');assert.equal(views(p).length,2);p.click(choice==='granted'?'denied':'granted');assert.equal(views(p).length,2)}
 });
}

