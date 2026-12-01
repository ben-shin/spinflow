"""Pointwise signed spectrum comparison on an explicitly shared lattice.

No interpolation, calibration fit, phase correction or amplitude normalization
is performed. Metrics describe differences, not experimental agreement.
"""
from dataclasses import dataclass, replace
import json
import math

import numpy as np

from ..analysis import dataset_digest
from ..errors import NMRNextError
from ..io import describe_dataset, read_dataset
from ..model import Dataset, DatasetHeader
from ..operations import quadrature_index_orientation

DEFAULT_MEMORY_BYTES = 256 << 20
MAX_MEMORY_BYTES = 1 << 30
MAX_VALUES = 16_777_216


def _fail(code, message, **details):
    raise NMRNextError('SPINFORGE_COMPARE_'+code, message, details=details)


def _header(value):
    if type(value) is DatasetHeader:return value
    if type(value) is Dataset:return DatasetHeader.from_dataset(value)
    _fail('INPUT', 'Comparison requires an immutable Dataset or a validated DatasetHeader')


def _coordinates(axis, unit):
    values = axis.start + np.arange(axis.size, dtype=np.float64)*axis.step
    if unit == 'ppm':
        if axis.reference_ppm is None or axis.observation_mhz is None:
            _fail('REFERENCE', f'Axis {axis.id} needs explicit observation MHz and ppm reference')
        values = axis.reference_ppm+(values-axis.reference_hz)/axis.observation_mhz
    if not np.isfinite(values).all():_fail('COORDINATES', f'Axis {axis.id} has nonfinite coordinates')
    return values


