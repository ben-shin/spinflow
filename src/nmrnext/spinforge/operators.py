"""Spin-half Cartesian products in declared left-to-right tensor order."""
from itertools import product
from types import MappingProxyType
import numpy as np
from ..errors import NMRNextError
from .project import MAX_SPINS


def _local_operators():
    matrices = {
        'e': np.eye(2, dtype=np.complex128),
        'x': np.array([[0, 1], [1, 0]], dtype=np.complex128) / 2,
        'y': np.array([[0, -1j], [1j, 0]], dtype=np.complex128) / 2,
        'z': np.diag([0.5, -0.5]).astype(np.complex128),
        '+': np.array([[0, 1], [0, 0]], dtype=np.complex128),
        '-': np.array([[0, 0], [1, 0]], dtype=np.complex128),
    }
    return MappingProxyType({
        key: np.frombuffer(value.tobytes(), dtype=np.complex128).reshape(2, 2)
        for key, value in matrices.items()
    })


LOCAL = _local_operators()


def _validate_density(density, spin_count):
    if (not isinstance(density, np.ndarray) or density.shape != (2**spin_count,)*2
            or not np.issubdtype(density.dtype, np.number) or not np.isfinite(density).all()):
        raise NMRNextError('INVALID_SPINFORGE_OPERATOR', 'Density must be a finite numeric matrix matching the declared spins')


def _validate_spec(spin_ids, operators, axes):
    if (type(spin_ids) not in (tuple, list) or not 1 <= len(spin_ids) <= MAX_SPINS
            or any(type(identity) is not str or not identity or len(identity) > 32 for identity in spin_ids)
            or len(set(spin_ids)) != len(spin_ids)):
        raise NMRNextError('INVALID_SPINFORGE_OPERATOR', 'Specify one to four distinct bounded spin IDs')
    if (type(operators) is not dict or set(operators) - set(spin_ids)
            or any(type(axis) is not str or axis not in axes for axis in operators.values())):
        raise NMRNextError('INVALID_SPINFORGE_OPERATOR', 'Unknown spin or operator symbol')


def tensor_operator(spin_ids, operators):
    """Unscaled tensor product, including physical I+ = Ix+iIy and I-.

    Omitted spins contribute identity. Unlike product_operator's Cartesian
    inspection basis, no 2**(k-1) multiplier is applied to ladder products.
    """
    _validate_spec(spin_ids, operators, 'exyz+-')
    value = np.ones((1, 1), dtype=np.complex128)
    for identity in spin_ids:
        value = np.kron(value, LOCAL[operators.get(identity, 'e')])
    return value

def product_operator(spin_ids, operators):
    """Scaled Cartesian basis: 2**(k-1) times k nonidentity spin factors."""
    _validate_spec(spin_ids, operators, 'xyz')
    value = tensor_operator(spin_ids, operators)
    count = len(operators)
    return value * (2 ** (count - 1) if count else 1)

def spin_operators(spin_ids):
    _validate_spec(spin_ids, {}, 'xyz+-')
    return {identity: {axis: tensor_operator(spin_ids, {identity: axis}) for axis in 'xyz+-'} for identity in spin_ids}

def decompose(rho, spin_ids):
    _validate_spec(spin_ids, {}, 'xyz')
    _validate_density(rho, len(spin_ids))
    result = []
    for axes in product('exyz', repeat=len(spin_ids)):
        operators = {identity: axis for identity, axis in zip(spin_ids, axes) if axis != 'e'}
        basis = product_operator(spin_ids, operators)
        coefficient = np.vdot(basis, rho) / np.vdot(basis, basis)
        count = len(operators)
        label = (str(2 ** (count - 1)) + ' ' if count > 1 else '') + ' '.join((k + v for k, v in operators.items())) if count else 'E'
        result.append({'label': label, 'operators': operators, 'coefficient_real': float(coefficient.real), 'coefficient_imag': float(coefficient.imag)})
    return result

def coherences(rho, spins):
    if type(spins) is not list or not 1 <= len(spins) <= MAX_SPINS:
        raise NMRNextError('INVALID_SPINFORGE_OPERATOR', 'Coherence inspection requires one to four spins')
    if any(type(spin) is not dict or type(spin.get('id')) is not str or type(spin.get('isotope')) is not str or not 1 <= len(spin['isotope']) <= 32 for spin in spins):
        raise NMRNextError('INVALID_SPINFORGE_OPERATOR', 'Coherence inspection requires explicit isotope labels')
    _validate_spec([spin['id'] for spin in spins], {}, 'xyz')
    _validate_density(rho, len(spins))
    isotopes = tuple(dict.fromkeys((spin['isotope'] for spin in spins)))
    dimension = len(rho)
    magnetization = []
    for state in range(dimension):
        m = {isotope: 0.0 for isotope in isotopes}
        for i, spin in enumerate(spins):
            m[spin['isotope']] += 0.5 if not state >> len(spins) - 1 - i & 1 else -0.5
        magnetization.append(m)
    blocks = {}
    for row in range(dimension):
        for col in range(dimension):
            order = tuple((int(magnetization[row][isotope] - magnetization[col][isotope]) for isotope in isotopes))
            if order not in blocks:
                blocks[order] = np.zeros_like(rho)
            blocks[order][row, col] = rho[row, col]
    total = float(np.vdot(rho, rho).real)
    result = []
    for order, block in sorted(blocks.items()):
        weight = float(np.vdot(block, block).real)
        result.append({'orders': dict(zip(isotopes, order)), 'norm_squared': weight, 'fraction': weight / total if total else 0.0, 'density_real': block.real.tolist(), 'density_imag': block.imag.tolist()})
    return result
