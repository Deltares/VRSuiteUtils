import json
import shutil
from pathlib import Path

import numpy as np
import pytest

import preprocessing.api as api
from preprocessing.common_functions import read_config_file
from tests import test_data, test_results


@pytest.mark.parametrize(
    "project_folder",
    [
        pytest.param("31-1_v2", id="31-1"),
        pytest.param("35-1", id="35-1"),
        pytest.param("13-6", id="13-6"),
    ],
)
def test_bekleding_gebu_zst(
    project_folder: str, tmp_path, monkeypatch, request: pytest.FixtureRequest
):
    # read_config_file changes the working directory; restore it after the test.
    monkeypatch.chdir(Path.cwd())
    config_path = test_data.joinpath(project_folder, "preprocessor.config")
    parameters = read_config_file(config_path, ["output_map_bekleding"])
    relative_output = Path(parameters["output_map_bekleding"])
    reference_dir = config_path.parent / relative_output
    output_dir = tmp_path / relative_output

    api.run_gebu_zst(config_path, tmp_path)

    saved_results = test_results / request.node.name
    if saved_results.exists():
        shutil.rmtree(saved_results)
    shutil.copytree(tmp_path, saved_results)

    expected_files = {
        file.name
        for pattern in ("GEBU_*.json", "ZST_*.json")
        for file in reference_dir.glob(pattern)
    }
    assert expected_files, f"No reference GEBU/ZST results in {reference_dir}"
    assert {file.name for file in output_dir.glob("*.json")} == expected_files

    for filename in sorted(expected_files):
        actual = json.loads((output_dir / filename).read_text())
        expected = json.loads((reference_dir / filename).read_text())
        np.testing.assert_equal(actual, expected, err_msg=filename)

