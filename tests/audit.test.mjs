import test from 'node:test';
import assert from 'node:assert/strict';
import {auditGroups,auditEvents} from '../assets/audit.js';
const address='11111111111111111111111111111111';
const row={address,registeredAt:'2026-12-01T10:00:00Z',status:'ELIGIBLE',verification:'VERIFIED',attempts:[],dailyPointsRaw:'1000000'};
const snapshot=wallets=>({decimals:6,wallets});

test('Pending zero and unknown balances have distinct explanations',()=>{
    const html=auditEvents(snapshot([{...row,status:'PENDING',verification:'VERIFIED',currentOnchainRaw:'0'},{...row,status:'PENDING',verification:'UNVERIFIED',currentOnchainRaw:null}]));
    assert.match(html,/verified NUMMUS balance is zero/);
    assert.match(html,/first NUMMUS balance could not be verified/);
    assert.equal(auditGroups(snapshot([{...row,status:'PENDING'}])).pending.length,1);
});
test('A retry can lead to a verified ban: never claim it prevented a ban',()=>{
    const w={...row,status:'BANNED',dailyResult:'NEWLY BANNED',currentOnchainRaw:'9000000',attempts:[{provider:'primary',result:'ERROR'}],ban:{previousRaw:'10000000',currentRaw:'9000000',decreaseRaw:'1000000',at:'2026-12-10T12:00:00Z',reason:'Confirmed decrease'}};
    const html=auditEvents(snapshot([w]));
    assert.match(html,/Balance verified after retry/);
    assert.match(html,/New permanent ban/);
    assert.doesNotMatch(html,/this technical error does not cause a ban/);
    assert.equal(auditGroups(snapshot([w])).errors.length,1);
});
test('Fallback shows effective balance and actual awarded points',()=>{
    const html=auditEvents(snapshot([{...row,verification:'FALLBACK',currentOnchainRaw:null,effectiveRaw:'12500000',dailyPointsRaw:'12500000',consecutiveFallbackDays:2}]));
    assert.match(html,/12\.5 NUMMUS/);
    assert.match(html,/Consecutive fallback days/);
    assert.match(html,/this technical error does not cause a ban/);
});
test('Increases preserve small token changes and large exact quantities',()=>{
    const html=auditEvents(snapshot([{...row,dailyResult:'INCREASED',previousRaw:'9007199254740993000000',currentOnchainRaw:'9007199254740993000001',balanceChangeRaw:'1'}]));
    assert.match(html,/9,007,199,254,740,993\.000001/);
    assert.match(html,/\+0\.000001 NUMMUS/);
});
test('External descriptions are escaped and all four sections exist with zero counts',()=>{
    const html=auditEvents(snapshot([{...row,status:'PENDING',technicalNotes:'<img src=x onerror=alert(1)>'}]));
    assert.doesNotMatch(html,/<img/);
    assert.match(html,/&lt;img/);
    assert.equal((html.match(/<details class="audit-section">/g)||[]).length,4);
    assert.match(html,/data-copy="11111111111111111111111111111111"/);
});

test('Expired registrations are absent from all visible audit outcome sections',()=>{
 const groups=auditGroups(snapshot([{...row,status:'EXPIRED',verification:'VERIFIED',dailyResult:'EXPIRED',attempts:[{result:'ERROR',provider:'primary'}]}]));
 assert.equal(Object.values(groups).flat().length,0);
 const html=auditEvents(snapshot([{...row,status:'EXPIRED'}]));
 assert.doesNotMatch(html,/data-copy=/);
});
