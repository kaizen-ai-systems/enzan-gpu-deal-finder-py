"""End-to-end test: the real script, run the way you run it, against a local mock of the Kaizen API.

    pytest

It needs no Kaizen account, API key or internet connection. That also means it
checks this script's wiring (what it sends and what it prints), not live prices.
"""

import json
import os
import socketserver
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "gpu_deal_finder.py"

# A made-up key. Finding it in the script's output would mean the key leaked.
API_KEY = "kzn_test_sentinel_must_never_be_printed"

# Every variable the script reads. The test removes them first, so a real key
# in your own terminal can never reach the script under test.
SCRIPT_VARIABLES = (
    "KAIZEN_API_KEY",
    "KAIZEN_API_BASE_URL",
    "GPU_TYPES",
    "MAX_HOURLY_RATE",
    "LIMIT",
)


def offer(provider, gpu_type, hourly_rate, interconnect, reasons, freshness="fresh"):
    """One search result, with every field the SDK requires."""
    return {
        "id": f"offer-{provider}",
        "provider": provider,
        "gpuType": gpu_type,
        "displayName": gpu_type,
        "deploymentClass": "on_demand",
        "clusterSizeMin": 1,
        "interconnectClass": interconnect,
        "trainingReady": True,
        "hourlyRateUSD": hourly_rate,
        "currency": "USD",
        "sourceType": "adapter",
        "trustStatus": "verified",
        "fetchedAt": "2026-12-01T12:00:00Z",
        "firstSeenAt": "2026-11-01T12:00:00Z",
        "lastSeenAt": "2026-12-01T12:00:00Z",
        "active": True,
        "freshness": freshness,
        "reasons": reasons,
    }


def search_reply(results):
    return {
        "filter": {},
        "results": results,
        "freshness": "fresh",
        "sourceMix": {"adapter": len(results)},
    }


# Fictional providers and prices.
TWO_OFFERS = search_reply(
    [
        offer("example-cloud", "H100", 2.49, "infiniband", ["verified source", "fast network"]),
        offer("sample-gpu-co", "A100", 1.1, "standard", ["lowest price"], freshness="stale"),
    ]
)


class MockKaizen:
    """Stands in for the Kaizen API. Tests set `status` and `reply`, then read `requests`."""

    def __init__(self):
        self.status = 200
        self.reply = TWO_OFFERS
        self.requests = []
        self.url = ""


@pytest.fixture
def kaizen():
    mock = MockKaizen()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            mock.requests.append(
                {
                    "path": self.path,
                    "authorization": self.headers.get("Authorization"),
                    "body": json.loads(body),
                }
            )
            payload = json.dumps(mock.reply).encode()
            self.send_response(mock.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # keep the test output quiet
            pass

    # A plain TCP server on a free port of your own machine. (http.server.HTTPServer
    # would also look up the machine's host name on start, which can take seconds.)
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    serving = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
    serving.daemon = True
    serving.start()
    mock.url = f"http://127.0.0.1:{server.server_address[1]}"
    yield mock
    server.shutdown()
    server.server_close()


def run_script(kaizen, **variables):
    """Run gpu_deal_finder.py with a clean environment. Pass NAME=None to leave NAME unset."""
    env = {name: value for name, value in os.environ.items() if name not in SCRIPT_VARIABLES}
    env.update({"KAIZEN_API_KEY": API_KEY, "KAIZEN_API_BASE_URL": kaizen.url})
    env.update({"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1", "PYTHONUTF8": "1"})
    for name, value in variables.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    done = subprocess.run(
        [sys.executable, str(SCRIPT)],
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        check=False,  # the tests read the exit code themselves
    )
    assert API_KEY not in done.stdout + done.stderr, "the API key must never be printed"
    assert "Traceback" not in done.stderr, done.stderr
    return done


def test_sends_exactly_the_default_search(kaizen):
    done = run_script(kaizen)

    assert done.returncode == 0, done.stderr
    assert kaizen.requests == [
        {
            "path": "/v1/enzan/pricing/search",
            "authorization": f"Bearer {API_KEY}",
            "body": {
                "gpuTypes": ["H100", "A100"],
                "trainingReady": True,
                "maxHourlyRate": 4.0,
                "rankingMode": "best_training_fit",
                "limit": 5,
            },
        }
    ]


def test_prints_each_offer_in_the_servers_order(kaizen):
    done = run_script(kaizen)

    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "1. example-cloud — H100",
        "   USD 2.49/hour per instance",
        "   Interconnect: infiniband",
        "   Freshness: fresh (fetched 2026-12-01T12:00:00Z)",
        "   - verified source",
        "   - fast network",
        "2. sample-gpu-co — A100",
        "   USD 1.10/hour per instance",
        "   Interconnect: standard",
        "   Freshness: stale (fetched 2026-12-01T12:00:00Z)",
        "   - lowest price",
    ]


