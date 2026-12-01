"""Sequential full pick_peaks comparison against the unchanged source oracle.

Both analysis modules use the same exact Dataset and unchanged dependencies;
only the candidate analysis module is loaded under a separate private name.
"""
import argparse
import ctypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import statistics
import sys
import time
import tracemalloc

p=argparse.ArgumentParser()
p.add_argument('--before-root',type=Path,required=True)
p.add_argument('--after-root',type=Path,required=True)
p.add_argument('--input-path',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--pairs',type=int,default=7)
args=p.parse_args()
assert args.pairs>=0
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[key]='1'
if sys.platform=='win32':
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    handle=kernel.GetCurrentProcess()
    mask=ctypes.c_size_t();system=ctypes.c_size_t()
    assert kernel.GetProcessAffinityMask(ctypes.c_void_p(handle),ctypes.byref(mask),ctypes.byref(system))
    affinity=mask.value & -mask.value
    assert kernel.SetProcessAffinityMask(ctypes.c_void_p(handle),ctypes.c_size_t(affinity))
else:
    affinity=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{affinity})
for member in ('model.py','operations.py','_identity.py','errors.py','regions.py','io/__init__.py'):
    assert (args.before_root/'src/nmrnext'/member).read_bytes()==(args.after_root/'src/nmrnext'/member).read_bytes()
sys.path.insert(0,str(args.before_root.resolve()/'src'))
import numpy as np
import scipy
import nmrnext.analysis as old
from nmrnext.model import Axis,Dataset
from nmrnext.errors import NMRNextError
spec=importlib.util.spec_from_file_location('nmrnext._picker_candidate',args.after_root/'src/nmrnext/analysis.py')
new=importlib.util.module_from_spec(spec);spec.loader.exec_module(new)

def dataset(values):
    a=np.asarray(values,dtype=np.float64)
    return Dataset(a[None,...],[Axis(str(i),n,domain='frequency',unit='Hz',step=(-1 if i%2 else 2)) for i,n in enumerate(a.shape)])

rng=np.random.default_rng(20261130)
data=rng.normal(0,.1,(512,512))
for x in range(8,505,8):
    for y in range(8,505,8): data[x,y]=10 if (x+y)%16 else -10
# Include true plateaus among ordinary isolated extrema.
data[34:36,34:36]=12;data[49:52,51:54]=-13
large=dataset(data)
mixed=rng.normal(0,.01,(48,64));mixed[2:4,2:4]=5;mixed[2,5]=7
mixed[0,30]=-6;mixed[20,20]=9;mixed[10,10]=7
mask=np.ones_like(mixed,dtype=bool);mask[18:23,18:23]=False;mask[20,20]=True;mask[10,11]=False
small=dataset([0.,3.,0.,-4.,-0.,2.,0.])
cases=[('small',small,{'sign':'both','threshold':1.}),
       ('many',large,{'sign':'both','threshold':1.,'max_peaks':10000}),
       ('default_threshold',large,{'sign':'both','max_peaks':10000}),
       ('plateau_mask_edge',dataset(mixed),{'sign':'both','threshold':1.,'mask':mask}),
       ('explicit_noise_mask',dataset(mixed),{'sign':'both','noise_mask':np.indices(mixed.shape)[0]>30}),
       ('constant',dataset(np.ones((8,8))),{}),
       ('all_excluded',dataset(mixed),{'mask':np.zeros_like(mask)}),
       ('isolated_mask_islands',dataset([0,3,0,0,4,0,0,5,0]),{'mask':np.array([0,1,0,0,1,0,0,1,0],dtype=bool),'baseline':'none','threshold':0.}),
       ('truncated_ties',dataset([0,4,0,-4,0,4,0,-4,0]),{'sign':'both','threshold':0.,'max_peaks':2}),
       ('invalid_threshold',small,{'threshold':-1.}),
       ('invalid_baseline',small,{'baseline':'unknown'}),
       ('too_many_candidates',dataset(np.tile([1.,0.],(512,256)) * np.tile([1.,0.],256)[:,None]),{'threshold':.5,'baseline':'none'})]
from nmrnext.io import read_dataset
from nmrnext.regions import select_analysis_region
raw_hash=hashlib.sha256(args.input_path.read_bytes()).hexdigest()
assert raw_hash=='7baaaf03137561a39a362ee35dfff0c5a7e480c3c2e0e9fdfe9befc7f6c503b8'
public=read_dataset(args.input_path,format='nmrpipe-real')
roi,_=select_analysis_region(public,{public.axes[0].id:[1200,1455],public.axes[1].id:[1800,2311]})
trace=Dataset(public.data[:,1292,:],[public.axes[1]],(),public.metadata,public.provenance)
cases.extend([('public_2d_roi',roi,{'sign':'both'}),('public_1d_trace',trace,{'sign':'both'})])

def call(function,d,kwargs):
    try: return function(d,**kwargs)
    except NMRNextError as error: return {'error':error.to_dict()}

def canonical(value): return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
output={'schema_version':1,'endpoint':'pick_peaks full public function entry through complete report or typed error',
    'python':sys.version,'numpy':np.__version__,'scipy':scipy.__version__,'platform':platform.platform(),
    'affinity':{'kind':'mask' if sys.platform=='win32' else 'cpu_id','value':affinity},
    'source_sha256':{arm:hashlib.sha256((root/'src/nmrnext/analysis.py').read_bytes()).hexdigest() for arm,root in [('before',args.before_root),('after',args.after_root)]},
    'public_input_sha256':raw_hash,'cases':{}}
for name,d,kwargs in cases:
    digest=old.dataset_digest(d)
    functions={'before':old.pick_peaks,'after':new.pick_peaks}
    reference=call(functions['before'],d,kwargs)
    encoded=canonical(reference)
    assert canonical(call(functions['after'],d,kwargs))==encoded
    times={'before':[],'after':[]}
    for pair in range(args.pairs):
        for arm in (('before','after') if pair%2==0 else ('after','before')):
            start=time.perf_counter_ns();report=call(functions[arm],d,kwargs);elapsed=time.perf_counter_ns()-start
            times[arm].append(elapsed)
            assert canonical(report)==encoded
    assert old.dataset_digest(d)==digest
    peaks={}
    for arm in functions:
        tracemalloc.start();report=call(functions[arm],d,kwargs)
        _,peaks[arm]=tracemalloc.get_traced_memory();tracemalloc.stop()
        assert canonical(report)==encoded
    output['cases'][name]={'wall_ns':times,'median_ns':{arm:statistics.median(v) if v else None for arm,v in times.items()},
        'canonical_output_sha256':hashlib.sha256(encoded).hexdigest(),'canonical_output_bytes':len(encoded),
        'exact_canonical_bytes_equal':True,'input_dataset_digest':digest,'shape':list(d.data.shape),
        'peak_count':len(reference.get('peaks',[])),'error':reference.get('error'),'flags':reference.get('flags'),
        'traced_peak_bytes_separate_untimed_call':peaks}
    print(json.dumps({name:output['cases'][name]}),flush=True)
output['memory_scope']='Per-arm tracemalloc peaks are separate untimed API calls; not total resident or aggregate memory'
if sys.platform!='win32':
    import resource
    output['shared_process_lifetime_peak_rss_kib']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    output['rss_scope']='One shared process across both arms and fixtures; not an arm-specific or operation-only comparison'
args.output.write_text(json.dumps(output,indent=2)+'\n')
