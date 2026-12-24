import pandas as pd
import pytest

from preprocessing.step2_mechanism_data.revetments.project_utils.readSteentoetsFile import (
    read_steentoets_file,
)


@pytest.fixture
def steentoets_input(monkeypatch):
    def set_profile(bottom, top, slopes, overschot=None):
        size = len(slopes)
        data = pd.DataFrame(
            {
                "dwp_oi": ["profile"] * size,
                "Zo_oi": bottom,
                "Zb_oi": top,
                "tana_oi": slopes,
                "Bsegment_oi": [2.0] * size,
                "toplaagtype_oi": [27.1] * (size - 1) + [20.0],
                "D_oi": [0.5] * size,
                "rho_oi": [2650.0] * size,
                "Unnamed: 77": [1.0] * size,
                "Unnamed: 93": overschot if overschot is not None else [0.0] * size,
            },
            index=range(10, 10 + 2 * size, 2),
        )
        monkeypatch.setattr(pd, "read_excel", lambda *args, **kwargs: data.copy())

    return set_profile


@pytest.mark.parametrize(
    "bottom,top,slopes,expected_bottom,expected_top,expected_slopes",
    [
        pytest.param(
            [0.0, 1.0],
            [1.0, 2.0],
            [0.5, 0.5],
            [0.0, 1.0],
            [1.0, 2.0],
            [0.5, 0.5],
            id="unchanged-slope",
        ),
        pytest.param(
            [0.0, 1.0],
            [1.0, 1.0],
            [0.5, 0.0],
            [0.0, 1.0],
            [1.0, 1.002],
            [0.5, 0.001],
            id="horizontal-crest",
        ),
        pytest.param(
            [0.0, 1.0, 1.0],
            [1.0, 1.0, 2.0],
            [0.5, 0.0, 0.5],
            [0.0, 1.0, 1.002],
            [1.0, 1.002, 2.0],
            [0.5, 0.001, 0.5],
            id="single-berm",
        ),
        pytest.param(
            [0.0, 1.0, 1.0, 1.0],
            [1.0, 1.0, 1.0, 2.0],
            [0.5, 0.0, 0.0, 0.5],
            [0.0, 1.0, 1.002, 1.004],
            [1.0, 1.002, 1.004, 2.0],
            [0.5, 0.001, 0.001, 0.5],
            id="consecutive-berms",
        ),
    ],
)
def test_read_steentoets_corrects_horizontal_segments(
    steentoets_input,
    bottom,
    top,
    slopes,
    expected_bottom,
    expected_top,
    expected_slopes,
):
    steentoets_input(bottom, top, slopes)

    result = read_steentoets_file("Steentoets_20.1.1.xlsx", "profile")

    # Reference: each corrected 2 m segment rises by 0.001 * 2 = 0.002 m.
    assert result["Zo"].tolist() == pytest.approx(expected_bottom, rel=0, abs=1e-12)
    assert result["Zb"].tolist() == pytest.approx(expected_top, rel=0, abs=1e-12)
    assert result["tana"].tolist() == pytest.approx(expected_slopes, rel=0, abs=1e-12)


def test_read_steentoets_limits_excess_thickness_for_stone(steentoets_input):
    steentoets_input([0.0, 1.0], [1.0, 2.0], [0.5, 0.5], overschot=[11.0, 11.0])

    result = read_steentoets_file("Steentoets_20.1.1.xlsx", "profile")

    # Only stone is capped at 90% of the existing 0.5 m thickness.
    assert result["overschot"].tolist() == pytest.approx([0.45, 11.0], rel=0, abs=1e-12)
    assert result.loc[0, "D_voldoet"] == pytest.approx(0.05, rel=0, abs=1e-12)
