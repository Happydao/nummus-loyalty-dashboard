import csv
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from common import dump, units, safe_text

COLUMNS=[('Snapshot Date','date'),('Snapshot Time UTC','time'),('Wallet Address','address'),('Wallet Solscan Link','solscan'),
('Registration Date','registeredAt'),('Initial NUMMUS Balance','initialRaw'),('Previous NUMMUS Balance','previousRaw'),
('Previous Verified Balance','previousVerifiedRaw'),('Current On-chain Balance','currentOnchainRaw'),('Effective Balance Used','effectiveRaw'),
('Balance Change','balanceChangeRaw'),('Balance Change Percentage','changePct'),('Previous Loyalty Points','previousPointsRaw'),
('Daily Points Added','dailyPointsRaw'),('Total Accumulated Points','pointsRaw'),('Eligible Points','eligiblePointsRaw'),
('Verified Points','verifiedPointsRaw'),('Fallback Points','fallbackPointsRaw'),('Participation Days','participationDays'),
('Previous Eligibility Status','previousStatus'),('Current Eligibility Status','status'),('Daily Check Result','dailyResult'),
('Verification Status','verification'),('Last Successful Verification','lastVerifiedAt'),('Consecutive Fallback Days','consecutiveFallbackDays'),
('RPC Attempts','rpcAttempts'),('RPC Provider','providers'),('Verified Slot','lastVerifiedSlot'),('Ban Date','banDate'),('Ban Reason','banReason'),
('Transaction Signature','signatures'),('Transaction Solscan Link','transactionLinks'),('Transaction Evidence Status','evidenceStatus'),
('Current Model ZEC Reward','currentZec'),('Loyalty Model ZEC Reward','loyaltyZec'),('Current Model USD Reward','currentUsd'),
('Loyalty Model USD Reward','loyaltyUsd'),('Reward Difference USD','rewardDifference'),('Technical Notes','technicalNotes'),
('DAO Treasury Balance Exception','balanceDecreaseExempt'),('Administrative Points Adjustment','pointsAdjustmentRaw'),
('Adjustment Reason','adjustmentReason'),('Registration Expired UTC','expiredAt'),('Registration Expiry Reason','expiryReason')]


def report_row(w,s):
    from decimal import Decimal
    r={**w,**w.get('rewards',{}),'date':s['date'],'time':s['createdAt'],'solscan':'https://solscan.io/account/'+w['address'],
       'rpcAttempts':len(w.get('attempts',[])),'providers':', '.join(sorted({a['provider'] for a in w.get('attempts',[])}))}
    for _,k in COLUMNS:
        if k.endswith('Raw'): r[k]=str(units(w[k],s['decimals'])) if w.get(k) is not None and s['decimals'] is not None else ''
    b=w.get('ban') or {}; txs=b.get('transactions',[])
    r.update(banDate=b.get('at'),banReason=b.get('reason'),signatures='; '.join(t['signature'] for t in txs),
             transactionLinks='; '.join(t['url'] for t in txs),evidenceStatus=b.get('evidenceStatus'))
    r['changePct']=str(Decimal(w['balanceChangeRaw'])/Decimal(w['previousVerifiedRaw'])*100) if w.get('balanceChangeRaw') is not None and int(w.get('previousVerifiedRaw') or 0) else ''
    r['rewardDifference']=str(Decimal(r['loyaltyUsd'])-Decimal(r['currentUsd'])) if r.get('loyaltyUsd') is not None and r.get('currentUsd') is not None else ''
    return [safe_text(r.get(k)) for _,k in COLUMNS]


