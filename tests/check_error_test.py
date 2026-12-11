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

"""The exceptions of ``zitilib.check_error`` carry errno, like the socket module's: callers tell EAGAIN apart by it
(gunicorn's accept loop re-raises an ``OSError`` whose errno is not EAGAIN, EWOULDBLOCK or ECONNABORTED)."""

import errno

import pytest

from openziti import zitilib


@pytest.mark.parametrize('err_no, exc', [
    (errno.EAGAIN, BlockingIOError),
    (errno.EWOULDBLOCK, BlockingIOError),
    (errno.EINPROGRESS, BlockingIOError),
    (errno.EINTR, InterruptedError),
])
def test_exception_carries_errno(monkeypatch, err_no, exc):
    monkeypatch.setattr(zitilib, 'last_error', lambda: err_no)
    monkeypatch.setattr(zitilib, '_ziti_lasterr', lambda: 0)
    with pytest.raises(exc) as e:
        zitilib.check_error(-1)
    assert e.value.errno == err_no
