from enum import StrEnum
from pathlib import Path

from cg.constants.constants import SexOptions
from cg.models.nf_analysis import NextflowSampleSheetEntry, WorkflowParameters
from cg.models.qc_metrics import QCMetrics


class RarediseaseQCMetrics(QCMetrics):
    """Raredisease QC metrics."""

    mapped_reads: int
    percent_duplication: float
    predicted_sex_sex_check: SexOptions
    total_reads: int


class RarediseaseSampleSheetEntry(NextflowSampleSheetEntry):
    """Raredisease sample model is used when building the sample sheet."""

    sex: str
    phenotype: int
    sex: int
    paternal_id: str
    maternal_id: str
    case_id: str

    @property
    def reformat_sample_content(self) -> list[list[str]]:
        """Reformat sample sheet content as a list of lists, where each list represents a line in the final file."""
        return [
            [
                self.name,
                lane + 1,
                self.fastq_forward_read_paths,
                self.fastq_reverse_read_paths,
                self.sex,
                self.phenotype,
                self.paternal_id,
                self.maternal_id,
                self.case_id,
            ]
            for lane, (self.fastq_forward_read_paths, self.fastq_reverse_read_paths) in enumerate(
                zip(self.fastq_forward_read_paths, self.fastq_reverse_read_paths)
            )
        ]


class RarediseaseSampleSheetHeaders(StrEnum):
    sample: str = "sample"
    lane: str = "lane"
    fastq_1: str = "fastq_1"
    fastq_2: str = "fastq_2"
    sex: str = "sex"
    phenotype: str = "phenotype"
    paternal_id: str = "paternal_id"
    maternal_id: str = "maternal_id"
    case_id: str = "case_id"

    @classmethod
    def list(cls) -> list[str]:
        return list(map(lambda header: header.value, cls))


class RarediseaseParameters(WorkflowParameters):
    """Case-specific parameters for nf-core/raredisease 3.x on GRCh38.

    The other parameters (references, save_all_mapped_as_cram and so on) come from
    the params file in cg.yaml (raredisease.params).
    """

    analysis_type: str
    sample_id_map: Path
    skip_tools: str
    target_bed: Path
    vcfanno_extra_resources: str
    vep_filters_scout_fmt: str
    verifybamid_svd_bed: Path
    verifybamid_svd_mu: Path
    verifybamid_svd_ud: Path
