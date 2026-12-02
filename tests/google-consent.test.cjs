const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
function load(site, saved = {}) {
 const storage = new Map(Object.entries(saved)), nodes = [], footer = {appendChild(n) { nodes.push(n); }};
 const doc = { visibilityState:'visible',cookie:'',title:'Test',head:{appendChild(n){nodes.push(n)}},body:{dataset:{},appendChild(n){nodes.push(n)}}, createElement(tag){return {tag,dataset:{},style:{},listeners:{},setAttribute(){},addEventListener(name,fn){this.listeners[name]=fn},querySelector(){return {focus(){}}}}},getElementById(id){return id==='brief-config'?{textContent:JSON.stringify({ga4_measurement_id:'G-TEST',adsense:{},is_preview:false})}:{checked:false}},querySelector(selector){return selector.startsWith('footer')?footer:null},querySelectorAll(){return []},addEventListener(){} };
 const ctx={document:doc,location:{origin:site==='brief'?'https://brief.hamelberg-ai.com':'https://observatory.hamelberg-ai.com',hostname:site==='brief'?'brief.hamelberg-ai.com':'observatory.hamelberg-ai.com',pathname:'/',search:''},navigator:{onLine:true,userAgent:'human'},localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},URL,URLSearchParams,Date,JSON,console,fetch:()=>Promise.resolve({ok:true}),CustomEvent:function(){},setInterval(){},addEventListener(){},dispatchEvent(){},matchMedia:()=>({matches:false,addEventListener(){}}),BriefCore:{consentValid:()=>false}};ctx.window=ctx;
 vm.runInNewContext(fs.readFileSync('analytics.js','utf8'),ctx);
 const panel=nodes.find(x=>x.className==='aieo-ga-choice'),settings=nodes.find(x=>x.className==='aieo-ga-settings');
 return {ctx,panel,settings,storage,click(value){panel.listeners.click({target:{closest:()=>({dataset:{gaChoice:value}})}})},calls:()=>Array.from(ctx.dataLayer,a=>Array.from(a))};
}
for(const site of ['observatory']){
 test(site+': denies by default, then explicitly grants and revokes',()=>{const p=load(site);assert.equal(p.panel.hidden,false);assert.equal(p.calls().find(a=>a[0]==='consent'&&a[1]==='default')[2].analytics_storage,'denied');assert.equal(p.calls().some(a=>a[0]==='consent'&&a[2].analytics_storage==='granted'),false);p.click('granted');assert.equal(p.panel.hidden,true);assert.equal(p.storage.get('aieo-google-analytics-choice-v1'),'granted');assert.ok(p.calls().some(a=>a[0]==='consent'&&a[1]==='update'&&a[2].analytics_storage==='granted'));p.settings.listeners.click();assert.equal(p.panel.hidden,false);p.click('denied');assert.equal(p.storage.get('aieo-google-analytics-choice-v1'),'denied');assert.equal(p.calls().filter(a=>a[0]==='consent'&&a[1]==='update').at(-1)[2].analytics_storage,'denied')});
 test(site+': remembers the explicit choice without re-prompting',()=>{for(const saved of ['granted','denied']){const p=load(site,{'aieo-google-analytics-choice-v1':saved});assert.equal(p.panel.hidden,true);assert.equal(p.calls().some(a=>a[0]==='consent'&&a[1]==='update'&&a[2].analytics_storage==='granted'),saved==='granted')}});
}
