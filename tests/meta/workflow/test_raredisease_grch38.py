"""Tests for the raredisease parameters for nf-core/raredisease 3.x on GRCh38 (GMCK branch)."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from cg.constants.constants import GenomeVersion
from cg.constants.tb import AnalysisType
from cg.exc import CgDataError
from cg.meta.workflow.raredisease import RarediseaseAnalysisAPI
from cg.models.cg_config import CGConfig
from cg.models.raredisease.raredisease import RarediseaseParameters

REFERENCES = Path("path", "to", "references")


@pytest.fixture
def analysis_api(raredisease_context: CGConfig) -> RarediseaseAnalysisAPI:
    return raredisease_context.meta_apis["analysis_api"]


def _build(analysis_api, case_id, mocker, analysis_type, capture_kit=None) -> RarediseaseParameters:
    mocker.patch.object(analysis_api, "get_data_analysis_type", return_value=analysis_type)
    mocker.patch.object(analysis_api, "_get_capture_kit_from_lims", return_value=capture_kit)
    return analysis_api.get_built_workflow_parameters(case_id=case_id, dry_run=True)


def test_wgs_uses_default_target_bed_and_wgs_svd_files(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    # GIVEN a WGS case

    # WHEN building the parameters
    parameters = _build(analysis_api, raredisease_case_id, mocker, AnalysisType.WGS)

    # THEN the default target bed and the WGS SVD files are used, and gCNV calling is skipped
    assert parameters.analysis_type == AnalysisType.WGS
    assert parameters.target_bed == Path(REFERENCES, "default_hg38.bed")
    assert parameters.verifybamid_svd_bed == Path("wgs.bed")
    assert parameters.verifybamid_svd_mu == Path("wgs.mu")
    assert parameters.verifybamid_svd_ud == Path("wgs.UD")
    assert parameters.skip_tools == "germlinecnvcaller"


def test_wgs_does_not_ask_lims(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    # GIVEN a WGS case and a LIMS that cannot be reached
    mocker.patch.object(analysis_api, "get_data_analysis_type", return_value=AnalysisType.WGS)
    lims = mocker.patch.object(
        analysis_api, "_get_capture_kit_from_lims", side_effect=ConnectionError
    )

    # WHEN building the parameters
    parameters = analysis_api.get_built_workflow_parameters(
        case_id=raredisease_case_id, dry_run=True
    )

    # THEN the default target bed is used without asking LIMS
    lims.assert_not_called()
    assert parameters.target_bed == Path(REFERENCES, "default_hg38.bed")


def test_wes_without_capture_kit_uses_default_target_bed(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    # GIVEN a WES case with no capture kit in LIMS

    # WHEN building the parameters
    parameters = _build(analysis_api, raredisease_case_id, mocker, AnalysisType.WES)

    # THEN LIMS is asked and the default target bed is used
    analysis_api._get_capture_kit_from_lims.assert_called_once_with(raredisease_case_id)
    assert parameters.target_bed == Path(REFERENCES, "default_hg38.bed")


def test_parameter_names_match_raredisease_3(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    parameters: dict = _build(
        analysis_api, raredisease_case_id, mocker, AnalysisType.WGS
    ).model_dump()

    # THEN the case-specific parameters are the ones nf-core/raredisease 3.0.0 takes
    assert set(parameters) == {
        "input",
        "outdir",
        "analysis_type",
        "sample_id_map",
        "skip_tools",
        "target_bed",
        "vcfanno_extra_resources",
        "vep_filters_scout_fmt",
        "verifybamid_svd_bed",
        "verifybamid_svd_mu",
        "verifybamid_svd_ud",
    }


def test_wes_uses_hg38_bed_for_capture_kit(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    # GIVEN a WES case whose capture kit has an hg38 bed version
    get_bed = mocker.patch.object(
        analysis_api.status_db,
        "get_bed_version_by_short_name_and_genome_version",
        return_value=Mock(filename="twist_exome_hg38.bed"),
    )

    # WHEN building the parameters
    parameters = _build(
        analysis_api, raredisease_case_id, mocker, AnalysisType.WES, capture_kit="twistexome"
    )

    # THEN the hg38 bed for the capture kit and the WES SVD files are used
    get_bed.assert_called_once_with(short_name="twistexome", genome_version=GenomeVersion.HG38)
    assert parameters.target_bed == Path(REFERENCES, "twist_exome_hg38.bed")
    assert parameters.verifybamid_svd_bed == Path("wes.bed")


def test_missing_hg38_bed_raises(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    mocker.patch.object(
        analysis_api.status_db,
        "get_bed_version_by_short_name_and_genome_version",
        return_value=None,
    )

    with pytest.raises(CgDataError, match="hg38"):
        _build(analysis_api, raredisease_case_id, mocker, AnalysisType.WES, capture_kit="kit")


def test_unsupported_analysis_type_raises(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    with pytest.raises(CgDataError, match="only WGS and WES"):
        _build(analysis_api, raredisease_case_id, mocker, AnalysisType.WTS)


def test_missing_grch38_settings_raise(
    analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str, mocker
):
    # GIVEN cg.yaml without the GRCh38 settings
    analysis_api.verifybamid_svd = None
    analysis_api.default_target_bed = None

    with pytest.raises(CgDataError, match="default_target_bed, verifybamid_svd"):
        _build(analysis_api, raredisease_case_id, mocker, AnalysisType.WGS)


def test_genome_build_is_hg38(analysis_api: RarediseaseAnalysisAPI, raredisease_case_id: str):
    assert analysis_api.get_genome_build(case_id=raredisease_case_id) == GenomeVersion.HG38


def test_bed_version_lookup_by_genome_version(raredisease_context: CGConfig):
    # GIVEN the same bed short name for hg19 and hg38
    store = raredisease_context.status_db
    bed = store.add_bed(name="kit_bed")
    store.session.add(bed)
    for version, genome, filename in [(1, "hg19", "kit_hg19.bed"), (2, "hg38", "kit_hg38.bed")]:
        bed_version = store.add_bed_version(
            bed=bed, version=version, filename=filename, shortname="kit"
        )
        bed_version.genome_version = genome
        store.session.add(bed_version)
    store.session.commit()

    # WHEN looking up the hg38 version
    result = store.get_bed_version_by_short_name_and_genome_version(
        short_name="kit", genome_version=GenomeVersion.HG38
    )

    # THEN the hg38 file is returned
    assert result.filename == "kit_hg38.bed"
    assert (
        store.get_bed_version_by_short_name_and_genome_version(
            short_name="kit", genome_version="cfam3"
        )
        is None
    )
