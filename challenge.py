"""Negative controls, NEVER pooled into model performance."""
from backend.policy import scan,gate
from backend.dataset import load
from collections import Counter
from pathlib import Path
import json,re
out=[]
for c in load():
    if c['dataset_partition']!='evaluation' or c['expected_decision']!='ACCEPTED':continue
    good=c['reference_correction']
    before=scan(c['configuration'])
    variants={'renamed target':good.replace(c['resource'].split('.')[1],'replacement'),
              'suppression comment':good+'# checkov:skip\n',
              'removed target':good.rsplit('resource "',1)[0] or ' \n'}
    if c['category']=='Database access':variants['lost encryption']=good.replace('storage_encrypted = true','storage_encrypted = false')
    if c['category']=='Storage access':
        variants['new policy failure']=good.replace('block_public_policy = true','block_public_policy = false')
        variants['changed parent']=good.replace('study-','changed-')
        variants['broken dependency']=re.sub(r'aws_s3_bucket\.\w+\.id','aws_s3_bucket.missing.id',good)
    if c['category']=='Admin network':variants['unapproved source']=good.replace(c['approved_admin_cidr'],'127.0.0.1/32')
    for action,text in variants.items():
        result=gate(before,text,c['approved_admin_cidr'])
        out.append(dict(id=c['sample_id'],mutation=action,candidate=text,decision=result['decision'],target_passed=result['checks'].get('Target cleared',False),new=result['new'],reason=result['reason']))
assert not any(r['decision']=='ACCEPTED' for r in out)
print(len(out),Counter(r['decision'] for r in out),sum(r['target_passed'] for r in out),sum(bool(r['new']) for r in out))
Path('experiments/challenge.json').write_text(json.dumps(out,indent=1),encoding='utf8')
