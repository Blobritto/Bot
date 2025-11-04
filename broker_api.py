import requests
import logging
import time
from utils.token_manager import TokenManager

# === Default module logger ===
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# === TopstepX API URLs ===
ACCOUNT_SEARCH_URL = "https://api.topstepx.com/api/Account/search"
CONTRACT_SEARCH_URL = "https://api.topstepx.com/api/Contract/search"
ORDER_PLACE_URL = "https://api.topstepx.com/api/Order/place"
POSITION_SEARCH_URL = "https://api.topstepx.com/api/Position/searchOpen"
POSITION_CLOSE_URL = "https://api.topstepx.com/api/Position/closeContract"


class BrokerAPI:
    def __init__(self, config_or_token_mgr, logger=None):
        """
        Accepts either:
          - a full config dict (legacy mode), or
          - an existing TokenManager instance (modern mode).

        Automatically retrieves account_id if account_name is provided.
        """
        self.logger = logger or logging.getLogger(__name__)

        # Handle both initialization styles
        if isinstance(config_or_token_mgr, TokenManager):
            # Modern usage: BrokerAPI(token_mgr, logger=logger)
            self.token_mgr = config_or_token_mgr
            self.username = getattr(self.token_mgr, "username", None)
            self.api_key = getattr(self.token_mgr, "api_key", None)
            self.account_name = None
            self.account_id = None
        else:
            # Legacy usage: BrokerAPI(config_dict)
            config = config_or_token_mgr
            # --- Tolerant capitalization handling ---
            self.username = config.get("USERNAME") or config.get("username")
            self.api_key = config.get("API_KEY") or config.get("api_key")
            self.account_name = config.get("account_name") or config.get("ACCOUNT_NAME")
            self.account_id = (
                config.get("ACCOUNT_ID")
                or config.get("account_id")
                or None
            )

            # Initialize TokenManager
            self.token_mgr = TokenManager(self.username, self.api_key)

        self.session = requests.Session()
        self.token_mgr.authenticate()

        # === Auto-resolve account_id from account_name if needed ===
        if not self.account_id and self.account_name:
            self.logger.info(
                f"No ACCOUNT_ID provided, looking up account ID for '{self.account_name}'..."
            )
            self.account_id = self.get_account_id(self.account_name)

        elif not self.account_id and not self.account_name:
            raise RuntimeError(
                "❌ No ACCOUNT_ID or account_name provided in config.json"
            )

        self.logger.info(
            f"✅ BrokerAPI initialized for account '{self.account_name}' (ID={self.account_id})"
        )

    # =====================================================
    # Build headers with token
    # =====================================================
    def _headers(self):
        token = self.token_mgr.get_access_token()
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    # =====================================================
    # Resolve account ID via /api/Account/search
    # =====================================================
    def get_account_id(self, account_name: str):
        payload = {"onlyActiveAccounts": True}
        self.logger.info(f"🔍 Searching TopstepX for account '{account_name}'...")

        resp = self.session.post(
            ACCOUNT_SEARCH_URL, json=payload, headers=self._headers(), timeout=10
        )
        self.logger.debug(f"[DEBUG] Status {resp.status_code} - Raw response: {resp.text}")

        if resp.status_code != 200:
            raise RuntimeError(f"Account search HTTP {resp.status_code}: {resp.text}")

        data = resp.json()
        if not data.get("success"):
            raise RuntimeError(f"Account search failed: {data}")

        accounts = data.get("accounts", [])
        if not accounts:
            raise RuntimeError("No accounts returned from TopstepX.")

        for acct in accounts:
            if acct.get("name") == account_name:
                account_id = acct.get("id")
                self.logger.info(f"✅ Found account ID {account_id} for '{account_name}'")
                return account_id

        raise RuntimeError(f"❌ Account name '{account_name}' not found among active accounts.")

    # =====================================================
    # Contract lookup
    # =====================================================
    def get_contract_id(self, symbol: str):
        payload = {"searchText": symbol, "live": True}
        self.logger.info(f"Searching for contract: {payload}")

        resp = self.session.post(
            CONTRACT_SEARCH_URL, json=payload, headers=self._headers(), timeout=15
        )
        self.logger.debug(f"[DEBUG] Status {resp.status_code} - Raw response: {resp.text}")

        if resp.status_code != 200:
            raise RuntimeError(f"Contract search HTTP {resp.status_code}: {resp.text}")

        data = resp.json()
        if not data.get("success"):
            raise RuntimeError(f"Contract search failed: {data}")

        contracts = data.get("contracts", [])
        if not contracts:
            payload["live"] = False
            self.logger.info("No contracts found on live feed. Retrying with live=False...")
            resp = self.session.post(
                CONTRACT_SEARCH_URL, json=payload, headers=self._headers(), timeout=15
            )
            data = resp.json()
            contracts = data.get("contracts", [])

        if not contracts:
            raise RuntimeError(f"No contracts found for symbol '{symbol}'")

        match = next((c for c in contracts if c["name"].startswith(symbol)), contracts[0])
        self.logger.info(f"Resolved contract '{symbol}' -> {match['id']} ({match['name']})")
        return match["id"]

    # =====================================================
    # Place a live market order
    # =====================================================
    def place_market_order(self, symbol: str, side: str, size: int):
        """Send a simple market order (no brackets)."""
        contract_id = self.get_contract_id(symbol)
        side_value = 0 if side.upper() == "BUY" else 1

        payload = {
            "accountId": self.account_id,
            "contractId": contract_id,
            "type": 2,  # Market
            "side": side_value,
            "size": size,
            "limitPrice": None,
            "stopPrice": None,
            "trailPrice": None,
        }

        self.logger.info(f"🟢 Placing market order: {payload}")

        start_time = time.perf_counter()
        resp = self.session.post(
            ORDER_PLACE_URL, json=payload, headers=self._headers(), timeout=15
        )
        latency = (time.perf_counter() - start_time) * 1000

        self.logger.info(f"⏱️ Order latency: {latency:.1f} ms")
        self.logger.debug(f"[DEBUG] Status {resp.status_code} - Raw response: {resp.text}")

        if resp.status_code != 200:
            raise RuntimeError(f"Order place HTTP {resp.status_code}: {resp.text}")

        data = resp.json()
        if not data.get("success"):
            raise RuntimeError(f"Order place failed: {data}")

        self.logger.info(f"✅ Order placed successfully! Response: {data}")
        return contract_id  # Return contract for use in close step

    # =====================================================
    # Search open positions
    # =====================================================
    def get_open_positions(self):
        payload = {"accountId": self.account_id}
        self.logger.info("Checking for open positions...")

        resp = self.session.post(
            POSITION_SEARCH_URL, json=payload, headers=self._headers(), timeout=10
        )
        self.logger.debug(f"[DEBUG] Status {resp.status_code} - Raw response: {resp.text}")

        if resp.status_code != 200:
            raise RuntimeError(f"Search open positions HTTP {resp.status_code}: {resp.text}")

        data = resp.json()
        if not data.get("success"):
            raise RuntimeError(f"Search open positions failed: {data}")

        positions = data.get("positions", [])
        return positions

    # =====================================================
    # Close open position
    # =====================================================
    def close_open_position(self, contract_id=None, retries=3, delay=2):
        """Close an open position by contract ID, retrying if not yet registered."""
        for attempt in range(1, retries + 1):
            positions = self.get_open_positions()
            if not positions:
                self.logger.warning(f"[Attempt {attempt}] No open positions yet. Retrying in {delay}s...")
                time.sleep(delay)
                continue

            if not contract_id:
                contract_id = positions[0].get("contractId")
                self.logger.info(f"Auto-detected contract to close: {contract_id}")

            match = next((p for p in positions if p.get("contractId") == contract_id), None)
            if not match:
                self.logger.warning(f"[Attempt {attempt}] Contract {contract_id} not open. Retrying in {delay}s...")
                time.sleep(delay)
                continue

            payload = {"accountId": self.account_id, "contractId": contract_id}
            self.logger.info(f"📉 Closing position for contract {contract_id} (attempt {attempt})...")

            resp = self.session.post(
                POSITION_CLOSE_URL, json=payload, headers=self._headers(), timeout=10
            )
            self.logger.debug(f"[DEBUG] Status {resp.status_code} - Raw response: {resp.text}")

            if resp.status_code != 200:
                self.logger.warning(f"[Attempt {attempt}] Close position HTTP {resp.status_code}. Retrying in {delay}s...")
                time.sleep(delay)
                continue

            data = resp.json()
            if data.get("success"):
                self.logger.info(f"✅ Position closed successfully for {contract_id}")
                return True

            self.logger.warning(f"[Attempt {attempt}] Close failed: {data.get('errorMessage')}. Retrying in {delay}s...")
            time.sleep(delay)

        raise RuntimeError(f"❌ Failed to close position for contract {contract_id} after {retries} attempts.")

    # =====================================================
    # Test order mode
    # =====================================================
    def test_live_order(self, symbol="MNQZ5", size=1):
        """Used for TEST_ORDER_MODE: place and close one market order."""
        self.logger.info(f"🧪 Running test live order for {symbol} (size={size})")
        try:
            contract_id = self.place_market_order(symbol=symbol, side="BUY", size=size)
            self.logger.info("Waiting 2 seconds before attempting close...")
            time.sleep(2)
            self.close_open_position(contract_id)
        except Exception as e:
            self.logger.error(f"❌ Test order failed: {e}")
            raise
