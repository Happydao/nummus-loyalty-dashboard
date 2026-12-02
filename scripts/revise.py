"""Append-only audit annotation. No silent economic recalculation or overwriting."""
import argparse
import re
from pathlib import Path
from common import ROOT,load,dump,iso


def annotate(root,program,day,revision,reason):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,40}',program) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day) or not re.fullmatch(r'[a-z0-9-]{1,40}',revision): raise ValueError('Invalid revision identifiers')
    if len(reason.strip())<20: raise ValueError('Explain the correction in at least 20 characters')
    original=root/'data/history'/program/day/'snapshot.json'
    if not original.exists(): raise ValueError('Snapshot does not exist')
    destination=original.parent/'revisions'/(revision+'.json')
    if destination.exists(): raise ValueError('Revision ID already exists')
    snapshot=load(original)
    annotation={'revisionId':revision,'createdAt':iso(),'snapshotId':snapshot['snapshotId'],
        'reason':reason,'effect':'Audit annotation only. Original balances, points and bans are unchanged.'}
    dump(destination,annotation)
    index_path=root/'data/revisions-index.json';index=load(index_path,[])
    index.append({**annotation,'path':str(destination.relative_to(root))});dump(index_path,index)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--program',required=True);p.add_argument('--date',required=True);p.add_argument('--revision',required=True);p.add_argument('--reason',required=True)
    a=p.parse_args();annotate(ROOT,a.program,a.date,a.revision,a.reason)
