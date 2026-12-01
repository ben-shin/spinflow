"""Headless, sequential A/B contour benchmark; optional real offscreen Qt draw.

Pass two explicit directories containing nmrnext/, normally each checkout's src/.
Existing NumPy is required. No installation, source mutation or acquisition fetch.
"""
import argparse,gc,hashlib,importlib.util,json,os,platform,statistics,sys,time,tracemalloc
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--reference-source','--reference',type=Path,required=True)
p.add_argument('--candidate-source','--candidate',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--repeats',type=int,default=9)
p.add_argument('--qt',action='store_true')
p.add_argument('--memory-arm',choices=('reference','candidate'))
a=p.parse_args()
assert 3<=a.repeats<=25
reference_root=a.reference_source.resolve(strict=True)
candidate_root=a.candidate_source.resolve(strict=True)
if (reference_root/'src/nmrnext').is_dir():reference_root=reference_root/'src'
if (candidate_root/'src/nmrnext').is_dir():candidate_root=candidate_root/'src'
sys.path.insert(0,str(candidate_root))
import numpy as np
from nmrnext import _viewport as candidate
from nmrnext.model import Axis,Dataset
assert Path(candidate.__file__).resolve()==candidate_root/'nmrnext/_viewport.py'
old_path=reference_root/'nmrnext/_viewport.py'
spec=importlib.util.spec_from_file_location('nmrnext._viewport_benchmark_reference',old_path)
reference=importlib.util.module_from_spec(spec);sys.modules[spec.name]=reference;spec.loader.exec_module(reference)
def digest(b):return hashlib.sha256(b).hexdigest()
def peak_working_set():
    if sys.platform=='win32':
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[(n,ctypes.c_size_t)for n in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage','PrivateUsage')]
        kernel=ctypes.WinDLL('kernel32');kernel.GetCurrentProcess.restype=wintypes.HANDLE
        api=ctypes.WinDLL('psapi').GetProcessMemoryInfo
        api.argtypes=(wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD)
        info=Counters();info.cb=ctypes.sizeof(info)
        assert api(kernel.GetCurrentProcess(),ctypes.byref(info),info.cb)
        return {'bytes':info.PeakWorkingSetSize,'method':'GetProcessMemoryInfo.PeakWorkingSetSize'}
    import resource
    value=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {'bytes':int(value*(1 if sys.platform=='darwin' else 1024)),'method':'getrusage(RUSAGE_SELF).ru_maxrss'}
def check(old,new):
    for name in ('positive','negative'):
        x,y=getattr(old,name),getattr(new,name)
        assert x.shape==y.shape and x.dtype==y.dtype and x.tobytes()==y.tobytes()
        assert not y.flags.writeable
    for name in ('coordinates','edges'):
        for x,y in zip(getattr(old,name),getattr(new,name)):assert x.tobytes()==y.tobytes()
    for name in ('units','strides','sampled','rect'):assert getattr(old,name)==getattr(new,name)
def make(shape):
    y=np.linspace(-1,1,shape[0],dtype=np.float32)[:,None]
    x=np.linspace(-1,1,shape[1],dtype=np.float32)[None,:]
    values=(8*np.exp(-((y-.15)**2/.04+(x+.25)**2/.008))-6*np.exp(-((y+.3)**2/.01+(x-.2)**2/.03))).astype(np.float32)
    values[17,29]=10.;values[-21,-31]=-9.;values[::31,::37]=-0.
    return Dataset(values[None],(Axis('y',shape[0],domain='frequency',unit='Hz',step=-1.),Axis('x',shape[1],domain='frequency',unit='Hz',step=1.)))
def measure(calls):
    samples=[[],[]]
    for call in calls:call()
    for iteration in range(a.repeats):
        for arm in ((0,1)if iteration%2==0 else(1,0)):
            begin=time.perf_counter_ns();calls[arm]();samples[arm].append(time.perf_counter_ns()-begin)
    return {'reference_ns':samples[0],'candidate_ns':samples[1],
            'reference_median_ms':statistics.median(samples[0])/1e6,
            'candidate_median_ms':statistics.median(samples[1])/1e6,
            'speedup':statistics.median(samples[0])/statistics.median(samples[1])}
if a.memory_arm:
    data=make((2048,4096));module=reference if a.memory_arm=='reference'else candidate
    frame=module.display_frame(data,0,[(-1906.,-113.),(257.,3765.)])
    before=peak_working_set();result=module.contour_frame(data,0,frame);after=peak_working_set()
    report={'arm':a.memory_arm,'process_lifetime_peak_before_call':before,'process_lifetime_peak_after_call':after,
            'scope':'fresh-process lifetime peak including interpreter, imports and source construction; not kernel-only allocation or subtraction estimate',
            'source_bytes':data.data.nbytes,'positive_digest':digest(result.positive.tobytes()),'negative_digest':digest(result.negative.tobytes()),
            'reference_sha256':digest(old_path.read_bytes()),'candidate_sha256':digest(Path(candidate.__file__).read_bytes())}
    a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report));raise SystemExit(0)
