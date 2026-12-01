"""Literal signed comparisons, coordinate admission, and immutable inputs."""
from dataclasses import replace
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from nmrnext.errors import NMRNextError
from nmrnext.io import write_dataset
from nmrnext.model import Axis,Dataset,DatasetHeader
from nmrnext.spinforge.compare import compare_datasets,compare_files,compare_reference_file,plan_comparison


def spectrum(values,*,start=0.,step=1.,dtype='float64',calibrated=True):
    a=Axis('H',len(values),domain='frequency',unit='Hz',nucleus='1H',encoding='real',start=start,step=step,
           observation_mhz=600. if calibrated else None,reference_ppm=4.7 if calibrated else None)
    return Dataset(np.array([values],dtype=dtype),[a])


def test_signed_1d_metrics_are_literal_no_gain_or_sign_fit():
    a=spectrum([2.,-4.,0.,8.]);b=spectrum([1.,-2.,-1.,4.],dtype='float32')
    olda=a.data.tobytes();oldb=b.data.tobytes()
    result=compare_datasets(a,b)
    np.testing.assert_array_equal(result.residual.data,[[1.,-2.,1.,4.]])
    m=result.report['metrics'][0]
    assert m['rms_difference']==pytest.approx(np.sqrt(22/4))
    assert m['mean_signed_difference']==1.
    assert m['max_absolute_difference']==4.
    assert m['relative_l2_to_reference']==pytest.approx(1.)
    assert result.reference.data.dtype==np.float32
    assert result.residual.data.dtype==np.float64
    assert a.data.tobytes()==olda and b.data.tobytes()==oldb
    assert not result.residual.data.flags.writeable
    report=result.report;report['metrics'].clear()
    assert result.report['metrics']


def test_all_2d_channels_permute_axis_bits_and_explicit_point_reversal():
    axes=[Axis('N',3,domain='frequency',unit='Hz',nucleus='15N',observation_mhz=60.,reference_ppm=118.),
          Axis('H',4,domain='frequency',unit='Hz',nucleus='1H',observation_mhz=600.,reference_ppm=4.7)]
    data=np.arange(48,dtype=float).reshape(4,3,4)-24
    a=Dataset(data,axes,['N','H'])
    other_axes=[replace(axes[1],id='x',start=3.,step=-1.),replace(axes[0],id='y')]
    other=data[[0,2,1,3]].transpose(0,2,1)[:,::-1,:]
    b=Dataset(other,other_axes,['x','y'])
    opts={'axis_map':{'N':'y','H':'x'},'reverse_axes':['H']}
    result=compare_datasets(a,b,**opts)
    np.testing.assert_array_equal(result.reference.data,a.data)
    np.testing.assert_array_equal(result.residual.data,np.zeros_like(data))
    assert result.report['plan']['reference_channels']==[0,2,1,3]
    with pytest.raises(NMRNextError):compare_datasets(a,b,axis_map=opts['axis_map'])
    changed=other.copy();changed[2,0,0]-=3
    result=compare_datasets(a,Dataset(changed,other_axes,['x','y']),**opts)
    assert result.residual.data[1,0,3]==3
    assert np.count_nonzero(result.residual.data)==1


def test_real_only_projection_is_explicit_and_reported():
    a=spectrum([1,-2,3])
    complex_a=Dataset(np.stack((a.data[0],np.array([7,8,9]))),[replace(a.axes[0],encoding='complex')],['H'])
    with pytest.raises(NMRNextError,match='quadrature'):compare_datasets(complex_a,a)
    result=compare_datasets(complex_a,a,channels='real')
    assert result.report['plan']['simulated_channels']==[0]
    assert result.residual.complex_axes==()
    assert result.residual.data.shape==(1,3)


@pytest.mark.parametrize('change',[{'start':.01},{'step':1.01},{'nucleus':'13C'},{'domain':'time','unit':'s'},{'reference_ppm':4.8}])
def test_incompatible_grid_or_physical_reference_is_refused(change):
    a=spectrum([1,2,3]);b=Dataset(a.data,[replace(a.axes[0],**change)])
    with pytest.raises(NMRNextError):compare_datasets(a,b)


def test_ppm_can_compare_explicit_different_field_grids_but_hz_cannot():
    a=spectrum([1,2,3],start=0,step=600)
    b=Dataset(a.data,[replace(a.axes[0],step=500,observation_mhz=500)])
    with pytest.raises(NMRNextError,match='reference fields'):compare_datasets(a,b)
    result=compare_datasets(a,b,units='ppm')
    np.testing.assert_array_equal(result.residual.data,[[0,0,0]])
    assert result.report['plan']['axes'][0]['unit']=='ppm'