def plan_comparison(simulated_header, reference_header, *, axis_map=None, units='Hz',
                    reverse_axes=(), channels='all', allow_relative_hz=False,
                    coordinate_policy='exact', memory_bytes=DEFAULT_MEMORY_BYTES):
    """Admit 1D/2D frequency spectra using headers before loading samples.

    ``axis_map`` maps every simulated axis ID to one distinct reference ID.
    ``reverse_axes`` names simulated axes whose reference point order must be
    reversed explicitly. ``real`` compares only component zero of each input.
    Hz comparisons require equal reference triples, or an explicit declaration
    that both uncalibrated inputs share the same relative-Hz carrier frame.
    Exact float64 coordinates are the default. The explicit float64-roundoff
    policy allows only 8*eps*max(1,abs(x),abs(y)) per point for equivalent affine
    coordinate calculations. It does not cover header quantization or reference
    uncertainty, and never moves/interpolates a sample.
    """
    a,b = _header(simulated_header),_header(reference_header)
    if type(memory_bytes) is not int or not 0 < memory_bytes <= MAX_MEMORY_BYTES:
        _fail('MEMORY', 'memory_bytes must be a positive integer no greater than 1 GiB')
    if type(allow_relative_hz) is not bool:_fail('OPTIONS','allow_relative_hz must be boolean')
    if coordinate_policy not in ('exact','float64-roundoff'):_fail('OPTIONS','Unknown coordinate policy')
    if channels not in ('all','real'):_fail('CHANNELS','Select all quadrature channels or explicit real component zero')
    if len(a.axes) not in (1,2) or len(b.axes) != len(a.axes):
        _fail('DIMENSIONS','Comparison supports equal one- or two-dimensional spectra')
    ids = [axis.id for axis in a.axes]; ref_ids = [axis.id for axis in b.axes]
    if axis_map is None:
        if set(ids) != set(ref_ids):_fail('AXIS_MAP','Axis IDs differ; declare a complete simulated-to-reference axis map', simulated_axes=ids,reference_axes=ref_ids)
        axis_map = {key:key for key in ids}
    if (not isinstance(axis_map,dict) or set(axis_map)!=set(ids) or
            any(not isinstance(v,str) for v in axis_map.values()) or set(axis_map.values())!=set(ref_ids)):
        _fail('AXIS_MAP','axis_map must bijectively map every simulated axis to a reference axis')
    axis_map = dict(axis_map)
    if isinstance(units,str):units = {key:units for key in ids}
    if not isinstance(units,dict) or set(units)!=set(ids) or any(v not in ('Hz','ppm') for v in units.values()):
        _fail('UNITS','Declare Hz or calibrated ppm for every simulated axis')
    units = dict(units)
    if not isinstance(reverse_axes,(list,tuple)) or any(not isinstance(v,str) for v in reverse_axes) or len(set(reverse_axes))!=len(reverse_axes) or set(reverse_axes)-set(ids):
        _fail('ORIENTATION','reverse_axes must uniquely name existing simulated axes')
    reverse_axes = tuple(reverse_axes)
    values_a,values_b = math.prod(a.shape),math.prod(b.shape)
    if max(values_a,values_b)>MAX_VALUES:_fail('WORK','Input exceeds the fixed 16,777,216 component-value limit')
    selected = a.shape[0] if channels=='all' else 1
    count = selected*math.prod(axis.size for axis in a.axes)
    # Includes both eagerly loaded inputs, reader conversion reserve, canonical
    # paired views, float64 residual+immutable copy, metric scratch, coordinates.
    required = 2*(a.nbytes+b.nbytes)+count*64+sum(axis.size for axis in a.axes)*48+(8<<20)
    if required>memory_bytes:
        _fail('MEMORY','Comparison exceeds its declared working-array budget',required_bytes=required,memory_bytes=memory_bytes)
    ordering = [ref_ids.index(axis_map[key]) for key in ids]
    mapped_bits = tuple(axis_map[key] for key in a.complex_axes)
    if channels=='all' and set(mapped_bits)!=set(b.complex_axes):
        _fail('CHANNELS','Full comparison requires the same physical quadrature axes; choose real explicitly for real-only reference files')
    s_channels = list(range(selected))
    r_channels = ([sum(((channel>>bit)&1)<<b.complex_axes.index(axis_map[key]) for bit,key in enumerate(a.complex_axes)) for channel in s_channels]
                  if channels=='all' else [0])
    orientation_a,orientation_b = quadrature_index_orientation(a),quadrature_index_orientation(b)
    axes = []
    for axis in a.axes:
        other = b.axis(axis_map[axis.id]); unit = units[axis.id]
        if axis.role!='spectral' or other.role!='spectral' or axis.domain!='frequency' or other.domain!='frequency':
            _fail('DOMAIN','Process both inputs to frequency-domain spectral axes before comparing',axis=axis.id)
        if axis.size!=other.size:_fail('SHAPE','Axis lengths differ; select the same physical ROI on the original lattice first',axis=axis.id,simulated_size=axis.size,reference_size=other.size)
        if not axis.nucleus or not other.nucleus or axis.nucleus!=other.nucleus:
            _fail('NUCLEUS','Mapped axes must declare the same known nucleus',axis=axis.id,simulated_nucleus=axis.nucleus,reference_nucleus=other.nucleus)
        calibration_a = (axis.observation_mhz,axis.reference_ppm,axis.reference_hz)
        calibration_b = (other.observation_mhz,other.reference_ppm,other.reference_hz)
        if unit=='Hz':
            if calibration_a!=calibration_b:
                _fail('REFERENCE','Hz carrier/reference fields differ; use calibrated ppm or apply explicit referencing before comparison',axis=axis.id)
            if axis.observation_mhz is None or axis.reference_ppm is None:
                if not allow_relative_hz:_fail('REFERENCE','Uncalibrated Hz needs explicit allow_relative_hz=True to declare a shared relative frame',axis=axis.id)
        if channels=='all' and axis.id in a.complex_axes:
            sign = -1 if axis.id in reverse_axes else 1
            if orientation_a[axis.id] != sign*orientation_b[other.id]:
                _fail('QUADRATURE','Complex index handedness differs after the declared reversal; no conjugation is performed',axis=axis.id)
        left,right = _coordinates(axis,unit),_coordinates(other,unit)
        if axis.id in reverse_axes:right=right[::-1]
        difference=np.abs(left-right)
        bound=np.zeros_like(left) if coordinate_policy=='exact' else 8*np.finfo(np.float64).eps*np.maximum(1.,np.maximum(np.abs(left),np.abs(right)))
        if not np.all(difference<=bound):
            error = float(np.max(difference))
            _fail('GRID','Coordinate grids differ; comparison never interpolates or aligns them',axis=axis.id,unit=unit,max_coordinate_difference=error)
        axes.append({'simulated_axis':axis.id,'reference_axis':other.id,'unit':unit,'points':axis.size,
                     'start':float(left[0]),'end':float(left[-1]),'reference_points_reversed':axis.id in reverse_axes,
                     'max_coordinate_difference':float(np.max(difference)),'max_allowed_roundoff':float(np.max(bound)),
                     'simulated_reference':list(calibration_a),'reference_reference':list(calibration_b)})
    return {'schema_version':'1','kind':'spinforge_comparison_plan','axis_map':axis_map,'units':units,
            'reverse_axes':list(reverse_axes),'channels':channels,'allow_relative_hz':allow_relative_hz,
            'coordinate_policy':coordinate_policy,
            'simulated_channels':s_channels,'reference_channels':r_channels,'reference_axis_order':ordering,
            'simulated_shape':list(a.shape),'reference_shape':list(b.shape),'comparison_shape':[selected,*[axis.size for axis in a.axes]],
            'simulated_dtype':a.dtype.name,'reference_dtype':b.dtype.name,'residual_dtype':'float64',
            'axes':axes,'coordinate_rule':('exact float64 coordinate arrays' if coordinate_policy=='exact' else 'per-point 8*float64_eps*max(1,abs(x),abs(y)); arithmetic roundoff only; no header uncertainty'),
            'required_bytes':required,'memory_bytes':memory_bytes,'memory_scope':'Conservative working-array admission; not total process RSS'}


