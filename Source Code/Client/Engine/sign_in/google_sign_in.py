"""Signing in with Google from a desktop app.

Opens Google's sign in page in the browser and listens on this computer (in a background thread) for the browser to
come back with a one-time code. Uses PKCE: a random verifier stays here, and Google only ever sees a hashed copy of it,
so the code is useless to anyone who doesn't also have the verifier.

    google = GoogleSignIn(client_id)
    google.start()
    google.watch(animator, on_finished)     # on_finished() once the browser comes back, or after WAIT_TIME;
                                            # then get_error() is "" if it worked, and get_code(), get_verifier()
                                            # and get_redirect_uri() are what the server needs
    google.stop()                           # give up early (the watch then ends without calling on_finished)
"""

import base64
import hashlib
import secrets
import threading
import webbrowser
from urllib.parse import urlencode

from effects import Wait

from .google_listener import GoogleListener

GOOGLE_PAGE = "https://accounts.google.com/o/oauth2/v2/auth"
CHECK_TIME = 0.5            # seconds between checks for the browser coming back
WAIT_TIME = 300             # seconds before giving up on it


class GoogleSignIn:
    def __init__(self, client_id=""):
        self.__client_id = client_id
        self.__listener = None
        self.__redirect_uri = ""
        # Random secrets just for this sign in, so nobody else can use the code Google sends back
        self.__verifier = secrets.token_urlsafe(48)
        self.__state = secrets.token_urlsafe(16)
        self.__animator = None
        self.__on_finished = None
        self.__waited = 0.0

    def get_verifier(self):
        return self.__verifier

    def get_redirect_uri(self):
        return self.__redirect_uri

    def get_code(self):
        return self.__listener.get_code()

    def get_error(self):
        return self.__listener.get_error()

    # True once the browser has come back from Google
    def is_done(self):
        if self.__listener == None:
            return False
        return self.__listener.is_done()

    # Start listening for Google's answer, then open Google's sign in page in the browser.
    # The listening happens in the background so the game keeps running
    def start(self):
        self.__listener = GoogleListener(self.__state)
        self.__redirect_uri = f"http://127.0.0.1:{self.__listener.get_port()}/"
        thread = threading.Thread(target=self.__listener.listen, daemon=True)
        thread.start()
        webbrowser.open(self.make_page_address())

    def stop(self):
        if self.__listener != None:
            self.__listener.set_stopped(True)

    def watch(self, animator, on_finished):
        """Check for the browser every CHECK_TIME seconds (on the game's animator, so the game keeps running) and call
        on_finished() once it's back, or with a "took too long" error after WAIT_TIME."""
        self.__animator = animator
        self.__on_finished = on_finished
        self.__waited = 0.0
        animator.add(Wait(CHECK_TIME, self.check))

    def check(self):
        if self.__listener.is_stopped():
            return
        if self.is_done():
            self.__on_finished()
            return
        self.__waited += CHECK_TIME
        if self.__waited >= WAIT_TIME:
            self.__listener.set_error("Google sign in took too long, try again")
            self.stop()
            self.__on_finished()
            return
        self.__animator.add(Wait(CHECK_TIME, self.check))

    # Google's sign in page, with everything Google needs to know about this sign in
    def make_page_address(self):
        settings = {
            "client_id": self.__client_id,
            "redirect_uri": self.__redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "code_challenge": self.make_challenge(),
            "code_challenge_method": "S256",
            "state": self.__state,
            "prompt": "select_account",
            # Only sign in, no long-term access to the account (we never use it)
            "access_type": "online",
        }
        return GOOGLE_PAGE + "?" + urlencode(settings)

    # A scrambled copy of the verifier. Google gets this now and the server sends the real one later
    def make_challenge(self):
        scrambled = hashlib.sha256(self.__verifier.encode()).digest()
        return base64.urlsafe_b64encode(scrambled).decode().rstrip("=")
