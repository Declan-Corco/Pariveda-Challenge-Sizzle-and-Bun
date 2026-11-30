from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

# The page the browser shows once Google sends it back here. It closes itself after a moment, and if the browser
# won't let it (some only let a page close tabs a script opened) it asks to be closed instead
DONE_PAGE = """<html><body style="font-family: sans-serif; text-align: center; padding-top: 80px;
background: #fff6e0; color: #4a2618"><h1>{title}</h1><p id="note">Going back to Sizzle &amp; Bun...</p>
<script>
setTimeout(function () {{ window.close(); }}, 1200);
setTimeout(function () {{
    document.getElementById("note").textContent = "You can close this tab and go back to Sizzle & Bun.";
}}, 1600);
</script>
</body></html>"""


# What happens when the browser arrives back from Google
class GoogleReply(BaseHTTPRequestHandler):
    # Give up on a connection that hasn't sent anything after this many seconds
    timeout = 10

    def do_GET(self):
        answer = parse_qs(urlparse(self.path).query)
        # The browser also asks for things like the tab's icon, those aren't Google's answer
        if "code" not in answer and "error" not in answer:
            self.send_response(404)
            self.end_headers()
            return
        title = self.read_answer(answer)
        self.server.set_done(True)
        self.send_page(title)

    # Keep Google's code, or what went wrong. Returns the title for the page in the browser
    def read_answer(self, answer):
        listener = self.server
        state = answer.get("state", [""])[0]
        if state != listener.get_state():
            listener.set_error("That sign in didn't match, try again")
            return "Something went wrong"
        if "error" in answer:
            listener.set_error("Google sign in was cancelled")
            return "Sign in cancelled"
        listener.set_code(answer["code"][0])
        return "Signed in with Google"

    def send_page(self, title):
        page = DONE_PAGE.format(title=title).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    # Keep the game's console quiet
    def log_message(self, format, *args):
        pass
