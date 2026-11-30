import os
import requests

# SERVER_URL can point to a different server for testing
SERVER_URL = os.environ.get("SERVER_URL", "https://api.sizzlebun.bid")
TIMEOUT = 10


# Talks to the server, a reply with "error" in it didn't work
class Server_Connection:
    def __init__(self):
        self.__api_key = os.environ.get("SERVER_API_KEY", "")
        self.__token = None

    # Send the API key, and the token once signed in
    def make_headers(self):
        headers = {"X-Api-Key": self.__api_key, "User-Agent": "SizzleAndBun/1.0"}
        if self.__token != None:
            headers["Authorization"] = "Bearer " + self.__token
        return headers

    def get(self, path):
        try:
            response = requests.get(SERVER_URL + path, headers=self.make_headers(), timeout=TIMEOUT)
            return response.json()
        except Exception:
            return {"error": "Couldn't reach the server"}

    def post(self, path, details={}):
        try:
            response = requests.post(SERVER_URL + path, json=details, headers=self.make_headers(), timeout=TIMEOUT)
            return response.json()
        except Exception:
            return {"error": "Couldn't reach the server"}

    def get_fields(self):
        return self.get("/fields")

    def sign_up(self, first_name, last_name, email, password, fields):
        details = {
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
            "password": password,
            "fields": fields,
        }
        return self.post("/signup", details)

    def verify_email(self, email, code):
        return self.post("/verify", {"email": email, "code": code})

    def resend_code(self, email):
        return self.post("/resend", {"email": email})

    # Keep the token for the next requests
    def sign_in(self, email, password):
        reply = self.post("/signin", {"email": email, "password": password})
        if "error" not in reply:
            self.__token = reply["token"]
        return reply

    def sign_out(self):
        reply = self.post("/signout")
        self.__token = None
        return reply

    def forgot_password(self, email):
        return self.post("/forgot", {"email": email})

    def reset_password(self, email, code, new_password):
        return self.post("/reset", {"email": email, "code": code, "new_password": new_password})

    def get_google_client_id(self):
        return self.get("/google/config")

    # Send Google's code to sign in, keeps the token
    def google_sign_in(self, code, verifier, redirect_uri):
        reply = self.post("/google", {"code": code, "verifier": verifier, "redirect_uri": redirect_uri})
        if "error" not in reply:
            self.__token = reply["token"]
        return reply

    def get_discounts(self):
        return self.get("/discounts")

    def award_discount(self):
        return self.post("/discounts/award")

    # used is a list of discount ids
    def save_discounts(self, used):
        return self.post("/discounts", {"used": used})
