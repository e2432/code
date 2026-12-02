"""Run an existing AFE science server Handler on a caller-selected port.

The four alpha services define their state path from an environment variable and
bind 0.0.0.0:8000 only in their __main__ block. This launcher imports the server
module by path (without running __main__) and serves its Handler on 127.0.0.1.
"""

import argparse
import importlib.util
import sys
from http.server import HTTPServer

sys.dont_write_bytecode = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", required=True)
    parser.add_argument("--port", required=True, type=int)
    args = parser.parse_args()

    spec = importlib.util.spec_from_file_location("afe_science_server", args.server)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    server = HTTPServer(("127.0.0.1", args.port), module.Handler)
    server.state = None
    print(f"afe service launcher ready on 127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
