# Ziti Gunicorn
This example shows how to serve a WSGI application with Gunicorn directly on the OpenZiti network.

`openziti.zitify` maps Gunicorn's bind address to a Ziti service: the Gunicorn master binds and listens on the service,
and its forked worker processes accept the incoming Ziti connections. No TCP port is exposed.

Gunicorn does not run on Windows.

## Setup :wrench:
Refer to the [examples README](../README.md) for details on setting up your network, service, and obtaining an identity file.

### Install Python Requirements
If you haven't already installed them, you'll need the dependent libraries used in the examples.
  ```bash
  pip install -r ../requirements.txt
  ```

## Running the Example :arrow_forward:
This example requires two input arguments:
1. The identity file to load (`demo-server.json` if running the demo bootstrap script)
2. The service name to bind to (`demo-service` if running the demo bootstrap script)

```shell
python ziti-gunicorn.py <path/to/identity.json> <service-name>
```

It starts two `sync` workers. Other Gunicorn settings can be given in `GUNICORN_CMD_ARGS`, for example:

```shell
GUNICORN_CMD_ARGS="--workers 4 --control-socket /tmp/gunicorn.ctl" python ziti-gunicorn.py demo-server.json demo-service
```

### Example:
After booting up your OpenZiti network (e.g., using `python demo-run.py`):
```shell
python ziti-gunicorn.py demo-server.json demo-service
```

## Testing the Example :clipboard:
You can test connecting to this Gunicorn server using any of the client examples on the dialer side (e.g., [Ziti Requests](../ziti-requests) or [Ziti urllib3](../ziti-urllib3)) targeting the service's intercept address.

### Example with Ziti Requests:
1. On the dialer client machine/terminal, set the dialer identity environment variable:
   ```shell
   export ZITI_IDENTITIES=demo-client.json
   ```
2. Run the requests client:
   ```shell
   python ../ziti-requests/ziti-requests.py demo.service.ziti
   ```

### Example Output:
Each response names the worker process that served it:
```shell
$ python ../ziti-requests/ziti-requests.py demo.service.ziti
requesting http://demo.service.ziti/
{'server': 'gunicorn', 'date': '...', 'connection': 'close', 'content-type': 'application/json', 'content-length': '...'}
{"status": "OK", "pid": 12345}
```
