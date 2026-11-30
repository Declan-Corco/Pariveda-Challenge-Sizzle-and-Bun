from http.server import ThreadingHTTPServer

from .google_reply import GoogleReply


# Waits on this computer for Google to send the browser back with the code.
# Browsers open spare connections that never send anything, so each one is answered on its own
# and an empty one can't hold up the real answer
class GoogleListener(ThreadingHTTPServer):
    def __init__(self, state=""):
        super().__init__(("127.0.0.1", 0), GoogleReply)
        self.daemon_threads = True
        self.timeout = 1
        self.__state = state
        self.__code = ""
        self.__error = ""
        self.__done = False
        self.__stopped = False

    # Port 0 lets the computer pick any free port, this is the one it picked
    def get_port(self):
        return self.server_address[1]

    def get_state(self):
        return self.__state

    def get_code(self):
        return self.__code

    def set_code(self, code):
        self.__code = code

    def get_error(self):
        return self.__error

    def set_error(self, error):
        self.__error = error

    def is_done(self):
        return self.__done

    def set_done(self, done):
        self.__done = done

    def is_stopped(self):
        return self.__stopped

    def set_stopped(self, stopped):
        self.__stopped = stopped

    # Check for the browser once a second, until it comes back or the game stops waiting
    def listen(self):
        while not self.__done and not self.__stopped:
            self.handle_request()
        self.server_close()
