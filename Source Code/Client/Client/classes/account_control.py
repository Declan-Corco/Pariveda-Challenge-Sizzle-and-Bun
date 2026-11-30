from classes.user_info import User_Info
from classes.login import Login

OFFLINE_NAME = "Guest"


class Account_Control:
    def __init__(self):
        self.__current_account = None
        self.__login = Login()
        self.__offline = False

    # None when nobody is logged in
    def get_user_info(self):
        return self.__current_account

    def set_user_info(self, user_info):
        self.__current_account = user_info

    def is_logged_in(self):
        return self.__current_account != None

    # The offline account never talks to the server
    def is_offline(self):
        return self.__offline

    def get_logged_in_email(self):
        return self.__current_account.get_email()

    def get_server_connection(self):
        return self.__login.get_server_connection()

    def get_message(self):
        return self.__login.get_message()

    def needs_verifying(self):
        return self.__login.needs_verifying()

    def get_extra_fields(self):
        return self.__login.get_extra_fields()

    # Fill in the user info from the server's account
    def fill_user_info(self, account):
        if account == None:
            return False
        self.set_user_info(User_Info(account["email"], account["first_name"], account["last_name"], account["fields"]))
        return True

    def login(self, email, password):
        return self.fill_user_info(self.__login.sign_in(email, password))

    # Temporary account for playing without internet
    def offline_login(self):
        self.__offline = True
        self.set_user_info(User_Info("", OFFLINE_NAME, ""))

    def log_out(self):
        if self.is_logged_in() and not self.__offline:
            self.__login.sign_out()
        self.__offline = False
        self.set_user_info(None)

    def sign_up(self, first_name, last_name, email, password, fields):
        return self.__login.sign_up(first_name, last_name, email, password, fields)

    def verify_email(self, code):
        return self.__login.verify_email(code)

    def resend_code(self):
        return self.__login.resend_code()

    def forgot_password(self, email):
        return self.__login.forgot_password(email)

    def reset_password(self, code, new_password):
        return self.__login.reset_password(code, new_password)

    def start_google_login(self):
        return self.__login.start_google()

    def watch_google_login(self, animator, on_finished):
        self.__login.watch_google(animator, on_finished)

    def finish_google_login(self):
        return self.fill_user_info(self.__login.finish_google())

    def stop_google_login(self):
        self.__login.stop_google()
