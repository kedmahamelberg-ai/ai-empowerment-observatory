const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
function load(site, saved = {}, path = '/') {
 const storage = new Map(Object.entries(saved)), nodes = [], listeners = {}, counts = [], historyCalls = [], footer = {appendChild(n) { nodes.push(n); }};
 const doc = { referrer:'https://chatgpt.com/c/private-view', visibilityState:'visible',cookie:'',title:'Test',head:{appendChild(n){nodes.push(n)}},body:{dataset:{},appendChild(n){nodes.push(n)}}, createElement(tag){return {tag,dataset:{},style:{},listeners:{},setAttribute(){},addEventListener(name,fn){this.listeners[name]=fn},querySelector(){return {focus(){}}}}},getElementById(id){return id==='brief-config'?{textContent:JSON.stringify({ga4_measurement_id:'G-TEST',adsense:{},is_preview:false})}:{checked:false}},querySelector(selector){return selector.startsWith('footer')?footer:null},querySelectorAll(){return []},addEventListener(name,fn){listeners[name]=fn} };
 const ctx={document:doc,location:{origin:site==='brief'?'https://brief.hamelberg-ai.com':'https://observatory.hamelberg-ai.com',hostname:site==='brief'?'brief.hamelberg-ai.com':'observatory.hamelberg-ai.com',pathname:path,search:'?signal=positive',hash:'#evidence'},navigator:{onLine:true,userAgent:'human'},localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},URL,URLSearchParams,Date,JSON,console,fetch:(url,options)=>{counts.push(JSON.parse(options.body));return Promise.resolve({ok:true})},CustomEvent:function(){},setInterval(){},history:{state:{keep:'state'},replaceState(state,title,url){historyCalls.push({state,url})}},addEventListener(name,fn){listeners[name]=fn},dispatchEvent(){},matchMedia:()=>({matches:false,addEventListener(){}}),BriefCore:{consentValid:()=>false}};ctx.window=ctx;
 vm.runInNewContext(fs.readFileSync('analytics.js','utf8'),ctx);
 const panel=nodes.find(x=>x.className==='aieo-ga-choice'),settings=nodes.find(x=>x.className==='aieo-ga-settings');
 return {ctx,panel,settings,storage,counts,historyCalls,emit(name,event={}){listeners[name]?.(event)},click(value){panel.listeners.click({target:{closest:()=>({dataset:{gaChoice:value}})}})},calls:()=>Array.from(ctx.dataLayer,a=>Array.from(a))};
}
for(const site of ['observatory']){
 test(site+': denies by default, then explicitly grants and revokes',()=>{const p=load(site);assert.equal(p.panel.hidden,false);assert.equal(p.calls().find(a=>a[0]==='consent'&&a[1]==='default')[2].analytics_storage,'denied');assert.equal(p.calls().some(a=>a[0]==='consent'&&a[2].analytics_storage==='granted'),false);p.click('granted');assert.equal(p.panel.hidden,true);assert.equal(p.storage.get('aieo-google-analytics-choice-v1'),'granted');assert.ok(p.calls().some(a=>a[0]==='consent'&&a[1]==='update'&&a[2].analytics_storage==='granted'));p.settings.listeners.click();assert.equal(p.panel.hidden,false);p.click('denied');assert.equal(p.storage.get('aieo-google-analytics-choice-v1'),'denied');assert.equal(p.calls().filter(a=>a[0]==='consent'&&a[1]==='update').at(-1)[2].analytics_storage,'denied')});
 test(site+': remembers the explicit choice without re-prompting',()=>{for(const saved of ['granted','denied']){const p=load(site,{'aieo-google-analytics-choice-v1':saved});assert.equal(p.panel.hidden,true);assert.equal(p.calls().some(a=>a[0]==='consent'&&a[1]==='update'&&a[2].analytics_storage==='granted'),saved==='granted')}});
}

test('one explicit page view and first-party counter per visible visit, without consent replay',()=>{
 const p=load('observatory');
 const config=p.calls().find(a=>a[0]==='config');
 assert.equal(config[2].send_page_view,false);
 assert.equal(p.calls().filter(a=>a[0]==='event'&&a[1]==='page_view').length,1);
 assert.equal(p.counts.length,1);
 p.emit('visibilitychange');p.emit('online');p.emit('pageshow',{persisted:false});
 assert.equal(p.counts.length,1);
 p.emit('pageshow',{persisted:true});
 assert.equal(p.counts.length,2);
 assert.equal(p.counts[1].p_source,'direct_or_unknown');
 p.click('granted');p.click('denied');p.click('granted');
 assert.equal(p.counts.length,2);
 assert.equal(p.calls().filter(a=>a[0]==='event'&&a[1]==='page_view').length,2);
 assert.equal(p.calls().filter(a=>a[0]==='config').length,1);
});
test('normalises all supported index aliases before the Google tag reads the document URL',()=>{
 for(const path of ['/edu/index','/edu/index.html','/index','/index.html']) {
  const p=load('observatory',{},path),canonical=path.startsWith('/edu/')?'/edu/':'/';
  assert.equal(p.historyCalls.length,1);
  assert.equal(p.historyCalls[0].url,canonical+'?signal=positive#evidence');
  assert.equal(p.historyCalls[0].state.keep,'state');
  assert.equal(p.calls().find(a=>a[0]==='config')[2].page_location,'https://observatory.hamelberg-ai.com'+canonical);
  assert.equal(p.counts[0].p_path,canonical);
 }
 assert.equal(load('observatory',{},'/edu/').historyCalls.length,0);
});
test('a hidden or offline cached return waits for a visible online visit',()=>{
 const p=load('observatory',{},'/edu/');
 p.ctx.document.visibilityState='hidden';p.emit('pageshow',{persisted:true});
 assert.equal(p.counts.length,1);
 p.ctx.document.visibilityState='visible';p.ctx.navigator.onLine=false;p.emit('visibilitychange');
 assert.equal(p.counts.length,1);
 p.ctx.navigator.onLine=true;p.emit('online');p.emit('visibilitychange');
 assert.equal(p.counts.length,2);
});

test('consented campaign arrivals carry source labels and only the referring origin', () => {
  const page = load('observatory');
  page.ctx.location.search = '?utm_source=linkedin&utm_medium=organic_social&utm_campaign=weekly&utm_content=name%40example.org&email=private';
  page.click('granted');
  const event = page.calls().findLast(call => call[0] === 'event' && call[2]?.campaign_source);
  assert.equal(event[2].campaign_source, 'linkedin');
  assert.equal(event[2].campaign_medium, 'organic_social');
  assert.equal(event[2].campaign_name, 'weekly');
  assert.equal(event[2].campaign_content, undefined);
  assert.equal(event[2].page_referrer, 'https://chatgpt.com');
  assert.doesNotMatch(JSON.stringify(event), /private|example.org/);
});
