"""Tests for how the Nextflow head job for raredisease is started (GMCK branch):
environment variables from the config, no conda when conda_env is not set, and the
head job's partition and excluded nodes."""

import pytest

from cg.meta.workflow.nf_handlers import NextflowHandler
from cg.meta.workflow.raredisease import RarediseaseAnalysisAPI
from cg.models.cg_config import CGConfig
from cg.models.nf_analysis import NfCommandArgs


@pytest.fixture
def analysis_api(raredisease_context: CGConfig) -> RarediseaseAnalysisAPI:
    return raredisease_context.meta_apis["analysis_api"]


def _start_head_job(analysis_api: RarediseaseAnalysisAPI, case_id: str, mocker) -> dict:
    """Start the head job with execute_head_job mocked; return its keyword arguments."""
    mocker.patch.object(analysis_api, "get_slurm_qos_for_case", return_value="normal")
    execute = mocker.patch.object(NextflowHandler, "execute_head_job", return_value=1)
    analysis_api._run_analysis_with_nextflow(
        case_id=case_id,
        command_args=NfCommandArgs(profile="singularity", work_dir="work"),
        dry_run=True,
    )
    return execute.call_args.kwargs


def test_nextflow_env_is_exported(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    # GIVEN Nextflow environment variables in the config, one with a space
    analysis_api.nextflow_env = {
        "NXF_OFFLINE": "true",
        "NXF_PLUGINS_DIR": "/gpfs/plugins dir/",
    }

    # WHEN starting the head job
    commands: str = _start_head_job(analysis_api, raredisease_case_id, mocker)["commands"]

    # THEN the variables are exported, quoted for the shell, before Nextflow starts
    assert "export NXF_OFFLINE=true;" in commands
    assert "export NXF_PLUGINS_DIR='/gpfs/plugins dir/';" in commands
    assert commands.index("export NXF_OFFLINE") < commands.index(analysis_api.nextflow_binary_path)
    # AND the JVM settings cg always sets are kept
    assert "export NXF_JVM_ARGS=" in commands


def test_no_conda_activation_without_conda_env(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    # GIVEN no conda environment or conda binary
    analysis_api.conda_env = None
    analysis_api.conda_binary = None

    # WHEN starting the head job
    commands: str = _start_head_job(analysis_api, raredisease_case_id, mocker)["commands"]

    # THEN Nextflow runs without activating conda
    assert "source activate" not in commands
    assert "conda run" not in commands


def test_head_job_partition_and_exclude(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    # GIVEN a partition and nodes to exclude for the head job
    analysis_api.head_job_partition = "head"
    analysis_api.head_job_exclude = "node01,node04"

    # WHEN starting the head job
    kwargs: dict = _start_head_job(analysis_api, raredisease_case_id, mocker)

    # THEN they are passed to the head job
    assert kwargs["partition"] == "head"
    assert kwargs["exclude"] == "node01,node04"


def test_head_job_sbatch_has_partition_and_exclude(tmp_path, mocker):
    # GIVEN a head job with a partition and excluded nodes
    submit = mocker.patch("cg.meta.workflow.nf_handlers.SlurmAPI.submit_sbatch", return_value=1)

    # WHEN executing the head job
    NextflowHandler.execute_head_job(
        case_id="case",
        case_directory=tmp_path,
        slurm_account="gmck",
        email="user@example.com",
        qos="normal",
        commands="nextflow run main.nf",
        partition="head",
        exclude="node01,node04",
    )

    # THEN the sbatch file asks for the partition and excludes the nodes
    content: str = submit.call_args.kwargs["sbatch_content"]
    assert "#SBATCH --partition=head\n" in content
    assert "#SBATCH --exclude=node01,node04\n" in content


def test_config_without_conda_env_and_with_nextflow_env(raredisease_context: CGConfig):
    # GIVEN a raredisease config without conda_env and with nextflow_env and slurm partition
    config: dict = raredisease_context.raredisease.model_dump()
    config.pop("conda_env")
    config["nextflow_env"] = {"NXF_VER": "25.10.4"}
    config["slurm"]["partition"] = "head"

    # WHEN validating it
    validated = type(raredisease_context.raredisease).model_validate(config)

    # THEN it is valid
    assert validated.conda_env is None
    assert validated.nextflow_env == {"NXF_VER": "25.10.4"}
    assert validated.slurm.partition == "head"
