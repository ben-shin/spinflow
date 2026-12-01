"""Full public assignment API, fixed synthetic inputs, import/setup excluded."""
import argparse
import cProfile
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import pstats
import sys
import time
import tracemalloc

HERE = Path(__file__).resolve().parent
# Compare mode runs this same worker in fresh processes, sequentially.
if len(sys.argv)>1 and sys.argv[1]=='compare':
    import statistics
    import subprocess
    command=argparse.ArgumentParser()
    command.add_argument('mode',choices=['compare'])
    command.add_argument('--before-root',type=Path,required=True)
    command.add_argument('--after-root',type=Path,required=True)
    command.add_argument('--input-path',type=Path,required=True)
    command.add_argument('--output-dir',type=Path,required=True)
    config=command.parse_args()
    config.output_dir.mkdir(parents=True,exist_ok=False)
    summary={}
    for case in ('small','many','dense','real'):
        observations={'before':[],'after':[]}
        fingerprints=set()
        for pair in range(7):
            for arm in (('before','after') if pair%2==0 else ('after','before')):
                output=config.output_dir/f'{case}-{pair+1}-{arm}'
                subprocess.run([sys.executable,'-B',__file__,arm,case,'--count',
                    '31' if case=='small' else '3','--output',str(output),'--source-root',
                    str(config.before_root if arm=='before' else config.after_root),
                    '--input-path',str(config.input_path)],check=True)
                record=json.loads(output.with_suffix('.json').read_bytes())
                fingerprints.add((record['input_dataset_digest'],record['template_sha256'],record['output_sha256']))
                observations[arm].append(statistics.median(record['wall_ns']))
            if len(fingerprints)!=1: raise RuntimeError('Complete outputs differ')
        summary[case]={'pair_worker_median_ns':observations,
            'median_ns':{arm:statistics.median(values) for arm,values in observations.items()},
            'paired_speedup':[a/b for a,b in zip(observations['before'],observations['after'])],
            'input_template_output_sha256':next(iter(fingerprints))}
    (config.output_dir/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    raise SystemExit(0)

parser=argparse.ArgumentParser()
parser.add_argument('arm',choices=['before','after'])
parser.add_argument('case',choices=['small','many','dense','real'])
parser.add_argument('--count',type=int,default=5)
parser.add_argument('--profile',action='store_true')
parser.add_argument('--memory',action='store_true')
parser.add_argument('--output',required=True)
parser.add_argument('--source-root',type=Path,required=True,help='Exact checkout root to import')
parser.add_argument('--input-path',type=Path,help='Pinned public test.ft2, required for real case')
args=parser.parse_args()
output=Path(args.output)
os.environ.update({k:'1' for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS')})
if sys.platform=='win32':
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    handle=kernel.GetCurrentProcess()
    mask=ctypes.c_size_t();system=ctypes.c_size_t()
    assert kernel.GetProcessAffinityMask(ctypes.c_void_p(handle),ctypes.byref(mask),ctypes.byref(system))
    cpu=mask.value & -mask.value
    assert kernel.SetProcessAffinityMask(ctypes.c_void_p(handle),ctypes.c_size_t(cpu))
else:
    cpu=min(os.sched_getaffinity(0))
    os.sched_setaffinity(0,{cpu})
source_root=args.source_root.resolve() if args.source_root else HERE/args.arm
sys.path.insert(0,str(source_root/'src'))
import numpy as np
import scipy
from nmrnext.model import Axis,Dataset
from nmrnext.analysis import dataset_digest
from nmrnext.operations import quadrature_index_orientation
from nmrnext.assignments import measure_assignments

def make_case():
    if args.case=='real':
        from nmrnext.io import read_dataset
        if args.input_path is None:
            parser.error('--input-path is required for the real case')
        path=args.input_path.resolve()
        d=read_dataset(path,format='nmrpipe-real')
        input_file={'name':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        assert input_file['sha256']=='7baaaf03137561a39a362ee35dfff0c5a7e480c3c2e0e9fdfe9befc7f6c503b8'
        fixture=json.loads((source_root/'tests/fixtures/lab_workflow_case.json').read_bytes())
        # Existing public fixed-label boxes, never re-picked for the benchmark.
        boxes=fixture['rois']
        centers=[box['reference_peak_yx'] for box in boxes]
    else:
        count=1 if args.case=='small' else 300 if args.case=='dense' else 1000
        shape=(16,32) if count==1 else (256,512)
        data=np.zeros((4,*shape),dtype=np.float64)
        centers=[(4+8*(i//32),8+16*(i%32)) for i in range(count)]
        for i,(x,y) in enumerate(centers):
            data[:,x,y]=(8+i%5,-3.,2.,-1.)
        axes=[Axis('n',shape[0],domain='frequency',unit='Hz',step=-2,nucleus='15N'),
              Axis('h',shape[1],domain='frequency',unit='Hz',step=3,nucleus='1H')]
        d=Dataset(data,axes,['n','h'],{'experiment':'seeded-independent-fixed-labels'},
                  [{'operation':'synthetic_fixture','version':'1','parameters':{'i':i}} for i in range(10)])
        input_file=None
    template={'schema_version':'1','kind':'assignment_template','analysis_channel':0,
        'reference':{'dataset_digest':dataset_digest(d),'axes':[a.to_dict() for a in d.axes],
                     'complex_axes':list(d.complex_axes),'quadrature_index_orientation':quadrature_index_orientation(d)},
        'assignments':[{'assignment_id':str(i),'label':'fixed-'+str(i),'sign':'positive','unit':'points',
            'search_bounds':{a.id:[p-2,p+2] for a,p in zip(d.axes,center)},
            'integration_bounds':{a.id:[p-2,p+2] for a,p in zip(d.axes,center)},'threshold':1.}
            for i,center in enumerate(centers)]}
    if args.case=='real':
        for assignment,box in zip(template['assignments'],boxes):
            assignment.update(label=box['label'], sign=box['expected_sign'],
                search_bounds={a.id:list(bounds) for a,bounds in zip(d.axes,box['inclusive_yx'])},
                integration_bounds={a.id:list(bounds) for a,bounds in zip(d.axes,box['inclusive_yx'])})
    if args.case=='dense':
        for assignment in template['assignments']:
            assignment['integration_bounds']={a.id:[1,10] for a in d.axes}
    return d,template,input_file

def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def rss():
    if sys.platform!='win32':
        import resource
        return {'lifetime_peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    class Memory(ctypes.Structure):
        _fields_=[('cb',ctypes.c_ulong),('PageFaultCount',ctypes.c_ulong)]+[(n,ctypes.c_size_t) for n in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]
    m=Memory();m.cb=ctypes.sizeof(m)
    assert ctypes.WinDLL('psapi').GetProcessMemoryInfo(ctypes.c_void_p(handle),ctypes.byref(m),m.cb)
    return {'lifetime_peak_working_set_bytes':m.PeakWorkingSetSize,'working_set_bytes':m.WorkingSetSize}

d,t,input_file=make_case()
before_digest=dataset_digest(d);template_bytes=canonical(t)
mapping={a.id:a.id for a in d.axes}
rows=measure_assignments(d,t,axis_map=mapping) # single declared warmup
reference=canonical(rows)
durations=[];cpus=[]
for _ in range(args.count):
    cpu0=time.process_time_ns();start=time.perf_counter_ns()
    current=measure_assignments(d,t,axis_map=mapping)
    durations.append(time.perf_counter_ns()-start);cpus.append(time.process_time_ns()-cpu0)
    assert canonical(current)==reference
assert dataset_digest(d)==before_digest and canonical(t)==template_bytes
if args.profile:
    profile=cProfile.Profile();profile.runcall(measure_assignments,d,t,axis_map=mapping)
    with output.with_suffix('.profile.txt').open('w') as stream:
        pstats.Stats(profile,stream=stream).sort_stats('cumulative').print_stats(30)
peak_bytes=None
if args.memory:
    tracemalloc.start()
    measured=measure_assignments(d,t,axis_map=mapping)
    current_bytes,peak_bytes=tracemalloc.get_traced_memory();tracemalloc.stop()
    assert canonical(measured)==reference
report={'arm':args.arm,'case':args.case,'affinity':{'kind':'mask' if sys.platform=='win32' else 'cpu_id','value':cpu},'platform':platform.platform(),'python':sys.version,
    'numpy':np.__version__,'scipy':scipy.__version__,'source_arm':args.arm,
    'wall_ns':durations,'cpu_ns':cpus,'input_dataset_digest':before_digest,'template_sha256':hashlib.sha256(template_bytes).hexdigest(),
    'output_sha256':hashlib.sha256(reference).hexdigest(),
    'row_status_histogram':{status:sum(r['status']==status for r in rows) for status in sorted({r['status'] for r in rows})},
    'row_count':len(rows),'output_canonical_bytes':len(reference),'rss':rss(),
    'traced_peak_bytes_separate_untimed_call':peak_bytes,'input_file':input_file,
    'assignments_sha256':hashlib.sha256((source_root/'src/nmrnext/assignments.py').read_bytes()).hexdigest(),
    'analysis_sha256':hashlib.sha256((source_root/'src/nmrnext/analysis.py').read_bytes()).hexdigest(),
    'operations_sha256':hashlib.sha256((source_root/'src/nmrnext/operations.py').read_bytes()).hexdigest()}
output.with_suffix('.json').write_bytes(canonical(report)+b'\n')
print(json.dumps({k:report[k] for k in ('arm','case','wall_ns','cpu_ns','output_sha256','traced_peak_bytes_separate_untimed_call')}))