@dataclass(frozen=True,slots=True)
class ComparisonResult:
    simulated: Dataset
    reference: Dataset
    residual: Dataset
    _report_json: str

    @property
    def report(self):return json.loads(self._report_json)


def _metrics(left,right,delta):
    scale = max(float(np.max(np.abs(left))),float(np.max(np.abs(right))),float(np.max(np.abs(delta))))
    if scale==0:return {'rms_difference':0.,'mean_signed_difference':0.,'max_absolute_difference':0.,'relative_l2_to_reference':None,'reference_l2_zero':True}
    normalized = delta/scale
    rms = float(np.sqrt(np.mean(normalized*normalized)))*scale
    mean = float(np.mean(normalized))*scale
    maximum = float(np.max(np.abs(delta)))
    reference_scale = float(np.max(np.abs(right)))
    reference = np.divide(right,reference_scale,dtype=np.float64) if reference_scale else right
    denominator = float(np.linalg.norm(reference.ravel()))
    # Separate norm scales prevent a tiny nonzero reference from disappearing
    # when the residual is very large. An unrepresentable ratio stays null.
    relative = None
    if reference_scale:
        mantissa,exponent=math.frexp(scale)
        ref_mantissa,ref_exponent=math.frexp(reference_scale)
        ratio=(float(np.linalg.norm(normalized.ravel()))/denominator)*mantissa/ref_mantissa
        try:relative=math.ldexp(ratio,exponent-ref_exponent)
        except OverflowError:pass
    if relative is not None and not math.isfinite(relative):relative=None
    return {'rms_difference':rms,'mean_signed_difference':mean,'max_absolute_difference':maximum,
            'relative_l2_to_reference':relative,'reference_l2_zero':not bool(reference_scale)}


