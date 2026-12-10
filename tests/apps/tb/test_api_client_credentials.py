"""Tests for TrailblazerAPI with an OIDC client (client credentials) instead of Google."""

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, create_autospec

import pytest
import requests
from pydantic import ValidationError
from requests import Response

from cg.apps.tb.api import TrailblazerAPI
from cg.constants.constants import APIMethods
from cg.exc import TrailblazerAPIHTTPError
from cg.io.controller import APIRequest
from cg.models.cg_config import TrailblazerConfig

TOKEN_URL = "https://sso.example.org/realms/test/protocol/openid-connect/token"
HOST = "http://localhost/fake_trailblazer"


@pytest.fixture
def client_credentials_config() -> dict:
    return {
        "trailblazer": {
            "host": HOST,
            "token_url": TOKEN_URL,
            "client_id": "cg-cli-test",
            "client_secret": "secret",
        }
    }


def _token_response(token: str, expires_in: int = 300) -> Mock:
    response = Mock(ok=True, status_code=200)
    response.json.return_value = {
        "access_token": token,
        "expires_in": expires_in,
        "token_type": "Bearer",
    }
    return response


def test_token_is_fetched_with_client_credentials(client_credentials_config: dict, mocker):
    # GIVEN a token endpoint that returns a token
    post = mocker.patch("cg.apps.tb.api.requests.post", return_value=_token_response("abc"))
    trailblazer_api = TrailblazerAPI(config=client_credentials_config)

    # WHEN getting the authorization header
    header: dict = trailblazer_api.auth_header

    # THEN the token comes from the client credentials grant, with the client as basic auth
    assert header == {"Authorization": "Bearer abc"}
    post.assert_called_once_with(
        TOKEN_URL,
        data={"grant_type": "client_credentials"},
        auth=("cg-cli-test", "secret"),
        timeout=30,
    )


def test_token_is_cached_until_it_expires(client_credentials_config: dict, mocker):
    post = mocker.patch(
        "cg.apps.tb.api.requests.post",
        side_effect=[_token_response("first"), _token_response("second")],
    )
    trailblazer_api = TrailblazerAPI(config=client_credentials_config)

    # WHEN getting the header twice
    assert trailblazer_api.auth_header == {"Authorization": "Bearer first"}
    assert trailblazer_api.auth_header == {"Authorization": "Bearer first"}

    # THEN the token is fetched once
    assert post.call_count == 1

    # WHEN the cached token has expired
    trailblazer_api._access_token_expiry = datetime.now(tz=timezone.utc) - timedelta(seconds=1)

    # THEN a new token is fetched
    assert trailblazer_api.auth_header == {"Authorization": "Bearer second"}
    assert post.call_count == 2


def test_short_lived_token_is_refreshed(client_credentials_config: dict, mocker):
    # GIVEN a token that expires within the safety margin
    post = mocker.patch(
        "cg.apps.tb.api.requests.post",
        side_effect=[_token_response("first", expires_in=10), _token_response("second")],
    )
    trailblazer_api = TrailblazerAPI(config=client_credentials_config)

    # THEN it is not reused
    assert trailblazer_api.auth_header == {"Authorization": "Bearer first"}
    assert trailblazer_api.auth_header == {"Authorization": "Bearer second"}
    assert post.call_count == 2


def test_failed_token_request_raises(client_credentials_config: dict, mocker):
    mocker.patch("cg.apps.tb.api.requests.post", return_value=Mock(ok=False, status_code=401))
    trailblazer_api = TrailblazerAPI(config=client_credentials_config)

    with pytest.raises(TrailblazerAPIHTTPError, match="401"):
        _ = trailblazer_api.auth_header


def test_unreachable_token_endpoint_raises(client_credentials_config: dict, mocker):
    mocker.patch("cg.apps.tb.api.requests.post", side_effect=requests.ConnectionError("refused"))
    trailblazer_api = TrailblazerAPI(config=client_credentials_config)

    with pytest.raises(TrailblazerAPIHTTPError, match="refused"):
        _ = trailblazer_api.auth_header


def test_query_uses_the_client_credentials_token(client_credentials_config: dict, mocker):
    # GIVEN a token endpoint and a Trailblazer that answers
    mocker.patch("cg.apps.tb.api.requests.post", return_value=_token_response("abc"))
    trailblazer_response: Response = create_autospec(Response, ok=True, status_code=200, text="{}")
    mocker.patch.object(APIRequest, "api_request_from_content", return_value=trailblazer_response)
    trailblazer_api = TrailblazerAPI(config=client_credentials_config)

    # WHEN querying Trailblazer
    trailblazer_api.query_trailblazer(
        command="get-latest-analysis", request_body={"case_id": "case"}
    )

    # THEN the request carries the token
    APIRequest.api_request_from_content.assert_called_with(
        api_method=APIMethods.POST,
        url=f"{HOST}/get-latest-analysis",
        headers={"Authorization": "Bearer abc"},
        json={"case_id": "case"},
    )


def test_config_accepts_client_credentials():
    config = TrailblazerConfig(
        host=HOST, token_url=TOKEN_URL, client_id="cg-cli-test", client_secret="secret"
    )
    assert config.service_account is None


def test_config_accepts_google_service_account():
    config = TrailblazerConfig(
        host=HOST, service_account="account", service_account_auth_file="/auth.json"
    )
    assert config.token_url is None


def test_config_requires_client_id_and_secret_with_token_url():
    with pytest.raises(ValidationError, match="client_id and client_secret"):
        TrailblazerConfig(host=HOST, token_url=TOKEN_URL, client_id="cg-cli-test")


def test_config_requires_some_credentials():
    with pytest.raises(ValidationError, match="service_account"):
        TrailblazerConfig(host=HOST)
