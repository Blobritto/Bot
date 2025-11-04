import json
import time
import threading
import websocket
import logging


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class ProjectXFeed(threading.Thread):
    """
    Handles live WebSocket feed from ProjectX (Topstep).
    Connects to local Java ProjectXFeed server and streams ticks to strategy.
    """

    def __init__(self, symbol: str, username: str, api_key: str):
        super().__init__()
        self.symbol = symbol
        self.username = username
        self.api_key = api_key
        self.ws = None
        self.on_tick = None
        self.last_price = None
        self.keep_running = True

    # ------------------------------------------------------------------
    # WebSocket callbacks
    # ------------------------------------------------------------------
    def _on_open(self, ws):
        logger.info(f"WebSocket connected, subscribing to {self.symbol}")
        try:
            sub_msg = json.dumps({
                "type": "subscribe",
                "symbol": self.symbol,
                "api_key": self.api_key,
                "user": self.username
            })
            ws.send(sub_msg)
        except Exception as e:
            logger.error(f"Error sending subscription: {e}")

    def _on_message(self, ws, message):
        try:
            data = json.loads(message)
            if "last" in data:
                self.last_price = float(data["last"])
                print(f"[Feed] Incoming tick: {self.symbol} @ {self.last_price}")
                if self.on_tick:
                    self.on_tick(self.last_price, data)
            else:
                logger.debug(f"Non-price message: {data}")
        except Exception as e:
            logger.warning(f"Malformed tick: {e} | Raw: {message}")

    def _on_error(self, ws, error):
        logger.error(f"WebSocket error: {error}")

    def _on_close(self, ws, close_status_code, close_msg):
        logger.warning(f"WebSocket closed: {close_status_code} {close_msg}")

    # ------------------------------------------------------------------
    # Thread entrypoint
    # ------------------------------------------------------------------
    def run(self):
        url = "ws://127.0.0.1:9000/feed"  # Local Java ProjectXFeed WebSocket server
        logger.info(f"Started ProjectX WebSocket feed for {self.symbol} @ {url}")

        while self.keep_running:
            try:
                self.ws = websocket.WebSocketApp(
                    url,
                    on_open=self._on_open,
                    on_message=self._on_message,
                    on_error=self._on_error,
                    on_close=self._on_close,
                )

                self.ws.run_forever()
                # Add diagnostic line after the WebSocket loop exits
                logger.warning("[Feed] WebSocket loop exited or failed — reconnecting in 3s")

            except Exception as e:
                logger.error(f"Feed connection error: {e}")

            # Retry after short delay if disconnected
            time.sleep(3.0)

    # ------------------------------------------------------------------
    # Lifecycle helpers
    # ------------------------------------------------------------------
    def stop(self):
        self.keep_running = False
        if self.ws:
            try:
                self.ws.close()
            except Exception:
                pass
        logger.info("ProjectX WebSocket feed stopped.")
