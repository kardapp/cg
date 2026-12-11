"""Tests for updating analyses in Trailblazer 21.13, which takes the analysis id (GMCK branch)."""

from datetime import datetime
from unittest.mock import Mock

import pytest

from cg.apps.tb.api import TrailblazerAPI
from cg.constants.constants import APIMethods
from cg.constants.tb import AnalysisStatus
from cg.exc import TrailblazerAnalysisNotFound


@pytest.fixture
def trailblazer_api(mocker) -> TrailblazerAPI:
    api = TrailblazerAPI({"trailblazer": {"host": "http://trailblazer"}})
    mocker.patch.object(api, "query_trailblazer")
    mocker.patch.object(api, "get_latest_analysis", return_value=Mock(id=5))
    return api


@pytest.mark.parametrize(
    "method, argument, command, expected",
    [
        ("set_analysis_status", AnalysisStatus.COMPLETED, "set-analysis-status", "status"),
        ("add_comment", "a comment", "add-comment", "comment"),
        ("set_analysis_uploaded", datetime(2026, 12, 11), "set-analysis-uploaded", "uploaded_at"),
    ],
)
def test_updates_use_id_of_latest_analysis(
    trailblazer_api: TrailblazerAPI, method: str, argument, command: str, expected: str
):
    # GIVEN a case whose latest analysis has id 5

    # WHEN updating the analysis
    getattr(trailblazer_api, method)("a_case", argument)

    # THEN the id is sent
    trailblazer_api.get_latest_analysis.assert_called_once_with(case_id="a_case")
    trailblazer_api.query_trailblazer.assert_called_once_with(
        command=command,
        request_body={"analysis_id": 5, expected: str(argument)},
        method=APIMethods.PUT,
    )


def test_update_without_analysis_raises(trailblazer_api: TrailblazerAPI):
    # GIVEN a case without analyses
    trailblazer_api.get_latest_analysis.return_value = None

    # WHEN setting the status THEN an error is raised and nothing is sent
    with pytest.raises(TrailblazerAnalysisNotFound):
        trailblazer_api.set_analysis_status("a_case", AnalysisStatus.COMPLETED)
    trailblazer_api.query_trailblazer.assert_not_called()
