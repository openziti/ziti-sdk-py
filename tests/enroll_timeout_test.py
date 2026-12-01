#  Copyright (c) 2026.  NetFoundry Inc
#
#  SPDX-License-Identifier: Apache-2.0
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#  https://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.

"""How long ``enroll_with_idp`` asks the native library to wait for a login.

``Ziti_enroll_continue`` takes milliseconds in a C ``int``: 0 means "for ever", and a value past ``INT_MAX``
wraps to a negative one. The native calls are replaced, and so is the clock of ``zitilib``, which the fake
``Ziti_enroll_continue`` advances by what it was asked to wait, so that a wait of days takes no time.
"""

import types

import pytest

from openziti import EnrollMode, zitilib

TIMEOUT = -20
INVALID_STATE = -22
EXTERNAL_LOGIN_REQUIRED = -39
INT_MAX = 2 ** 31 - 1
DAY = 24 * 3600


class Waits(list):
    """The ``timeout_ms`` of each ``Ziti_enroll_continue``, and the clock the fake advances."""
    now = 1000.0
    cancelled = False
    #: how many calls time out before the fake gives another answer
    timeouts = 10 ** 6


@pytest.fixture
def waits(monkeypatch):
    waits = Waits()

    def enroll_continue(handle, timeout_ms, *outputs):
        waits.append(timeout_ms)
        if len(waits) > waits.timeouts:
            return INVALID_STATE
        waits.now += timeout_ms / 1000
        return TIMEOUT

    def cancel(handle):
        waits.cancelled = True
        return 0

    monkeypatch.setattr(zitilib, "_enroll_with_idp", lambda *args: EXTERNAL_LOGIN_REQUIRED)
    monkeypatch.setattr(zitilib, "_enroll_login_url", lambda handle: b"https://idp.example.com/authorize")
    monkeypatch.setattr(zitilib, "_enroll_continue", enroll_continue)
    monkeypatch.setattr(zitilib, "_enroll_cancel", cancel)
    monkeypatch.setattr(zitilib, "_wait_for_login_port_to_free", lambda: None)
    monkeypatch.setattr(zitilib, "time", types.SimpleNamespace(monotonic=lambda: waits.now))
    return waits


def enroll(timeout):
    return zitilib.enroll_with_idp("https://ctrl", EnrollMode.TOKEN, "signer", on_login_url=lambda url: None,
                                   timeout=timeout)


def test_a_timeout_is_handed_on_in_milliseconds(waits):
    with pytest.raises(TimeoutError):
        enroll(2.5)

    assert waits == [2500]
    assert waits.cancelled


def test_a_timeout_of_less_than_a_millisecond_is_still_a_wait(waits):
    """0 would be "for ever"."""
    with pytest.raises(TimeoutError):
        enroll(0.0001)

    assert waits[0] == 1


@pytest.mark.parametrize("timeout", [None, float("inf")])
def test_no_timeout_waits_for_ever(waits, timeout):
    waits.timeouts = 0  # the fake ends the wait with an error, and nothing else ends it

    with pytest.raises(RuntimeError):
        enroll(timeout)

    assert waits == [0]


def test_a_timeout_that_does_not_fit_a_c_int_is_waited_for_in_parts(waits):
    with pytest.raises(TimeoutError):
        enroll(40 * DAY)

    assert all(0 < ms <= INT_MAX for ms in waits), waits
    assert 40 * DAY * 1000 <= sum(waits) <= 40 * DAY * 1000 + len(waits)  # each part is rounded up to a millisecond
    assert waits.cancelled


def test_a_wait_that_timed_out_is_asked_for_again_while_there_is_time(waits):
    """The enrollment stays pending after ``ZITI_TIMEOUT``: the next call goes on waiting for the same login."""
    waits.timeouts = 1

    with pytest.raises(RuntimeError):  # what the second call answers
        enroll(40 * DAY)

    assert len(waits) == 2