def compare_datasets(simulated, reference, **options):
    """Return paired canonical views and signed sim-minus-reference residual.

    Canonical views use simulation axes after declared common-coordinate matching;
    original axis records and numeric digests are retained in the report. Source
    samples are only selected/transposed/reversed, never scaled or interpolated.
    """
    if type(simulated) is not Dataset or type(reference) is not Dataset:
        _fail('INPUT','Comparison requires built-in immutable Dataset objects')
    plan = plan_comparison(simulated,reference,**options)
    a,b = simulated.data,reference.data
    if not np.isfinite(a).all() or not np.isfinite(b).all():_fail('NONFINITE','Input contains nonfinite samples')
    if plan['channels']=='real':left=a[:1]
    else:left=a
    right = np.transpose(b,(0,*[i+1 for i in plan['reference_axis_order']]))
    for index,axis in enumerate(simulated.axes):
        if axis.id in plan['reverse_axes']:right=np.flip(right,index+1)
    right=right[plan['reference_channels']]
    with np.errstate(over='ignore',invalid='ignore'):
        delta=np.subtract(left,right,dtype=np.float64)
    if not np.isfinite(delta).all():_fail('NONFINITE','Signed subtraction exceeds finite float64; samples were not rescaled')
    input_digests={'simulated':dataset_digest(simulated),'reference':dataset_digest(reference)}
    metrics=[dict(simulated_component=s,reference_component=r,**_metrics(left[i],right[i],delta[i]))
             for i,(s,r) in enumerate(zip(plan['simulated_channels'],plan['reference_channels']))]
    report={'schema_version':'1','kind':'spinforge_spectrum_comparison','plan':plan,'input_digests':input_digests,
            'source_axes':{'simulated':[axis.to_dict() for axis in simulated.axes],'reference':[axis.to_dict() for axis in reference.axes]},
            'metrics':metrics,'residual_definition':'simulated minus reference; original raw signed amplitude units',
            'amplitude_policy':'No gain, phase, normalization, baseline, threshold, or concentration conversion. Acquisition intensity units may differ.',
            'declared_intensity_units':{'simulated':simulated.metadata.get('intensity_units','undeclared raw signed units'),
                                        'reference':reference.metadata.get('intensity_units','undeclared raw signed units')},
            'interpretation':'Descriptive pointwise differences only; not a fit, experimental agreement test, concentration or scientific equivalence claim.',
            'processing':{'interpolation':False,'alignment_fit':False,'intensity_scaling':False,'phase_fit':False},
            'synthetic_inputs':{'simulated':bool(simulated.metadata.get('synthetic',False)),'reference':bool(reference.metadata.get('synthetic',False))}}
    axes=simulated.axes if plan['channels']=='all' else tuple(replace(axis,encoding='real') for axis in simulated.axes)
    bits=simulated.complex_axes if plan['channels']=='all' else ()
    orientation=quadrature_index_orientation(simulated) if bits else {}
    metadata={'comparison':{'input_digests':input_digests,'axis_map':plan['axis_map'],'units':plan['units'],
                            'channels':plan['channels'],'coordinate_frame':'simulation axes after declared common-coordinate matching',
                            'amplitude_policy':report['amplitude_policy']},'quadrature_index_orientation':orientation}
    history=[{'operation':{'op':'spinforge_compare','version':'1'},'input_digests':input_digests,'plan':plan}]
    canonical_a=Dataset(left,axes,bits,metadata={**metadata,'comparison_role':'simulated'},provenance=history)
    canonical_b=Dataset(right,axes,bits,metadata={**metadata,'comparison_role':'reference'},provenance=history)
    residual=Dataset(delta,axes,bits,metadata={**metadata,'comparison_role':'signed_residual'},provenance=history)
    report['residual_digest']=dataset_digest(residual)
    return ComparisonResult(canonical_a,canonical_b,residual,json.dumps(report,allow_nan=False,sort_keys=True))


def compare_files(simulated_path, reference_path, *, simulated_format=None, reference_format=None, **options):
    """Preflight both supported spectrum files before sample reads."""
    a=describe_dataset(simulated_path,format=simulated_format)
    b=describe_dataset(reference_path,format=reference_format)
    plan_comparison(a,b,**options)
    simulated=read_dataset(simulated_path,format=simulated_format,max_bytes=a.nbytes,expected_header=a)
    reference=read_dataset(reference_path,format=reference_format,max_bytes=b.nbytes,expected_header=b)
    return compare_datasets(simulated,reference,**options)


def compare_reference_file(simulated, reference_path, *, reference_format=None, **options):
    """Compare an in-memory simulated spectrum with a guarded supported file."""
    a=_header(simulated); b=describe_dataset(reference_path,format=reference_format)
    plan_comparison(a,b,**options)
    reference=read_dataset(reference_path,format=reference_format,max_bytes=b.nbytes,expected_header=b)
    return compare_datasets(simulated,reference,**options)
