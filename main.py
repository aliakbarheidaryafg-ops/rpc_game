import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler

from bot import start_bot

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Magic Store is running")

def start_server():
    server = HTTPServer(("0.0.0.0", int(__import__("os").environ.get("PORT", 10000))), HealthHandler)
    server.serve_forever()

if __name__ == "__main__":
    threading.Thread(target=start_server, daemon=True).start()
    start_bot()
