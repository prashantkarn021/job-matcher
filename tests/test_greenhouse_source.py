"""The real GreenhouseJobSource, but with a fake web call and a fake sleep: no internet needed."""
from unittest.mock import Mock

import requests

from collector.api_fetcher import GreenhouseJobSource


def ok_response(jobs):
    response = Mock()
    response.status_code = 200
    response.json.return_value = {"jobs": jobs}
    return response


def test_success_returns_the_jobs_and_asks_for_descriptions():
    http_get = Mock(return_value=ok_response([{"id": 1}]))
    source = GreenhouseJobSource(http_get=http_get, sleep=Mock())
    assert source.fetch_jobs("acme") == [{"id": 1}]
    http_get.assert_called_once_with(
        "https://boards-api.greenhouse.io/v1/boards/acme/jobs",
        params={"content": "true"}, timeout=15,
    )


def test_wrong_board_name_returns_none_without_retrying():
    response = Mock(status_code=404)
    http_get = Mock(return_value=response)
    sleep = Mock()
    assert GreenhouseJobSource(http_get=http_get, sleep=sleep).fetch_jobs("nope") is None
    assert http_get.call_count == 1
    sleep.assert_not_called()


def test_a_temporary_failure_is_retried_and_then_works():
    http_get = Mock(side_effect=[requests.ConnectionError("down"), ok_response([{"id": 2}])])
    sleep = Mock()
    source = GreenhouseJobSource(http_get=http_get, sleep=sleep)
    assert source.fetch_jobs("acme") == [{"id": 2}]
    assert http_get.call_count == 2
    sleep.assert_called_once_with(2)


def test_it_gives_up_after_three_attempts_and_waits_longer_each_time():
    http_get = Mock(side_effect=requests.Timeout("slow"))
    sleep = Mock()
    assert GreenhouseJobSource(http_get=http_get, sleep=sleep).fetch_jobs("acme") is None
    assert http_get.call_count == 3
    assert [c.args[0] for c in sleep.call_args_list] == [2, 4, 6]


def test_the_number_of_retries_can_be_changed():
    http_get = Mock(side_effect=requests.ConnectionError("down"))
    source = GreenhouseJobSource(retries=5, http_get=http_get, sleep=Mock())
    assert source.fetch_jobs("acme") is None
    assert http_get.call_count == 5


def test_broken_json_returns_none():
    response = Mock(status_code=200)
    response.json.side_effect = ValueError("not json")
    source = GreenhouseJobSource(http_get=Mock(return_value=response), sleep=Mock())
    assert source.fetch_jobs("acme") is None


def test_an_answer_without_a_jobs_list_returns_none():
    response = Mock(status_code=200)
    response.json.return_value = {"something": "else"}
    source = GreenhouseJobSource(http_get=Mock(return_value=response), sleep=Mock())
    assert source.fetch_jobs("acme") is None


def test_an_http_error_status_is_a_failed_request():
    response = Mock(status_code=500)
    response.raise_for_status.side_effect = requests.HTTPError("500")
    source = GreenhouseJobSource(http_get=Mock(return_value=response), sleep=Mock())
    assert source.fetch_jobs("acme") is None
