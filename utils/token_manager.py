import time
import json
import requests
import logging
import certifi  # ensure proper CA verification


class TokenManager:
    """
    Handles authentication and token refresh for TopstepX REST API.
    Keeps an in-memory access token and refresh token.
    """

    LOGIN_URL = "https://api.topstepx.com/api/Auth/loginKey"
    REFRESH_URL = "https://api.topstepx.com/api/Auth/refresh"

    def __init__(self, username: str, api_key: str, logger=None):
        self.username = username
        self.api_key = api_key
        self.logger = logger or logging.getLogger(__name__)
        self.access_token = None
        self.refresh_token = None
        self.token_expiry = 0.0

        # Automatically authenticate at startup
        self.authenticate()

    # ----------------------------------------------------------------------
    # Authentication
    # ----------------------------------------------------------------------

    def authenticate(self):
        """Perform initial authentication to obtain access and refresh tokens."""
        try:
            # TopstepX API expects "userName" and "apiKey" (camelCase)
            payload = {"userName": self.username, "apiKey": self.api_key}
            headers = {"Content-Type": "application/json", "Accept": "application/json"}

            self.logger.info(f"Authenticating with TopstepX at {self.LOGIN_URL} ...")
            self.logger.debug(f"[DEBUG] Payload: {payload}")

            resp = requests.post(
                self.LOGIN_URL,
                json=payload,
                headers=headers,
                timeout=15,
                verify=certifi.where(),  # use proper CA bundle
                allow_redirects=True
            )

            self.logger.info(f"[DEBUG] Login status: {resp.status_code}")
            self.logger.debug(f"[DEBUG] Response text (first 500 chars): {resp.text[:500]}")

            if resp.status_code != 200:
                self.logger.error(f"Login failed: {resp.status_code} {resp.text}")
                raise Exception(f"Login failed with status {resp.status_code}")

            # Parse JSON safely
            try:
                data = resp.json()
            except Exception as parse_err:
                self.logger.error(f"Failed to parse login response as JSON: {parse_err}")
                self.logger.error(f"Response text: {resp.text}")
                raise

            # Check if authentication was successful
            if not data.get("success"):
                error_msg = data.get("errorMessage", "Unknown error")
                error_code = data.get("errorCode", "unknown")
                self.logger.error(f"Authentication failed: [{error_code}] {error_msg}")
                raise Exception(f"Authentication failed: {error_msg}")

            # TopstepX returns "token" (not "accessToken")
            self.access_token = data.get("token")
            self.refresh_token = data.get("refreshToken")

            if not self.access_token:
                self.logger.error(f"[ERROR] No access token found in response: {data}")
                raise Exception("No access token in login response")

            # Token expires in 24 hours by default, refresh 1 hour early
            expires_in = data.get("expiresIn", 86400)
            self.token_expiry = time.time() + expires_in - 3600

            self.logger.info("✅ TopstepX authentication successful.")
            self.logger.debug(f"[DEBUG] Token starts with: {self.access_token[:40]}...")

        except Exception as e:
            self.logger.exception(f"Authentication error: {e}")
            raise

    def refresh(self):
        """Refresh token using the refresh token endpoint."""
        try:
            if not self.refresh_token:
                self.logger.warning("No refresh token available, re-authenticating.")
                self.authenticate()
                return

            payload = {"refreshToken": self.refresh_token}
            headers = {"Content-Type": "application/json", "Accept": "application/json"}

            self.logger.info(f"Refreshing TopstepX token at {self.REFRESH_URL} ...")
            resp = requests.post(
                self.REFRESH_URL,
                json=payload,
                headers=headers,
                timeout=15,
                verify=certifi.where(),
                allow_redirects=True
            )

            self.logger.info(f"[DEBUG] Refresh status: {resp.status_code}")
            self.logger.debug(f"[DEBUG] Refresh body: {resp.text[:500]}")

            if resp.status_code != 200:
                self.logger.error(f"Token refresh failed: {resp.status_code} {resp.text}")
                # Force full re-login
                self.authenticate()
                return

            data = resp.json()
            
            if not data.get("success"):
                self.logger.error(f"Token refresh unsuccessful: {data.get('errorMessage')}")
                self.authenticate()
                return

            self.access_token = data.get("token")
            self.refresh_token = data.get("refreshToken", self.refresh_token)
            expires_in = data.get("expiresIn", 86400)
            self.token_expiry = time.time() + expires_in - 3600

            if not self.access_token:
                self.logger.error(f"[ERROR] No token returned during refresh: {data}")
                self.authenticate()
                return

            self.logger.info("✅ Token refreshed successfully.")
            self.logger.debug(f"[DEBUG] Token starts with: {self.access_token[:40]}...")

        except Exception as e:
            self.logger.exception(f"Refresh error: {e}")
            self.authenticate()

    # ----------------------------------------------------------------------
    # Accessor
    # ----------------------------------------------------------------------

    def get_access_token(self):
        """Return a valid access token, refreshing if needed."""
        if not self.access_token or time.time() >= self.token_expiry:
            self.logger.info("Access token expired or missing, refreshing...")
            self.refresh()
        return self.access_token

    def get_token(self):
        """Alias for get_access_token() for compatibility."""
        return self.get_access_token()

    def get_status(self):
        """Return basic status for debugging."""
        return {
            "access_token_set": bool(self.access_token),
            "refresh_token_set": bool(self.refresh_token),
            "expires_in_sec": max(0, self.token_expiry - time.time()),
        }


# ----------------------------------------------------------------------
# Simple CLI usage example
# ----------------------------------------------------------------------
if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO)
    user = os.environ.get("TOPSTEP_USER", "demo_user")
    key = os.environ.get("TOPSTEP_API_KEY", "demo_api_key")

    tm = TokenManager(user, key)
    print(json.dumps(tm.get_status(), indent=2))
    print(f"\nToken: {tm.get_token()[:50]}...")