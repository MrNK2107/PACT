"""Serve the PACT team handbook at http://127.0.0.1:8765 (python serve.py [port])."""
import functools, http.server, pathlib, sys, webbrowser

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
root = pathlib.Path(__file__).resolve().parent
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as srv:
    # 127.0.0.1, not "localhost": localhost may resolve to IPv6 ::1, where another server can hold the same port
    url = f"http://127.0.0.1:{port}/"
    print(f"PACT handbook at {url}  (Ctrl+C to stop)")
    webbrowser.open(url)
    srv.serve_forever()