source=make((2048,4096));fast=make((2304,4608))
workloads=[('full_irregular',source,None),('zoom_irregular',source,[(-1906.,-113.),(257.,3765.)]),('full_existing_fast',fast,None)]
results=[]
for name,data,ranges in workloads:
    before=digest(data.data.tobytes())
    f0=reference.display_frame(data,0,ranges);f1=candidate.display_frame(data,0,ranges)
    calls=[lambda:reference.contour_frame(data,0,f0),lambda:candidate.contour_frame(data,0,f1)]
    old,new=calls[0](),calls[1]();check(old,new)
    row=measure(calls);peaks=[]
    for call in calls:
        gc.collect();tracemalloc.start();call();_,peak=tracemalloc.get_traced_memory();tracemalloc.stop();peaks.append(peak)
    assert digest(data.data.tobytes())==before
    row.update(name=name,shape=data.data.shape,ranges=ranges,grid_shape=new.positive.shape,strides=new.strides,
               source_bytes=data.data.nbytes,output_array_bytes=sum(v.nbytes for v in(new.positive,new.negative,*new.coordinates,*new.edges)),
               exact_output_bytes=True,source_immutable=True,traced_peak_bytes_reference_candidate=peaks)
    results.append(row)
qt=None
if a.qt:
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6 import QtWidgets
    from nmrnext import gui
    app=QtWidgets.QApplication.instance()or QtWidgets.QApplication([])
    window=gui.Workbench();window.load_dataset_now(source);window._viewport_timer.stop()
    f0=reference.display_frame(source,0,workloads[1][2]);f1=candidate.display_frame(source,0,workloads[1][2])
    def draw(fn,frame):
        gui.contour_frame=fn;window._draw_contours(frame)
    geometry=[]
    for fn,frame in ((reference.contour_frame,f0),(candidate.contour_frame,f1)):
        draw(fn,frame);paths=[]
        for item in window._viewport_contours:
            path=item.path();paths.append([(path.elementAt(i).type.value,path.elementAt(i).x,path.elementAt(i).y)for i in range(path.elementCount())])
        geometry.append(paths)
    assert geometry[0]==geometry[1]
    qt=measure([lambda:draw(reference.contour_frame,f0),lambda:draw(candidate.contour_frame,f1)])
    qt.update(exact_path_elements=True,scope='_draw_contours CPU call only, not event-to-screen latency or frame rate')
    gui.contour_frame=candidate.contour_frame;window.close();window.deleteLater();app.processEvents()
report={'python':sys.version,'numpy':np.__version__,'platform':platform.platform(),
        'reference_file':'src/nmrnext/_viewport.py','reference_sha256':digest(old_path.read_bytes()),
        'candidate_file':'src/nmrnext/_viewport.py','candidate_sha256':digest(Path(candidate.__file__).read_bytes()),
        'environment':{k:os.environ.get(k)for k in('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','QT_QPA_PLATFORM')},
        'aggregation':results,'qt_draw':qt,'process_lifetime_peak':peak_working_set(),
        'memory_scope':'tracemalloc separate untimed call; includes traced NumPy scratch, excludes resident source/Qt opaque allocations; not process RSS',
        'timing_scope':'single host sequential alternating arms, one warmup each, fixed caps/precision/levels; no timing during memory tracing'}
a.output.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'aggregation':[{k:r[k]for k in('name','reference_median_ms','candidate_median_ms','speedup')}for r in results],'qt_draw':qt}))
