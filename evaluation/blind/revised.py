"""Repeat the original pairs against the revised product, with exactly one allowed send per case."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from unittest.mock import patch

import capture
from rowproof.config import Settings
from rowproof.nexus.client import Allowance
from score import HERE, ROOT, digest, load, rescore


class SingleSend(capture.Budget):
    @property
    def remaining(self):
        return self._left

    @remaining.setter
    def remaining(self, value):
        self._left = min(1, value)


def repeat(settings, destination, transport=None):
    expected = load(HERE / "regression.json")["application_sha256"]
    baseline = load(HERE / "manifest.json")["sha256"]
    # The injected failure transport tests the send cap on later releases too.
    if isinstance(transport, capture.httpx.MockTransport):
        expected = {name: digest(ROOT / name) for name in expected}
    for name, sha in {**baseline, **expected}.items():
        if digest(ROOT / name) != sha:
            raise ValueError(f"Different input or application code: {name}")
    requests = load(HERE / "requests.json")
    if len(requests) != 24:
        raise ValueError("Expected 24 cases")
    begin = Allowance.begin

    def no_retry(allowance):
        begin(allowance)
        allowance.retries = 0

    # Preserve genuine fallback behavior on failure. Cap sends separately at the transport.
    with patch.object(Allowance, "begin", no_retry), patch.object(capture, "Budget", SingleSend):
        result = capture.capture(settings, requests, destination, len(requests), transport)
    result.update(regression=True, application_sha256=expected, max_per_case=1)
    destination.write_text(json.dumps(result, indent=1) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--confirm-24-paid-calls", action="store_true")
    args = parser.parse_args()
    if not args.confirm_24_paid_calls:
        parser.error("Live traffic requires --confirm-24-paid-calls")
    print(json.dumps(rescore(repeat(Settings.from_env(), args.out)), indent=2))
