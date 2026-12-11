"""Start Nextflow as a Slurm head job, for a site without the Seqera Platform (GMCK branch)."""

import logging
import shlex
from pathlib import Path

from cg.apps.slurm.slurm_api import SlurmAPI
from cg.models.cg_config import RarediseaseConfig
from cg.models.slurm.sbatch import Sbatch
from cg.services.analysis_starter.configurator.models.nextflow import NextflowCaseConfig
from cg.services.analysis_starter.submitters.submitter import Submitter

LOG = logging.getLogger(__name__)

HEAD_JOB_HOURS = 96
HEAD_JOB_MEMORY_GB = 10
HEAD_JOB_TASKS = 1
HEAD_JOB_ENVIRONMENT: dict[str, str] = {"NXF_JVM_ARGS": "-Xmx5g"}


class SlurmNextflowSubmitter(Submitter):
    """Runs the pipeline in workflow_bin_path with the Nextflow in binary_path. The revision
    and pre-run script in the config are only used with the Seqera Platform."""

    def __init__(self, config: RarediseaseConfig):
        if not config.binary_path:
            raise ValueError("binary_path (Nextflow) is needed to start without Seqera Platform")
        self.config = config
        self.slurm_api = SlurmAPI()

    def submit(self, case_config: NextflowCaseConfig) -> NextflowCaseConfig:
        """Submit the head job. Raises CalledProcessError if sbatch fails."""
        case_directory: Path = Path(case_config.params_file).parent
        sbatch_content: str = self.slurm_api.generate_sbatch_content(
            self._get_sbatch(case_config=case_config, case_directory=case_directory)
        )
        job_id: int = self.slurm_api.submit_sbatch(
            sbatch_content=sbatch_content,
            sbatch_path=Path(case_directory, "nextflow_head_job.sbatch"),
        )
        LOG.info(f"Nextflow head job for {case_config.case_id} running as job: {job_id}")
        return case_config.model_copy()

    def _get_sbatch(self, case_config: NextflowCaseConfig, case_directory: Path) -> Sbatch:
        slurm = self.config.slurm
        return Sbatch(
            account=slurm.account,
            # Nextflow keeps its history here, which -resume needs
            chdir=f"--chdir={case_directory.as_posix()}",
            commands=self._get_commands(case_config),
            email=slurm.mail_user,
            exclude=f"--exclude={slurm.exclude}" if slurm.exclude else None,
            hours=HEAD_JOB_HOURS,
            job_name=f"{case_config.case_id}.%j",
            log_dir=case_directory.as_posix(),
            memory=HEAD_JOB_MEMORY_GB,
            number_tasks=HEAD_JOB_TASKS,
            partition=f"--partition={slurm.partition}" if slurm.partition else None,
            quality_of_service=case_config.case_priority,
        )

    def _get_commands(self, case_config: NextflowCaseConfig) -> str:
        environment: dict[str, str] = HEAD_JOB_ENVIRONMENT | self.config.nextflow_env
        exports: list[str] = [
            f"export {name}={shlex.quote(value)}" for name, value in environment.items()
        ]
        return "\n".join(exports + [shlex.join(self._get_nextflow_command(case_config))])

    def _get_nextflow_command(self, case_config: NextflowCaseConfig) -> list[str]:
        command: list[str] = [
            self.config.binary_path,
            "-config",
            case_config.nextflow_config_file,
            "run",
            self.config.workflow_bin_path,
            "-work-dir",
            case_config.work_dir,
            "-profile",
            ",".join(case_config.config_profiles),
            "-params-file",
            case_config.params_file,
        ]
        if case_config.resume:
            # Without a session id, Nextflow resumes the latest run in the case directory
            command.append("-resume")
        return command
