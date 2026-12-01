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

"""How long ``enroll_with_idp`` asks the native library to wait for a login, and when it comes back.

A signal reaches Python only when a native call returns, and ``Ziti_enroll_continue`` blocks in a condition variable
until its time is up: so the wait is made of short calls, and Ctrl-C goes through between them. The timeout is
kept in Python, which also keeps it clear of the native call's ``int`` of milliseconds, where 0 is "for ever" and a
larger number wraps negative. The native calls are replaced, and so is the clock of ``zitilib``, which the fake
``Ziti_enroll_continue`` advances by what it was asked to wait, so that a wait of days takes no time.
"""

import types

import pytest

from openziti import EnrollMode, zitilib

TIMEOUT = -20
INVALID_STATE = -22
EXTERNAL_LOGIN_REQUIRED = -39
SLICE_MS = 250  # the longest a native call may take: Ctrl-C waits for it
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
        enroll(0.125)

    assert waits == [125]
    assert waits.cancelled


def test_a_wait_is_made_of_short_calls_and_the_last_one_is_what_is_left(waits):
    with pytest.raises(TimeoutError):
        enroll(0.625)

    assert waits == [SLICE_MS, SLICE_MS, 125]
    assert waits.cancelled


def test_a_timeout_of_less_than_a_millisecond_is_still_a_wait(waits):
    """0 would be "for ever"."""
    with pytest.raises(TimeoutError):
        enroll(0.0001)

    assert waits[0] == 1


@pytest.mark.parametrize("timeout", [None, float("inf")])
def test_no_timeout_waits_for_ever_in_short_calls(waits, timeout):
    waits.timeouts = 3  # the fake ends the wait with an error, and nothing else ends it

    with pytest.raises(RuntimeError):
        enroll(timeout)

    assert waits == [SLICE_MS] * 4  # not 0, which is for ever in one call that nothing can interrupt


def test_a_long_timeout_is_waited_for_in_short_calls(waits):
    """40 days do not fit the native call's int of milliseconds, and are a lot more than a call may take."""
    waits.timeouts = 5

    with pytest.raises(RuntimeError):
        enroll(40 * DAY)

    assert waits == [SLICE_MS] * 6


@pytest.mark.parametrize("timeout", [None, 300])
def test_ctrl_c_between_two_calls_cancels_the_enrollment(waits, monkeypatch, timeout):
    """What the signal does when the native call it interrupted returns: Python raises ``KeyboardInterrupt``."""
    def enroll_continue(handle, timeout_ms, *outputs):
        waits.append(timeout_ms)
        if len(waits) == 3:
            raise KeyboardInterrupt
        return TIMEOUT

    monkeypatch.setattr(zitilib, "_enroll_continue", enroll_continue)

    with pytest.raises(KeyboardInterrupt):
        enroll(timeout)

    assert waits == [SLICE_MS] * 3
    assert waits.cancelled


def test_a_wait_that_timed_out_is_asked_for_again_while_there_is_time(waits):
    """The enrollment stays pending after ``ZITI_TIMEOUT``: the next call goes on waiting for the same login."""
    waits.timeouts = 1

    with pytest.raises(RuntimeError):  # what the second call answers
        enroll(40 * DAY)

    assert len(waits) == 2
