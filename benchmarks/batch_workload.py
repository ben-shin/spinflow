"""Fixed full run_batch comparison; ordinary durable outputs are retained."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import time

p=argparse.ArgumentParser()
p.add_argument('mode',choices=['prepare','run','compare'])
p.add_argument('--before-root',type=Path)
p.add_argument('--after-root',type=Path)
p.add_argument('--source-root',type=Path)
p.add_argument('--root',type=Path)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[key]='1'
cpu=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpu})

def canonical(v): return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,value): path.write_bytes(canonical(value)+b'\n')

if a.mode=='compare':
    root=Path(tempfile.mkdtemp(prefix='spinflow-batch-throughput-'))
    subprocess.run([sys.executable,'-B',__file__,'prepare','--source-root',str(a.before_root),
        '--root',str(root),'--output',str(root/'input-description.json')],check=True)
    observations={'before':[],'after':[]};records=[];reference=None
    for pair in range(5):
        for arm in (('before','after') if pair%2==0 else ('after','before')):
            label=f'{pair+1}-{arm}'
            (root/'pending'/label).rename(root/'run')
            record_path=root/(label+'.json')
            subprocess.run([sys.executable,'-B',__file__,'run','--source-root',str(a.before_root if arm=='before' else a.after_root),
                '--root',str(root),'--output',str(record_path)],check=True)
            record=json.loads(record_path.read_bytes())
            if reference is None: reference=record
            for field in ('native_science','rows_sha256','receipt_semantics_sha256','receipt_csv_sha256','return_sha256','source_files','statuses'):
                if record[field]!=reference[field]: raise RuntimeError('Full batch task differs: '+field)
            observations[arm].append(record['wall_ns']);records.append({'pair':pair+1,'arm':arm,**record})
            (root/'run').rename(root/'archive'/label)
    description=json.loads((root/'input-description.json').read_bytes())
    summary={'schema_version':1,'endpoint':'run_batch entry to final return including normal native output hashing/writes and all immutable receipt generations',
        'pairs':5,'order':'AB BA AB BA AB','input':description,'samples':records,
        'median_wall_ns':{k:statistics.median(v) for k,v in observations.items()},
        'all_rows_and_native_data_axes_metadata_provenance_equal':True,
        'normalization':'Only verified per-item HDF5 output_sha256 fields in receipt comparison may differ; every raw output hash and receipt marker was independently verified. No scientific field is removed.',
        'filesystem':'Linux tempfile default /tmp; local WSL filesystem, precreated inputs and run directories; page cache uncontrolled',
        'private_outputs_retained':True,'private_location_record':'See the local comparison process output; no system path embedded here'}
    write(a.output,summary)
    print(json.dumps({'median_wall_ns':summary['median_wall_ns'],'private_root':str(root),'status':'EXACT_SCIENTIFIC_EQUALITY'}))
    raise SystemExit(0)

sys.path.insert(0,str(a.source_root.resolve()/'src'))
import numpy as np
import scipy
import h5py
from nmrnext.model import Axis,Dataset
from nmrnext.io import write_dataset,read_dataset
from nmrnext.analysis import dataset_digest
from nmrnext.operations import quadrature_index_orientation
from nmrnext.assignments import save_assignment_template
from nmrnext.batch import save_batch_manifest,run_batch
root=a.root
if a.mode=='prepare':
    (root/'inputs').mkdir();(root/'pending').mkdir();(root/'archive').mkdir()
    axes=[Axis('n',64,domain='frequency',unit='Hz',start=500,step=-2,nucleus='15N',observation_mhz=50,reference_ppm=120),
          Axis('h',64,domain='frequency',unit='Hz',start=-200,step=3,nucleus='1H',observation_mhz=500,reference_ppm=4.7)]
    assignments=[]
    for j in range(64):
        x,y=4+8*(j//8),4+8*(j%8)
        assignments.append({'assignment_id':str(j),'label':f'label-{j}','sign':'negative' if j%3==0 else 'positive',
            'unit':'points','search_bounds':{'n':[x-2,x+2],'h':[y-2,y+2]},
            'integration_bounds':{'n':[x-2,x+2],'h':[y-2,y+2]},'threshold':1.})
    for item in range(8):
        data=np.zeros((4,64,64),dtype=np.float64)
        for j in range(64):
            x,y=4+8*(j//8),4+8*(j%8);value=(-1 if j%3==0 else 1)*(8+j%5+item/8)
            if j%11==0: continue
            if j%13==0: data[0,x-1,y]=value;data[0,x+1,y]=value
            else: data[0,x,y]=value
            data[1,x,y]=2;data[2,x,y]=-3;data[3,x,y]=1
        d=Dataset(data,axes,['n','h'],{'fixture':'fixed-eight-spectrum-batch','sample':item},[{'operation':'synthetic_fixture','version':'1'}])
        write_dataset(d,root/'inputs'/f'{item}.nmrh5',format='native')
        if item==0:
            template={'schema_version':'1','kind':'assignment_template','analysis_channel':0,
                'reference':{'dataset_digest':dataset_digest(d),'axes':[axis.to_dict() for axis in axes],
                    'complex_axes':list(d.complex_axes),'quadrature_index_orientation':quadrature_index_orientation(d)},'assignments':assignments}
            save_assignment_template(template,root/'template.json')
    manifest={'schema_version':'1','kind':'batch_manifest','operations':[{'op':'reference','axis':'h','reference_ppm':4.7,'reference_hz':0.}],
        'backend':'numpy','threads':1,'memory_bytes':64<<20,'assignment_template':'../template.json',
        'items':[{'item_id':str(i),'input':f'../inputs/{i}.nmrh5','output':f'out/{i}.nmrh5','axis_map':{'n':'n','h':'h'}} for i in range(8)]}
    for pair in range(5):
        for arm in ('before','after'):
            directory=root/'pending'/f'{pair+1}-{arm}';directory.mkdir();(directory/'out').mkdir()
            save_batch_manifest(manifest,directory/'batch.json')
    write(a.output,{'spectra':8,'labels_per_spectrum':64,'shape':[4,64,64],'dtype':'float64','bound_unit':'points',
        'coordinate_unit':'Hz and calibrated ppm','volume_unit':'intensity*Hz^2','operations':manifest['operations'],
        'backend':'numpy','threads':1,'memory_bytes':64<<20,'native_inputs_sha256':[sha(root/'inputs'/f'{i}.nmrh5') for i in range(8)],
        'manifest_sha256':sha(root/'pending/1-before/batch.json'),'template_sha256':sha(root/'template.json')})
    raise SystemExit(0)

source_files={str(i):sha(root/'inputs'/f'{i}.nmrh5') for i in range(8)}
cpu_before=time.process_time_ns();before=time.perf_counter_ns()
report=run_batch(root/'run/batch.json')
wall=time.perf_counter_ns()-before;cpu_time=time.process_time_ns()-cpu_before
rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
assert report['completed']==8 and report['failed']==0 and report['not_run']==0
result=json.loads(Path(report['json_path']).read_bytes());rows=result['rows']
assert len(rows)==512
for row in rows:
    j=int(row['assignment_id']);item=int(row['item_id'])
    expected='not_found' if j%11==0 else 'ambiguous' if j%13==0 else 'measured'
    assert row['status']==expected
    assert row['candidate_count']==({'not_found':0,'ambiguous':2,'measured':1}[expected])
    if expected=='measured':
        value=(-1 if j%3==0 else 1)*(8+j%5+item/8)
        assert row['height']==value and row['volume']==value*6
        x,y=4+8*(j//8),4+8*(j%8)
        assert row['parent_points']=={'n':x,'h':y}
        assert row['coordinates']=={'n':{'Hz':500.-2*x,'ppm':120.+(500.-2*x)/50},
                                    'h':{'Hz':-200.+3*y,'ppm':4.7+(-200.+3*y)/500}}
native=[];raw_output_hashes={}
for item in range(8):
    output=root/'run/out'/f'{item}.nmrh5';raw_output_hashes[str(item)]=sha(output)
    assert result['items'][str(item)]['output_sha256']==raw_output_hashes[str(item)]
    d=read_dataset(output,format='native')
    native.append({'data_sha256':hashlib.sha256(d.data.tobytes()).hexdigest(),'metadata':d.to_metadata()})
assert source_files=={str(i):sha(root/'inputs'/f'{i}.nmrh5') for i in range(8)}
def semantic(value):
    if isinstance(value,dict):
        if 'output_sha256' in value:
            assert value['output_sha256']==raw_output_hashes[value['item_id']]
        return {key:('VERIFIED_HDF5_BYTES' if key=='output_sha256' else semantic(child)) for key,child in value.items()}
    if isinstance(value,list): return [semantic(child) for child in value]
    return value
receipts=[]
for path in sorted((root/'run').glob('*.json')):
    value=json.loads(path.read_bytes())
    if value.get('kind')=='batch_receipt_commit':
        # Marker names share the receipt stem and describe journal/json/csv.
        for key,digest in value['files'].items():
            target=path.with_name(path.name.replace('.batch-commit', '.batch-journal' if key=='journal_path' else '.batch-results'))
            if key=='csv_path': target=target.with_suffix('.csv')
            assert sha(target)==digest
    else: receipts.append([path.name,semantic(value)])
record={'wall_ns':wall,'cpu_ns':cpu_time,'lifetime_peak_rss_kib':rss,'cpu_id':cpu,
    'python':sys.version,'numpy':np.__version__,'scipy':scipy.__version__,'h5py':h5py.__version__,
    'native_science':hashlib.sha256(canonical(native)).hexdigest(),'rows_sha256':hashlib.sha256(canonical(rows)).hexdigest(),
    'receipt_semantics_sha256':hashlib.sha256(canonical(receipts)).hexdigest(),'return_sha256':hashlib.sha256(canonical(report)).hexdigest(),
    'receipt_csv_sha256':{path.name:sha(path) for path in sorted((root/'run').glob('*.csv'))},
    'source_files':source_files,'statuses':dict(Counter(row['status'] for row in rows)),
    'output_file_sha256':raw_output_hashes,'receipt_json_count':len(receipts),
    'source_sha256':{name:sha(a.source_root/'src/nmrnext'/name) for name in ['batch.py','assignments.py','analysis.py','operations.py','io/__init__.py']}}
write(a.output,record)
print(json.dumps({'wall_ns':wall,'statuses':record['statuses']}))
