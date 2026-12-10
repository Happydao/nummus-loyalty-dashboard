/** NUMMUS registration ingress. Spreadsheet is private; never publish it. */
const HEADERS = ['Program ID','Wallet','Registered at UTC','Consent version'];
const CONFIG_URL = 'https://raw.githubusercontent.com/Happydao/nummus-loyalty-dashboard/main/config.json';

function configuration_() {
  const response = UrlFetchApp.fetch(CONFIG_URL + '?t=' + Date.now(), {muteHttpExceptions:true});
  if (response.getResponseCode() !== 200) throw new Error('Registration configuration unavailable. Please retry later.');
  const c = JSON.parse(response.getContentText());
  if (c.schemaVersion !== 1 || c.betaMode !== true || !/^[a-z0-9][a-z0-9-]{0,40}$/.test(c.programId) || typeof c.registrationsEnabled !== 'boolean' || typeof c.allowLateRegistrations !== 'boolean' || typeof c.paused !== 'boolean' || !Number.isInteger(c.registrationLimit) || c.registrationLimit < 1 || c.registrationLimit > 10000) throw new Error('Invalid configuration.');
  if (c.pendingRegistrationExpiryDays !== undefined && (!Number.isInteger(c.pendingRegistrationExpiryDays) || c.pendingRegistrationExpiryDays < 1 || c.pendingRegistrationExpiryDays > 365)) throw new Error('Invalid pending expiry configuration.');
  for (const k of ['registrationStart','registrationEnd','programStart','programEnd']) {
    if (c[k] !== null && (typeof c[k] !== 'string' || !/(Z|[+-]\d\d:\d\d)$/.test(c[k]) || !Number.isFinite(Date.parse(c[k])))) throw new Error('Invalid dates.');
  }
  for (const [a,b] of [['registrationStart','registrationEnd'],['programStart','programEnd'],['registrationStart','programStart']]) {
    if (c[a] && c[b] && Date.parse(c[a]) >= Date.parse(c[b])) throw new Error('Inconsistent dates.');
  }
  if (!Array.isArray(c.pauseIntervals)) throw new Error('Invalid pause configuration.');
  c.pauseIntervals.forEach(p => {if (!Number.isFinite(Date.parse(p.start)) || !Number.isFinite(Date.parse(p.end)) || Date.parse(p.start) >= Date.parse(p.end)) throw new Error('Invalid pause dates.');});
  if (!c.errorPolicy || c.errorPolicy.neverBanOnRpcError !== true || c.errorPolicy.useLastVerifiedBalance !== true || c.errorPolicy.awardPointsOnFallback !== true || !c.reports || c.reports.json !== true || c.reports.csv !== true || c.reports.xlsx !== true || !c.rpc || !Number.isInteger(c.rpc.maxAttemptsPerProvider) || c.rpc.maxAttemptsPerProvider < 1 || c.rpc.maxAttemptsPerProvider > 10 || c.rpc.initialRetryDelaySeconds < 30 || c.rpc.maxRetryDelaySeconds < c.rpc.initialRetryDelaySeconds || c.rpc.maxRetryDelaySeconds > 600) throw new Error('Invalid safety configuration.');
  return c;
}
function isOpen_(c, now) {
  if (!c.registrationsEnabled || c.paused || c.pauseIntervals.some(p => now >= Date.parse(p.start) && now < Date.parse(p.end))) return false;
  if (c.registrationStart && now < Date.parse(c.registrationStart)) return false;
  if (c.registrationEnd && now >= Date.parse(c.registrationEnd)) return false;
  if (c.programEnd && now >= Date.parse(c.programEnd)) return false;
  if (c.programStart && now >= Date.parse(c.programStart) && !c.allowLateRegistrations) return false;
  return true;
}
function validAddress_(text) {
  if (typeof text !== 'string' || !/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(text)) return false;
  const alphabet='123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
  const bytes=[0];
  for (const char of text) {
    let carry=alphabet.indexOf(char);
    for (let i=0;i<bytes.length;i++) {carry += bytes[i]*58; bytes[i]=carry&255; carry >>= 8;}
    while(carry) {bytes.push(carry&255);carry >>= 8;}
  }
  let leading=0; while(text[leading]==='1') leading++;
  const significant=bytes.length===1 && bytes[0]===0 ? 0 : bytes.length;
  return leading+significant===32;
}
function sheet_() {
  const id=PropertiesService.getScriptProperties().getProperty('SHEET_ID');
  if (!id) throw new Error('Registration service not configured.');
  const ss=SpreadsheetApp.openById(id);
  let sheet=ss.getSheetByName('Registrations');
  if (!sheet) {sheet=ss.insertSheet('Registrations');sheet.appendRow(HEADERS);sheet.setFrozenRows(1);}
  if (sheet.getRange(1,1,1,4).getValues()[0].join('|')!==HEADERS.join('|')) throw new Error('Unexpected spreadsheet structure.');
  return sheet;
}
function expiredRegistrations_(c) {
  if (!c.pendingRegistrationExpiryDays) return [];
  const url=CONFIG_URL.replace(/config\.json$/, 'data/expired-registrations.json');
  const response=UrlFetchApp.fetch(url+'?t='+Date.now(), {muteHttpExceptions:true});
  if (response.getResponseCode()===404) return []; // No expiry index before the first updated cycle.
  if (response.getResponseCode()!==200) throw new Error('Registration status unavailable.');
  const result=JSON.parse(response.getContentText());
  if (!Array.isArray(result.registrations) || typeof result.programId!=='string') throw new Error('Invalid registration status.');
  if (result.programId!==c.programId) return [];
  return result.registrations;
}
function matchesExpired_(entry,address,registeredAt) {
  return entry.address===address && entry.registeredAt===String(registeredAt) &&
    Number.isFinite(Date.parse(entry.expiredAt)) && Date.parse(entry.expiredAt)>=Date.parse(String(registeredAt)) && Date.parse(entry.expiredAt)<=Date.now();
}
function registerWallet(payload) {
  if (!payload || payload.consent !== true || payload.website || !validAddress_(payload.address) || typeof payload.programId !== 'string') return {ok:false,message:'Invalid registration. Check your Solana address and consent.'};
  const lock=LockService.getScriptLock();
  if (!lock.tryLock(10000)) return {ok:false,message:'Registration service busy. Please retry.'};
  try {
    const c=configuration_(), now=Date.now();
    if (payload.programId!==c.programId || !isOpen_(c,now)) return {ok:false,message:'Registrations are closed or the cycle has changed. Reload this form.'};
    const cache=CacheService.getScriptCache(), bucket='rate-'+Math.floor(now/60000);
    const count=Number(cache.get(bucket)||0);
    if(count>=20) return {ok:false,message:'Registration rate limit reached. Retry in one minute.'};
    cache.put(bucket,String(count+1),120);
    const sheet=sheet_();
    const rows=sheet.getLastRow()>1 ? sheet.getRange(2,1,sheet.getLastRow()-1,4).getValues() : [];
    const current=rows.filter(r=>r[0]===c.programId);
    const existing=current.find(r=>r[1]===payload.address);
    if(existing) {
      const expired=expiredRegistrations_(c).find(r=>matchesExpired_(r,payload.address,existing[2]));
      if (!expired) return {ok:true,duplicate:true,message:'This wallet is already registered for this cycle. Registration does not prove ownership.',registeredAt:String(existing[2])};
      const registeredAt=new Date(now).toISOString();
      const rowIndex=rows.findIndex(r=>r[0]===c.programId && r[1]===payload.address)+2;
      sheet.getRange(rowIndex,1,1,4).setValues([[c.programId,payload.address,registeredAt,'public-history-v1']]);
      SpreadsheetApp.flush();
      return {ok:true,renewed:true,message:'Registration renewed — pending verification. Use a wallet holding NUMMUS. Daily processing times vary; no points are awarded before admission.',registeredAt:registeredAt};
    }
    if(current.length>=c.registrationLimit) {
      const expired=expiredRegistrations_(c);
      const activeCount=current.filter(r=>!expired.some(x=>matchesExpired_(x,r[1],r[2]))).length;
      if(activeCount>=c.registrationLimit) return {ok:false,message:'Registration capacity reached.'};
    }
    const registeredAt=new Date(now).toISOString();
    sheet.appendRow([c.programId,payload.address,registeredAt,'public-history-v1']);
    SpreadsheetApp.flush();
    return {ok:true,message:'Wallet registered — pending verification. Registrations and NUMMUS points are processed daily at variable times. Updates are not immediate. Points begin with your first successful balance check after launch. Pending registrations expire after 5 days only when a daily check verifies zero NUMMUS.',registeredAt:registeredAt};
  } catch(e) {return {ok:false,message:'Registration unavailable. No success is confirmed. Please retry later.'};}
  finally {lock.releaseLock();}
}
function doGet() {
  // HtmlService + google.script.run avoids cross-origin POST/redirect ambiguity.
  const template=HtmlService.createTemplateFromFile('Registration');
  try {const c=configuration_();template.programId=c.programId;template.open=isOpen_(c,Date.now());}
  catch(e) {template.programId='';template.open=false;}
  return template.evaluate().setTitle('NUMMUS wallet registration').setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL);
}
function doPost(e) {
  let response;
  try {
    if (!e || !e.postData || e.postData.contents.length>4096) throw new Error('Invalid request');
    const body=JSON.parse(e.postData.contents);
    if (body.action!=='export') throw new Error('Unsupported action');
    const stamp=String(body.timestamp||'');
    if (!/^\d{10}$/.test(stamp) || Math.abs(Date.now()/1000-Number(stamp))>300) throw new Error('Expired request');
    const secret=PropertiesService.getScriptProperties().getProperty('REGISTRATION_SYNC_SECRET');
    if (!secret) throw new Error('Export unavailable');
    const expected=Utilities.computeHmacSha256Signature(String(body.programId)+'\n'+stamp,secret).map(b=>('0'+((b+256)%256).toString(16)).slice(-2)).join('');
    const supplied=String(body.signature||''); let diff=expected.length^supplied.length;
    for(let i=0;i<expected.length;i++) diff|=expected.charCodeAt(i)^(supplied.charCodeAt(i)||0);
    if(diff!==0) throw new Error('Unauthorized');
    const c=configuration_(); if(body.programId!==c.programId) throw new Error('Wrong cycle');
    const lock=LockService.getScriptLock(); if(!lock.tryLock(10000)) throw new Error('Busy');
    try {
      const sheet=sheet_(), rows=sheet.getLastRow()>1 ? sheet.getRange(2,1,sheet.getLastRow()-1,4).getValues() : [];
      response={ok:true,programId:c.programId,registrations:rows.filter(r=>r[0]===c.programId).map(r=>({programId:r[0],address:r[1],registeredAt:r[2]}))};
    } finally {lock.releaseLock();}
  } catch(e) {response={ok:false,error:'Export rejected or temporarily unavailable'};}
  return ContentService.createTextOutput(JSON.stringify(response)).setMimeType(ContentService.MimeType.JSON);
}
