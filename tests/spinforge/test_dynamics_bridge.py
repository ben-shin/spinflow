"""Unqualified indirect dynamics are refused rather than silently projected."""
import pytest
from nmrnext.errors import NMRNextError
from nmrnext.spinforge.states import example_states_project,validate_states_project


def test_states_explicit_dynamics_is_refused_at_its_own_boundary():
    project=example_states_project(points1=2,points2=4)
    project['dynamics']={'model':'local_unital_lindblad_v1','relaxation':[{'spin':'H','t1_s':1.,'t2_s':.5}]}
    with pytest.raises(NMRNextError)as caught:validate_states_project(project)
    assert caught.value.code=='INVALID_SPINFORGE_STATES'