def test_no_offers_prints_a_helpful_message(kaizen):
    kaizen.reply = search_reply([])

    done = run_script(kaizen)

    assert done.returncode == 0, done.stderr
    assert done.stdout == "No matching offers. Try raising the hourly limit.\n"


def test_environment_variables_change_the_search(kaizen):
    done = run_script(kaizen, GPU_TYPES=" H100 , L40S ,", MAX_HOURLY_RATE="2.5", LIMIT="10")

    assert done.returncode == 0, done.stderr
    assert kaizen.requests[0]["body"] == {
        "gpuTypes": ["H100", "L40S"],
        "trainingReady": True,
        "maxHourlyRate": 2.5,
        "rankingMode": "best_training_fit",
        "limit": 10,
    }


def test_blank_variables_fall_back_to_the_defaults(kaizen):
    done = run_script(kaizen, GPU_TYPES="", MAX_HOURLY_RATE="", LIMIT="")

    assert done.returncode == 0, done.stderr
    body = kaizen.requests[0]["body"]
    assert (body["gpuTypes"], body["maxHourlyRate"], body["limit"]) == (["H100", "A100"], 4.0, 5)


@pytest.mark.parametrize(
    "variables",
    [
        {"MAX_HOURLY_RATE": "cheap"},
        {"MAX_HOURLY_RATE": "0"},
        {"MAX_HOURLY_RATE": "-1"},
        {"MAX_HOURLY_RATE": "inf"},
        {"MAX_HOURLY_RATE": "nan"},
        {"LIMIT": "2.5"},
        {"LIMIT": "0"},
        {"LIMIT": "101"},
        {"GPU_TYPES": " , "},
    ],
)
def test_a_bad_setting_stops_before_any_request(kaizen, variables):
    done = run_script(kaizen, **variables)

    assert done.returncode == 1
    assert done.stdout == ""
    assert "MAX_HOURLY_RATE" in done.stderr and "LIMIT" in done.stderr
    assert kaizen.requests == []


def test_a_missing_api_key_stops_before_any_request(kaizen):
    done = run_script(kaizen, KAIZEN_API_KEY=None)

    assert done.returncode == 1
    assert done.stderr == "Set KAIZEN_API_KEY first.\n"
    assert kaizen.requests == []


@pytest.mark.parametrize("status", [403, 404])
def test_403_and_404_point_at_pricing_access(kaizen, status):
    kaizen.status = status
    kaizen.reply = {"error": "mock-upstream-detail"}

    done = run_script(kaizen)

    assert done.returncode == 1
    assert done.stdout == ""
    assert done.stderr == f"Check access to live GPU pricing ({status}).\n"


def test_other_api_errors_exit_with_one_clear_line(kaizen):
    kaizen.status = 500
    kaizen.reply = {"error": "mock upstream failure"}

    done = run_script(kaizen)

    assert done.returncode == 1
    assert done.stdout == ""
    assert done.stderr == "Pricing search failed: mock upstream failure\n"


def test_a_reply_missing_a_required_field_is_a_clear_error(kaizen):
    broken = offer("example-cloud", "H100", 2.49, "infiniband", ["verified source"])
    del broken["hourlyRateUSD"]
    kaizen.reply = search_reply([broken])

    done = run_script(kaizen)

    assert done.returncode == 1
    assert done.stdout == ""
    assert done.stderr.startswith("Pricing search failed: ")


def test_an_unreachable_api_is_a_clear_error(kaizen):
    # Port 1 on your own machine: nothing listens there, so the connection is refused.
    done = run_script(kaizen, KAIZEN_API_BASE_URL="http://127.0.0.1:1")

    assert done.returncode == 1
    assert done.stderr.startswith("Pricing search failed: ")
    assert kaizen.requests == []
