"""Serve the PACT team handbook at http://localhost:8765 (python serve.py [port])."""
import functools, http.server, pathlib, sys, webbrowser

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
root = pathlib.Path(__file__).resolve().parent
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as srv:
    url = f"http://localhost:{port}/"
    print(f"PACT handbook at {url}  (Ctrl+C to stop)")
    webbrowser.open(url)
    srv.serve_forever()
