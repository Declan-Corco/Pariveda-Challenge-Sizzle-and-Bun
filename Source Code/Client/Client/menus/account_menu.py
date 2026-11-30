from ui import TextField


class Account_Menu:
    def __init__(self):
        self.__extra_fields = []
        self.__google_menu = None

    # Show the account if logged in, otherwise the sign in options
    def account_menu(self, app):
        account_control = app.get_account_control()
        frontend = app.get_frontend_interface()
        if account_control.is_offline():
            frontend.open_menu(app, "offline_home")
        elif account_control.is_logged_in():
            first_name = account_control.get_user_info().get_first_name()
            frontend.open_menu(app, "account_home", first_name)
        else:
            frontend.open_menu(app, "account_menu")

    def get_form(self, app):
        return app.get_game().ui

    # Open a menu with a message on it
    def open_with_message(self, app, name, message):
        frontend = app.get_frontend_interface()
        frontend.set_menu_message(name, message)
        frontend.open_menu(app, name)

    def sign_in(self, app):
        account_control = app.get_account_control()
        form = self.get_form(app)
        if account_control.login(form.get_value("email"), form.get_value("password")):
            self.account_menu(app)
        elif account_control.needs_verifying():
            self.open_with_message(app, "verify_email", "Verify your email first. Need a new code? Ask below")
        else:
            form.set_message(account_control.get_message(), True)

    # Text boxes for the server's extra fields
    def extra_fields(self, app):
        self.__extra_fields = []
        boxes = []
        for field in app.get_account_control().get_extra_fields():
            label = field["label"]
            if not field["required"]:
                label = label + " (optional)"
            boxes.append(TextField(field["name"], label))
            self.__extra_fields.append(field["name"])
        return boxes

    def sign_up(self, app):
        account_control = app.get_account_control()
        form = self.get_form(app)
        fields = {}
        for name in self.__extra_fields:
            fields[name] = form.get_value(name)
        worked = account_control.sign_up(form.get_value("first_name"), form.get_value("last_name"),
                                         form.get_value("email"), form.get_value("password"), fields)
        if worked:
            self.open_with_message(app, "verify_email", account_control.get_message())
        else:
            form.set_message(account_control.get_message(), True)

    # A right code sends them to sign in
    def verify_email(self, app):
        account_control = app.get_account_control()
        form = self.get_form(app)
        if account_control.verify_email(form.get_value("code")):
            self.open_with_message(app, "sign_in", account_control.get_message())
        else:
            form.set_message(account_control.get_message(), True)

    def resend_code(self, app):
        account_control = app.get_account_control()
        worked = account_control.resend_code()
        self.get_form(app).set_message(account_control.get_message(), not worked)

    def forgot_password(self, app):
        account_control = app.get_account_control()
        form = self.get_form(app)
        if account_control.forgot_password(form.get_value("email")):
            self.open_with_message(app, "reset_password", account_control.get_message())
        else:
            form.set_message(account_control.get_message(), True)

    def reset_password(self, app):
        account_control = app.get_account_control()
        form = self.get_form(app)
        if account_control.reset_password(form.get_value("code"), form.get_value("new_password")):
            self.open_with_message(app, "sign_in", account_control.get_message())
        else:
            form.set_message(account_control.get_message(), True)

    # No internet needed, but nothing is saved
    def offline_sign_in(self, app):
        app.get_account_control().offline_login()
        self.account_menu(app)

    def sign_out(self, app):
        app.get_account_control().log_out()
        app.get_frontend_interface().open_menu(app, "account_menu")

    # Open Google in the browser
    def google_sign_in(self, app):
        account_control = app.get_account_control()
        form = self.get_form(app)
        worked = account_control.start_google_login()
        form.set_message(account_control.get_message(), not worked)
        if worked:
            self.__google_menu = form
            account_control.watch_google_login(app.get_game().animator, lambda: self.google_finished(app))

    # Skip it if they left this menu
    def google_finished(self, app):
        account_control = app.get_account_control()
        form = self.get_form(app)
        if form != self.__google_menu:
            return
        if account_control.finish_google_login():
            self.account_menu(app)
        else:
            form.set_message(account_control.get_message(), True)
