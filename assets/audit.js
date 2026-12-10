import {token,q} from './math.js';

const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const utc=value=>value?new Date(value).toISOString().replace('T',' ').replace(/\.\d+Z$/,' UTC'):'Not yet verified';
const number=value=>{if(value==null)return 'N/A';const [whole,fraction]=q(value).fixed(6).split('.');const tail=(fraction||'').replace(/0+$/,'');return whole.replace(/\B(?=(\d{3})+(?!\d))/g,',')+(tail?'.'+tail:'');};
const quantity=(raw,decimals)=>raw==null||decimals==null?'N/A':number(token(raw,decimals));
const field=(label,value)=>`<div><dt>${esc(label)}</dt><dd>${value}</dd></div>`;
const wallet=w=>`<div class="audit-event-wallet"><a class="wallet-link" href="https://solscan.io/account/${encodeURIComponent(w.address)}" target="_blank" rel="noopener" aria-label="${esc(w.address)}"><span class="wallet-address-full">${esc(w.address)}</span><span class="wallet-address-short" aria-hidden="true">${esc(w.address.slice(0,4))}…${esc(w.address.slice(-4))}</span></a><button type="button" class="copy" data-copy="${esc(w.address)}" aria-label="Copy full wallet address">Copy</button></div>`;
const card=(w,type,title,explanation,fields,extra='')=>`<article class="audit-event audit-event-${type}">${wallet(w)}<h4>${esc(title)}</h4><p>${esc(explanation)}</p><dl class="audit-event-facts">${fields}</dl>${extra}</article>`;
const section=(title,rows,intro,empty)=>`<details class="audit-section"><summary><span>${esc(title)}</span> <span class="audit-count">${rows.length}</span></summary><p class="audit-section-intro">${esc(intro)}</p><div class="audit-event-list">${rows.join('')||`<p class="muted">${esc(empty)}</p>`}</div></details>`;

export function auditGroups(snapshot){
    const rows=(snapshot.wallets||[]).filter(w=>w.status!=='EXPIRED');
    return {
        bans:rows.filter(w=>w.dailyResult==='NEWLY BANNED'),
        increases:rows.filter(w=>w.dailyResult==='INCREASED'),
        errors:rows.filter(w=>['FALLBACK','UNVERIFIED'].includes(w.verification)||w.attempts?.some(a=>a.result==='ERROR')),
        pending:rows.filter(w=>w.status==='PENDING')
    };
}

export function auditEvents(snapshot){
    const groups=auditGroups(snapshot),d=snapshot.decimals;
    const amount=raw=>quantity(raw,d);
    const bans=groups.bans.map(w=>{
        const b=w.ban||{};
        const evidence=(b.transactions||[]).filter(t=>typeof t.signature==='string'&&t.signature.length>0).map(t=>`<li><span>${esc(t.type||'Recorded movement')}</span> · <a href="https://solscan.io/tx/${encodeURIComponent(t.signature)}" target="_blank" rel="noopener">View transaction on Solscan ↗</a></li>`).join('');
        return card(w,'ban','New permanent ban','A confirmed decrease in the wallet’s total NUMMUS balance caused permanent exclusion from this test cycle.',
            field('Previous verified NUMMUS',amount(b.previousRaw))+field('Confirmed NUMMUS',amount(b.currentRaw))+field('Confirmed decrease',`<strong class="negative">−${amount(b.decreaseRaw)} NUMMUS</strong>`)+field('Ban time',esc(utc(b.at)))+field('Historical points',amount(w.pointsRaw))+field('Points eligible for rewards','0'),
            `<p class="audit-event-note">Previously accumulated points remain in the history but are excluded from rewards. Buying NUMMUS again does not restore eligibility.</p><p class="audit-event-note">${esc(b.reason||'Verified aggregate balance decreased.')} ${esc(b.evidenceStatus||'Transaction details unavailable; the ban is supported by verified balances.')}</p>${evidence?`<ul class="audit-evidence">${evidence}</ul>`:''}`);
    });
    const increases=groups.increases.map(w=>card(w,'increase','NUMMUS balance increased','More NUMMUS were verified than in the previous balance. The increase starts contributing points in this report; no earlier days are recalculated.',
        field('Previous NUMMUS',amount(w.previousRaw))+field('Verified NUMMUS',amount(w.currentOnchainRaw))+field('Increase',`<strong class="positive">+${amount(w.balanceChangeRaw)} NUMMUS</strong>`)+field('Points added in this report',amount(w.dailyPointsRaw))));
    const errors=groups.errors.map(w=>{
        const fallback=w.verification==='FALLBACK',unknown=w.currentOnchainRaw==null;
        const providers=[...new Set((w.attempts||[]).map(a=>a.provider).filter(Boolean))];
        return card(w,'rpc',fallback?'Last verified balance used':unknown?'Balance could not be verified':'Balance verified after retry',
            fallback?'The on-chain balance was not verified for this report. The last verified balance was used; this technical error does not cause a ban.':unknown?'A first balance was not available. The wallet stays pending and receives no points. No zero balance has been assumed.':'An RPC request failed, but a later check verified the balance. Eligibility follows the verified result.',
            field('Eligibility',esc(w.status))+field('Verification',esc(w.verification))+field('RPC requests recorded',String((w.attempts||[]).length))+field('Providers',esc(providers.join(', ')||'Not available'))+field('Last successful verification',esc(utc(w.lastVerifiedAt)))+
            (fallback?field('Balance used',amount(w.effectiveRaw)+' NUMMUS')+field('Consecutive fallback days',esc(w.consecutiveFallbackDays||0)):'')+field('Points added in this report',amount(w.dailyPointsRaw)),
            w.technicalNotes?`<p class="audit-event-note">${esc(w.technicalNotes)}</p>`:'' );
    });
    const pending=groups.pending.map(w=>{
        const zero=w.currentOnchainRaw!=null&&BigInt(w.currentOnchainRaw)===0n;
        const unverified=w.verification==='UNVERIFIED';
        const reason=zero?'The verified NUMMUS balance is zero. Admission requires a positive NUMMUS balance.':unverified?'The first NUMMUS balance could not be verified. Admission is deferred until a successful check.':'The wallet is waiting for its first successful daily NUMMUS balance check.';
        return card(w,'pending','Awaiting admission',reason,
            field('Registered',esc(utc(w.registeredAt)))+field('Verification',esc(w.verification||'NOT CHECKED'))+field('NUMMUS verified in this report',amount(w.currentOnchainRaw))+field('Points added in this report','0'),
            `<p class="audit-event-note">No Loyalty points are awarded while pending. Points start with successful admission after program launch.</p>${w.technicalNotes?`<p class="audit-event-note">${esc(w.technicalNotes)}</p>`:''}`);
    });
    return section('New bans',bans,'Wallets permanently excluded by a confirmed balance decrease in this report.','No new bans in this report.')+
        section('NUMMUS balance increases',increases,'Verified balance increases recorded in this report.','No verified NUMMUS balance increases.')+
        section('RPC errors and fallback',errors,'Technical errors, fallback balances and requests that eventually succeeded. A wallet can also appear in Pending or New bans.','No wallet verification errors in this report.')+
        section('Pending wallets',pending,'Registered wallets that have not yet been admitted in this report.','No pending wallets in this report.');
}
