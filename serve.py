import http.server
import os
import socketserver
import webbrowser

os.chdir(os.path.dirname(os.path.abspath(__file__)))  # serve this folder
PORT = 8000
socketserver.TCPServer.allow_reuse_address = True

with socketserver.TCPServer(("127.0.0.1", PORT), http.server.SimpleHTTPRequestHandler) as server:
    url = f"http://localhost:{PORT}"
    print("Serving", os.getcwd(), "at", url)
    print("Close this window or press Ctrl+C to stop.")
    webbrowser.open(url)
    server.serve_forever()
