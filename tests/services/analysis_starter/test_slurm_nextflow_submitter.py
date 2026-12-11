"""Tests for starting Nextflow with Slurm, without the Seqera Platform (GMCK branch)."""

from pathlib import Path
from subprocess import CalledProcessError
from unittest.mock import create_autospec

import pytest
from pytest_mock import MockerFixture

from cg.constants import Workflow
from cg.constants.priority import SlurmQos
from cg.models.cg_config import CGConfig, RarediseaseConfig, SeqeraPlatformConfig, SlurmConfig
from cg.services.analysis_starter.configurator.models.nextflow import NextflowCaseConfig
from cg.services.analysis_starter.factories.starter_factory import AnalysisStarterFactory
from cg.services.analysis_starter.submitters.seqera_platform.seqera_platform_submitter import (
    SeqeraPlatformSubmitter,
)
from cg.services.analysis_starter.submitters.slurm_nextflow.submitter import SlurmNextflowSubmitter
from cg.utils import Process


@pytest.fixture
def slurm_nextflow_config() -> RarediseaseConfig:
    return create_autospec(
        RarediseaseConfig,
        binary_path="/bin/nextflow",
        nextflow_env={"NXF_VER": "25.10.4", "NXF_HOME": "/dir with space"},
        slurm=SlurmConfig(
            account="gmck", mail_user="a@example.com", partition="head", exclude="node01,node04"
        ),
        workflow_bin_path="/pipeline/main.nf",
    )


@pytest.fixture
def case_config(tmp_path: Path) -> NextflowCaseConfig:
    return NextflowCaseConfig(
        case_id="case_id",
        case_priority=SlurmQos.NORMAL,
        config_profiles=["singularity", "other"],
        nextflow_config_file=Path(tmp_path, "case_id_nextflow_config.json").as_posix(),
        params_file=Path(tmp_path, "case_id_params_file.yaml").as_posix(),
        pipeline_repository="some.repository",
        pre_run_script="",
        revision="3.0.0",
        work_dir=Path(tmp_path, "work").as_posix(),
        workflow=Workflow.RAREDISEASE,
    )


@pytest.fixture
def run_command(mocker: MockerFixture):
    mocker.patch.object(Process, "stdout", "Submitted batch job 4711")
    mocker.patch.object(Process, "stderr", "")
    return mocker.patch.object(Process, "run_command", return_value=0)


def test_submit(
    slurm_nextflow_config: RarediseaseConfig,
    case_config: NextflowCaseConfig,
    run_command,
    tmp_path: Path,
):
    # GIVEN a submitter
    submitter = SlurmNextflowSubmitter(slurm_nextflow_config)

    # WHEN submitting a case
    submitted_config: NextflowCaseConfig = submitter.submit(case_config)

    # THEN sbatch was called with the head job
    sbatch_path = Path(tmp_path, "nextflow_head_job.sbatch")
    run_command.assert_called_once_with(parameters=[sbatch_path.as_posix()], dry_run=False)

    # THEN the job has the Slurm settings
    lines: list[str] = sbatch_path.read_text().splitlines()
    for header in [
        "--account=gmck",
        "--qos=normal",
        "--partition=head",
        "--exclude=node01,node04",
        f"--chdir={tmp_path}",
    ]:
        assert f"#SBATCH {header}" in lines

    # THEN it runs Nextflow on the case, with the environment set first
    command = (
        f"/bin/nextflow -config {tmp_path}/case_id_nextflow_config.json run /pipeline/main.nf "
        f"-work-dir {tmp_path}/work -profile singularity,other "
        f"-params-file {tmp_path}/case_id_params_file.yaml"
    )
    for export in [
        "export NXF_JVM_ARGS=-Xmx5g",
        "export NXF_VER=25.10.4",
        "export NXF_HOME='/dir with space'",
    ]:
        assert lines.index(export) < lines.index(command)

    # THEN there is no Seqera Platform workflow id
    assert submitted_config.get_workflow_id() is None


def test_submit_resume(
    slurm_nextflow_config: RarediseaseConfig,
    case_config: NextflowCaseConfig,
    run_command,
    tmp_path: Path,
):
    # GIVEN a case to resume
    case_config.resume = True

    # WHEN submitting it
    SlurmNextflowSubmitter(slurm_nextflow_config).submit(case_config)

    # THEN Nextflow resumes
    assert "case_id_params_file.yaml -resume" in (tmp_path / "nextflow_head_job.sbatch").read_text()


def test_submit_fails(
    slurm_nextflow_config: RarediseaseConfig, case_config: NextflowCaseConfig, mocker: MockerFixture
):
    # GIVEN that sbatch fails
    mocker.patch.object(Process, "run_command", side_effect=CalledProcessError(1, "sbatch"))

    # WHEN submitting the case
    # THEN the error reaches the analysis starter, which takes the case out of running
    with pytest.raises(CalledProcessError):
        SlurmNextflowSubmitter(slurm_nextflow_config).submit(case_config)


def test_no_nextflow_binary(slurm_nextflow_config: RarediseaseConfig):
    # GIVEN a config without a Nextflow binary
    slurm_nextflow_config.binary_path = None

    # WHEN creating the submitter
    # THEN it fails
    with pytest.raises(ValueError):
        SlurmNextflowSubmitter(slurm_nextflow_config)


@pytest.mark.parametrize(
    "has_seqera_platform, workflow, expected_submitter",
    [
        (False, Workflow.RAREDISEASE, SlurmNextflowSubmitter),
        (True, Workflow.RAREDISEASE, SeqeraPlatformSubmitter),
    ],
)
def test_submitter_of_workflow(
    has_seqera_platform: bool,
    workflow: Workflow,
    expected_submitter: type,
    slurm_nextflow_config: RarediseaseConfig,
    seqera_platform_config: SeqeraPlatformConfig,
):
    # GIVEN a config with or without the Seqera Platform
    cg_config: CGConfig = create_autospec(
        CGConfig,
        raredisease=slurm_nextflow_config,
        seqera_platform=seqera_platform_config if has_seqera_platform else None,
    )

    # WHEN getting the submitter
    submitter = AnalysisStarterFactory(cg_config)._get_submitter(workflow)

    # THEN Slurm is only used without the Seqera Platform
    assert isinstance(submitter, expected_submitter)
