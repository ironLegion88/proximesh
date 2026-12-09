"""Serve the deck, the simulation viewer and the hardware renders on http://localhost:8080/presentation/deck/ .
The repository root is served, but only /presentation and /hardware are reachable, so the deck can show the board
and CAD renders (../../hardware/...) and embed the viewer (../sim-view/) from one origin. No dependencies.
Run from anywhere: python presentation/deck/serve.py [port]"""
import http.server, os, sys, functools

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ALLOWED = ('/presentation/', '/hardware/')
HOME = '/presentation/deck/'


class H(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def do_GET(self):
        path = self.path.split('?')[0].split('#')[0]
        if path in ('/', '/deck', '/deck/', '/presentation', '/presentation/deck'):
            self.send_response(302)
            self.send_header('Location', HOME)
            self.end_headers()
            return
        if not path.startswith(ALLOWED):
            self.send_error(404, 'Only /presentation and /hardware are served')
            return
        super().do_GET()

    def log_message(self, *a):
        pass


H.extensions_map.update({'.woff2': 'font/woff2', '.json': 'application/json', '.js': 'text/javascript'})
handler = functools.partial(H, directory=root)
print(f'Deck: http://localhost:{port}{HOME}   Presenter: press S in the deck   Viewer: http://localhost:{port}/presentation/sim-view/')
http.server.ThreadingHTTPServer(('127.0.0.1', port), handler).serve_forever()
