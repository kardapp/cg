"""Tests for the raredisease result files against a WGS run of raredisease 3.0.0 (GMCK branch)."""

from pathlib import Path

import pytest

from cg.io.yaml import read_yaml
from cg.meta.workflow.raredisease import RarediseaseAnalysisAPI
from cg.resources import RAREDISEASE_BUNDLE_FILENAMES_PATH

CASE_ID = "hg002"
SAMPLE_ID = "HG002"
# Written by cg or Nextflow in the case directory, or made only for trios (UPD)
NOT_IN_SINGLE_SAMPLE_RUN = ("CASEID_", "manifest.json")
CHROMOSOMES: list[str] = [f"chr{chromosome}" for chromosome in [*range(1, 23), "X", "Y", "M"]]


@pytest.fixture
def pipeline_files() -> set[str]:
    """Return the files in the output directory of the HG002 run, except files cg does not store."""
    files: set[str] = set(
        Path("tests", "fixtures", "analysis", "raredisease", "hg002_output_files.txt")
        .read_text()
        .split()
    )
    for chromosome in CHROMOSOMES:
        files.add(f"annotate_snv/genome/{SAMPLE_ID}_rhocallviz_{chromosome}.png")
        files.add(f"qc_bam/{SAMPLE_ID}_tidditcov_{chromosome}.png")
    return files


def test_bundle_filenames_match_pipeline_output(pipeline_files: set[str]):
    # GIVEN the result files that cg stores for raredisease
    templates: list[str] = [
        file["path"].removeprefix("PATHTOCASE/")
        for file in read_yaml(RAREDISEASE_BUNDLE_FILENAMES_PATH)
    ]

    # WHEN filling in the ids of the HG002 run
    paths: list[str] = [
        path.replace("CASEID", CASE_ID)
        .replace("SAMPLEID", SAMPLE_ID)
        .replace("SAMPLENAME", SAMPLE_ID)
        for path in templates
        if not path.startswith(NOT_IN_SINGLE_SAMPLE_RUN) and "_upd_" not in path
    ]

    # THEN the pipeline wrote every file
    assert [path for path in paths if path not in pipeline_files] == []


def test_cytosure_file_is_named_after_the_customer_sample_name():
    # GIVEN the cytosure file in the result files that cg stores for raredisease
    template: dict = next(
        file
        for file in read_yaml(RAREDISEASE_BUNDLE_FILENAMES_PATH)
        if file["tag"] == "vcf2cytosure"
    )

    # WHEN filling in a sample whose customer name differs from its internal id
    file = RarediseaseAnalysisAPI.get_formatted_file_deliverable(
        file_template=template,
        case_id="case",
        sample_id="ACC123",
        sample_name="customer-name",
        case_path="/case",
    )

    # THEN the path has the customer name, as the pipeline names the file from sample_id_map
    assert file.path == "/case/vcf2cytosure/customer-name.cgh"

    # THEN the file still belongs to the internal id
    assert file.id == "ACC123"