def generate(directory,snapshot):
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    dump(directory/'snapshot.json',snapshot)
    headers=[c[0] for c in COLUMNS]
    rows=[report_row(w,snapshot) for w in snapshot['wallets']]
    with (directory/'wallets.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.writer(f); writer.writerow(headers); writer.writerows(rows)
    book=Workbook(); summary=book.active; summary.title='Summary'
    summary.append(['Field','Value'])
    for k in ('snapshotId','date','createdAt','scheduledAt','programId','phase','health','recovered','decimals'):
        summary.append([k,safe_text(snapshot.get(k))])
    summary.append(['Numeric precision','Exact decimal quantities are stored as text. Raw integer units are in snapshot.json.'])
    for k,v in snapshot.get('vault',{}).items():
        if not isinstance(v,(dict,list)): summary.append(['Vault '+k,safe_text(v)])
    wallets=book.create_sheet('Wallets'); wallets.append(headers)
    for row in rows: wallets.append(row)
    bans=book.create_sheet('New Bans'); bans.append(headers)
    errors=book.create_sheet('RPC Errors'); errors.append(headers)
    for w,row in zip(snapshot['wallets'],rows):
        if w.get('dailyResult')=='NEWLY BANNED': bans.append(row)
        if w.get('verification') in ('FALLBACK','UNVERIFIED') or any(a['result']=='ERROR' for a in w.get('attempts',[])): errors.append(row)
    comparison=book.create_sheet('Model Comparison'); comparison.append(['Metric','Value'])
    for k,v in snapshot['metrics'].items(): comparison.append([k,safe_text(v)])
    evidence=book.create_sheet('Transaction Evidence'); evidence.append(['Wallet','Type','Amount raw','UTC time','Signature','Solscan','Notes'])
    for w in snapshot['wallets']:
        for t in (w.get('ban') or {}).get('transactions',[]):
            evidence.append([w['address'],t['type'],t['amountRaw'],t['at'],t['signature'],t['url'],t['note']])
    if snapshot.get('adjustments'):
        adjustments=book.create_sheet('Adjustments')
        adjustments.append(['Adjustment ID','Wallet','Recorded UTC','Prior accumulated points raw',
            'Reinstated eligible points raw','Recovered additional points raw','Reason'])
        for a in snapshot['adjustments']:
            adjustments.append([safe_text(a.get(k)) for k in ('id','address','recordedAt','previousAccumulatedPointsRaw',
                'reinstatedEligiblePointsRaw','pointsAddedRaw','reason')])
            for day in a.get('recoveredDays',[]):
                adjustments.append(['Historical day '+day['date'],a['address'],day['verification'],
                    day['balanceRaw'],day['previousDailyPointsRaw'],day['pointsAddedRaw'],day['sourcePath']])
    for sheet in book:
        sheet.freeze_panes='D2' if sheet.title in ('Wallets','New Bans','RPC Errors') else 'A2'
        sheet.auto_filter.ref=sheet.dimensions
        for cell in sheet[1]:
            cell.font=Font(color='FFFFFF',bold=True); cell.fill=PatternFill('solid',fgColor='242B32'); cell.alignment=Alignment(wrap_text=True)
        sheet.row_dimensions[1].height=34
        for column in sheet.columns:
            letter=column[0].column_letter
            sheet.column_dimensions[letter].width=24
        if sheet.title in ('Wallets','New Bans','RPC Errors'): sheet.column_dimensions['C'].width=49
        for row in sheet.iter_rows(min_row=2):
            vals=[c.value for c in row]
            color='FBE2E2' if 'BANNED' in vals else 'FFF0CA' if 'FALLBACK' in vals else 'E4F3EA' if 'ELIGIBLE' in vals else None
            for cell in row:
                cell.number_format='@'; cell.alignment=Alignment(vertical='top')
                if color: cell.fill=PatternFill('solid',fgColor=color)
                if isinstance(cell.value,str) and cell.value.startswith('https://solscan.io/') and ';' not in cell.value:
                    cell.hyperlink=cell.value; cell.font=Font(color='176C9C',underline='single')
        sheet.sheet_view.showGridLines=False
    # Preserve exact high-precision quantities as text; ordinary quantities are numeric and sortable.
    from decimal import Decimal, InvalidOperation
    numeric_keys={k for _,k in COLUMNS if k.endswith('Raw')} | {'changePct','participationDays','consecutiveFallbackDays','rpcAttempts','lastVerifiedSlot','currentZec','loyaltyZec','currentUsd','loyaltyUsd','rewardDifference'}
    for sheet in (wallets,bans,errors):
        for row in sheet.iter_rows(min_row=2):
            for cell,(_,key) in zip(row,COLUMNS):
                if key not in numeric_keys or not cell.value: continue
                value=str(cell.value).removeprefix("'")
                try: number=Decimal(value)
                except InvalidOperation: continue
                if len(number.as_tuple().digits)<=15:
                    cell.value=float(number) if number!=number.to_integral_value() else int(number)
                    cell.number_format='#,##0.########'
    book.save(directory/'report.xlsx')