def test_relative_hz_requires_explicit_shared_frame_declaration():
    a=spectrum([1,2,3],calibrated=False)
    with pytest.raises(NMRNextError,match='allow_relative_hz'):compare_datasets(a,a)
    assert compare_datasets(a,a,allow_relative_hz=True).report['plan']['allow_relative_hz'] is True
    with pytest.raises(NMRNextError):compare_datasets(a,a,units='ppm',allow_relative_hz=True)


def test_fixed_roundoff_policy_is_opt_in_and_rejects_beyond_bound():
    a=spectrum([1,2,3],start=100.,step=.1)
    b=Dataset(a.data,[replace(a.axes[0],start=np.nextafter(100.,np.inf))])
    with pytest.raises(NMRNextError,match='grids differ'):compare_datasets(a,b)
    r=compare_datasets(a,b,coordinate_policy='float64-roundoff')
    assert 0<r.report['plan']['axes'][0]['max_coordinate_difference']<=r.report['plan']['axes'][0]['max_allowed_roundoff']
    c=Dataset(a.data,[replace(a.axes[0],start=100.+100*np.finfo(float).eps*100)])
    with pytest.raises(NMRNextError):compare_datasets(a,c,coordinate_policy='float64-roundoff')


def test_memory_and_work_admission_are_header_only_before_sample_load():
    a=spectrum([1,2,3]);header=DatasetHeader.from_dataset(a)
    with patch('nmrnext.spinforge.compare.describe_dataset',return_value=header),patch('nmrnext.spinforge.compare.read_dataset') as reader:
        with pytest.raises(NMRNextError,match='budget'):compare_files('a','b',memory_bytes=1024)
        reader.assert_not_called()
    large=DatasetHeader([replace(a.axes[0],size=16_777_217)],dtype='float32')
    with pytest.raises(NMRNextError,match='value limit'):plan_comparison(large,large,memory_bytes=1<<30)


def test_nonfinite_and_overflow_refused_without_rescaling():
    with pytest.raises(NMRNextError):spectrum([1,np.nan])
    a=spectrum([1e308,-1e308]);b=spectrum([-1e308,1e308])
    with pytest.raises(NMRNextError,match='subtraction'):compare_datasets(a,b)
    # Float32 raw values are promoted exactly; their difference remains finite.
    a=spectrum([3e38,-3e38],dtype='float32');b=spectrum([-3e38,3e38],dtype='float32')
    result=compare_datasets(a,b)
    assert result.report['metrics'][0]['relative_l2_to_reference']==pytest.approx(2.)


def test_zero_reference_norm_not_replaced_by_hidden_floor():
    result=compare_datasets(spectrum([1,-1]),spectrum([0,0]))
    assert result.report['metrics'][0]['relative_l2_to_reference'] is None
    assert result.report['metrics'][0]['reference_l2_zero'] is True
    assert result.report['metrics'][0]['rms_difference']==1


def test_unrepresentable_relative_ratio_does_not_mislabel_nonzero_reference():
    result=compare_datasets(spectrum([1e300,-1e300]),spectrum([1e-300,-1e-300]))
    metric=result.report['metrics'][0]
    assert metric['relative_l2_to_reference'] is None
    assert metric['reference_l2_zero'] is False
    assert metric['rms_difference']==1e300


def test_native_reference_files_preserve_header_guard_and_literal_residual():
    a=spectrum([1,-2,3]);b=spectrum([.5,-1,2.5])
    with tempfile.TemporaryDirectory() as directory:
        x,y=Path(directory)/'a.nmrh5',Path(directory)/'b.nmrh5'
        write_dataset(a,x);write_dataset(b,y)
        result=compare_files(x,y)
        np.testing.assert_array_equal(result.residual.data,[[.5,-1,.5]])
        again=compare_reference_file(a,y)
        assert again.report['input_digests']==result.report['input_digests']
        mismatch=spectrum([1,2,3,4]);write_dataset(mismatch,Path(directory)/'wrong.nmrh5')
        with patch('nmrnext.spinforge.compare.read_dataset') as reader:
            with pytest.raises(NMRNextError,match='lengths differ'):compare_reference_file(a,Path(directory)/'wrong.nmrh5')
            reader.assert_not_called()
