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

import json
import os
import sys

from gunicorn.app.base import BaseApplication

import openziti

# gunicorn binds this address; zitify binds the Ziti service in its place
BIND_ADDRESS = '127.0.0.1:18080'


def app(environ, start_response):
    body = json.dumps({"status": "OK", "pid": os.getpid()}).encode()
    start_response('200 OK', [('Content-Type', 'application/json'),
                              ('Content-Length', str(len(body)))])
    return [body]


class Server(BaseApplication):
    def __init__(self, application, options):
        self.application = application
        self.options = options
        super().__init__()

    def load_config(self):
        for k, v in self.options.items():
            self.cfg.set(k, v)
        # other settings (--workers, --control-socket, ...) come from $GUNICORN_CMD_ARGS
        env_args = self.cfg.parser().parse_args(self.cfg.get_cmd_args_from_env())
        for k, v in vars(env_args).items():
            if v is not None and k in self.cfg.settings:
                self.cfg.set(k, v)

    def load(self):
        return self.application


def main(identity: str, service: str):
    # the master binds and listens on the Ziti service, the forked workers accept
    @openziti.zitify(bindings={BIND_ADDRESS: {'ztx': identity, 'service': service}})
    def run():
        Server(app, {
            'bind': BIND_ADDRESS,
            'workers': 2,
            'worker_class': 'sync',
        }).run()

    run()


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
