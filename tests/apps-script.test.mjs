import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import fs from 'node:fs';
const source=fs.readFileSync(new URL('../google-apps-script/Code.gs',import.meta.url),'utf8');
function harness(){let rows=[['Program ID','Wallet','Registered at UTC','Consent version']],config=JSON.parse(fs.readFileSync(new URL('./fixtures/config.json',import.meta.url),'utf8'));config.registrationsEnabled=true;let locked=false;const cache=new Map();const sheet={getLastRow:()=>rows.length,getRange:(row,col,n)=>({getValues:()=>rows.slice(row-1,row-1+n)}),appendRow:r=>rows.push(r)};const ctx=vm.createContext({UrlFetchApp:{fetch:()=>({getResponseCode:()=>200,getContentText:()=>JSON.stringify(config)})},PropertiesService:{getScriptProperties:()=>({getProperty:()=> 'private-test'})},SpreadsheetApp:{openById:()=>({getSheetByName:()=>sheet}),flush:()=>{}},LockService:{getScriptLock:()=>({tryLock:()=>!locked,releaseLock:()=>{}})},CacheService:{getScriptCache:()=>({get:k=>cache.get(k),put:(k,v)=>cache.set(k,v)})},console});vm.runInContext(source,ctx);return {ctx,config,rows,setLocked:v=>locked=v};}
const payload={programId:'beta-001',address:'11111111111111111111111111111111',consent:true,website:''};
test('Actual success only after a persisted row; duplicate idempotent',()=>{const h=harness();assert.equal(h.ctx.registerWallet(payload).ok,true);assert.equal(h.rows.length,2);assert.equal(h.ctx.registerWallet(payload).duplicate,true);assert.equal(h.rows.length,2);});
test('Closed endpoint cannot be bypassed',()=>{const h=harness();h.config.registrationsEnabled=false;assert.equal(h.ctx.registerWallet(payload).ok,false);assert.equal(h.rows.length,1);});
test('Concurrent requests must acquire lock',()=>{const h=harness();h.setLocked(true);assert.equal(h.ctx.registerWallet(payload).ok,false);assert.equal(h.rows.length,1);});
test('Invalid address, honeypot and consent rejected',()=>{for(const change of [{address:'invalid'},{website:'bot'},{consent:false},{programId:'wrong'}]){const h=harness();assert.equal(h.ctx.registerWallet({...payload,...change}).ok,false);}});
test('Unavailable config fails closed',()=>{const h=harness();h.ctx.UrlFetchApp.fetch=()=>{throw Error('offline');};assert.equal(h.ctx.registerWallet(payload).ok,false);});
test('Dates enforced by endpoint',()=>{const h=harness();h.config.registrationEnd='2000-01-01T00:00:00Z';assert.equal(h.ctx.registerWallet(payload).ok,false);});
test('Missing configuration fields fail closed',()=>{const h=harness();delete h.config.paused;assert.equal(h.ctx.registerWallet(payload).ok,false);});
test('Base58 32-byte validation',()=>{const h=harness();assert.equal(h.ctx.validAddress_('1'.repeat(31)),false);assert.equal(h.ctx.validAddress_(payload.address),true);});
