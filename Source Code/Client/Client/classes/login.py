from sign_in import GoogleSignIn
from classes.server_connection import Server_Connection


# Login logic, talks to the server and Google
class Login:
    def __init__(self):
        self.__server = Server_Connection()
        self.__message = ""
        self.__email = ""
        self.__needs_verifying = False
        self.__google = None

    def get_message(self):
        return self.__message

    def get_server_connection(self):
        return self.__server

    # True if sign in failed because the email isn't verified
    def needs_verifying(self):
        return self.__needs_verifying

    # Save the server's message, True if it worked
    def check_reply(self, reply):
        if "error" in reply:
            self.__message = reply["error"]
            return False
        self.__message = reply.get("message", "")
        return True

    def sign_in(self, email, password):
        self.__email = email
        reply = self.__server.sign_in(email, password)
        self.__needs_verifying = "verify_needed" in reply
        if self.check_reply(reply):
            return reply["account"]
        return None

    def sign_out(self):
        self.__server.sign_out()

    # Extra sign up fields from the server
    def get_extra_fields(self):
        reply = self.__server.get_fields()
        if "error" in reply:
            return []
        return reply["fields"]

    def sign_up(self, first_name, last_name, email, password, fields):
        self.__email = email
        return self.check_reply(self.__server.sign_up(first_name, last_name, email, password, fields))

    # These use the email from the last step
    def verify_email(self, code):
        return self.check_reply(self.__server.verify_email(self.__email, code))

    def resend_code(self):
        return self.check_reply(self.__server.resend_code(self.__email))

    def forgot_password(self, email):
        if email == "":
            self.__message = "Enter your email"
            return False
        self.__email = email
        return self.check_reply(self.__server.forgot_password(email))

    def reset_password(self, code, new_password):
        return self.check_reply(self.__server.reset_password(self.__email, code, new_password))

    # Open Google's sign in page in the browser
    def start_google(self):
        reply = self.__server.get_google_client_id()
        if not self.check_reply(reply):
            return False
        self.stop_google()
        self.__google = GoogleSignIn(reply["client_id"])
        self.__google.start()
        self.__message = "Finish signing in with Google in your web browser"
        return True

    # Wait for the browser to come back from Google
    def watch_google(self, animator, on_finished):
        self.__google.watch(animator, on_finished)

    # Send Google's code to the server to sign in
    def finish_google(self):
        if self.__google.get_error() != "":
            self.__message = self.__google.get_error()
            return None
        reply = self.__server.google_sign_in(self.__google.get_code(), self.__google.get_verifier(),
                                             self.__google.get_redirect_uri())
        if self.check_reply(reply):
            return reply["account"]
        return None

    def stop_google(self):
        if self.__google != None:
            self.__google.stop()
