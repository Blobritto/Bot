import socket
import json
import threading
import time
import logging


class ProjectXBridge:
    """
    Bridge between the Python trading bot and the Java market-data feed.

    • Connects to localhost:5678 (FeedBridge.java)
    • Sends JWT token first
    • Receives lines such as:
        QUOTE|CON.F.US.MNQZ5|{"Bid":4825.75,"Ask":4826.00}
        TRADE|CON.F.US.MNQZ5|{"Price":4825.75,"Volume":1}
        DEPTH|CON.F.US.MNQZ5|{"Depth":[...]}
        LOG|[Feed] Connected to ProjectX hub.
    • Converts each message into a dict and dispatches it to callback.
    """

    def __init__(self, callback, host="127.0.0.1", port=5678, logger=None):
        self.callback = callback
        self.host = host
        self.port = port
        self.logger = logger or logging.getLogger(__name__)
        self.socket = None
        self.thread = None
        self.stop_flag = threading.Event()
        self.jwt_token = None
        self.connected_event = threading.Event()

    # ------------------------------------------------------------------
    def set_jwt_token(self, token: str):
        """Set the JWT token to use for authentication."""
        self.jwt_token = token
        self.logger.debug(f"JWT token set (length: {len(token) if token else 0})")

    # ------------------------------------------------------------------
    def start_and_wait_connected(self, timeout=30):
        """Start the bridge and wait for connection to be established."""
        if self.thread and self.thread.is_alive():
            self.logger.warning("ProjectXBridge already running.")
            return True
        
        self.stop_flag.clear()
        self.connected_event.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        
        # Wait for connection
        self.logger.info(f"Waiting for connection (timeout: {timeout}s)...")
        if self.connected_event.wait(timeout=timeout):
            self.logger.info("✅ ProjectXBridge connected successfully")
            return True
        else:
            self.logger.error("❌ ProjectXBridge connection timeout")
            return False

    # ------------------------------------------------------------------
    def start(self):
        """Start the background reader thread without waiting."""
        if self.thread and self.thread.is_alive():
            self.logger.warning("ProjectXBridge already running.")
            return
        self.stop_flag.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    # ------------------------------------------------------------------
    def stop(self):
        """Stop the feed and close socket."""
        self.logger.info("Stopping ProjectXBridge...")
        self.stop_flag.set()
        try:
            if self.socket:
                self.socket.shutdown(socket.SHUT_RDWR)
                self.socket.close()
        except Exception as e:
            self.logger.debug(f"Exception during socket close: {e}")
        self.socket = None
        self.logger.info("ProjectXBridge stopped.")

    # ------------------------------------------------------------------
    def send_command(self, command: str):
        """Send a command to the Java bridge, e.g. 'SUB SYMBOL' or 'STOP'."""
        try:
            if self.socket:
                self.socket.sendall((command.strip() + "\n").encode("utf-8"))
                self.logger.debug(f"Sent command: {command}")
        except Exception as e:
            self.logger.error(f"Failed to send command '{command}': {e}")

    # ------------------------------------------------------------------
    def _run(self):
        """Main connection loop with retry logic."""
        retry_count = 0
        max_retries = 10
        retry_delay = 5
        
        while not self.stop_flag.is_set() and retry_count < max_retries:
            try:
                self.logger.info(f"Connecting to Java bridge at {self.host}:{self.port} (attempt {retry_count + 1}/{max_retries})...")
                self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self.socket.settimeout(10)
                self.socket.connect((self.host, self.port))
                
                if not self.jwt_token:
                    self.logger.error("JWT token not set! Call set_jwt_token() first.")
                    time.sleep(retry_delay)
                    retry_count += 1
                    continue
                
                self.logger.info("Connected to FeedBridge; sending JWT...")
                self.socket.sendall((self.jwt_token.strip() + "\n").encode("utf-8"))
                
                # Signal that we're connected
                self.connected_event.set()
                retry_count = 0  # Reset retry counter on successful connection
                self.logger.info("JWT sent successfully. Listening for feed data...")

                # Now read lines until disconnected
                self.socket.settimeout(None)
                buf = b""
                while not self.stop_flag.is_set():
                    data = self.socket.recv(4096)
                    if not data:
                        raise ConnectionError("FeedBridge disconnected.")
                    buf += data
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        line = line.decode("utf-8", errors="ignore").strip()
                        if line:
                            self._handle_line(line)

            except ConnectionRefusedError:
                self.connected_event.clear()
                self.logger.error(f"Connection refused. Is the Java feed running on port {self.port}?")
                retry_count += 1
                try:
                    if self.socket:
                        self.socket.close()
                except Exception:
                    pass
                if not self.stop_flag.is_set():
                    time.sleep(retry_delay)
                    
            except Exception as e:
                self.connected_event.clear()
                self.logger.warning(f"Bridge connection error: {e}")
                retry_count += 1
                try:
                    if self.socket:
                        self.socket.close()
                except Exception:
                    pass
                if not self.stop_flag.is_set():
                    self.logger.info(f"Reconnecting in {retry_delay}s...")
                    time.sleep(retry_delay)

        if retry_count >= max_retries:
            self.logger.error(f"❌ Failed to connect after {max_retries} attempts. Giving up.")

    # ------------------------------------------------------------------
    def _handle_line(self, line: str):
        """Parse a single line from the Java feed and dispatch it."""
        try:
            if "|" in line:
                parts = line.split("|", 2)
                msg_type = parts[0].lower()
                contract = parts[1] if len(parts) > 1 else None
                payload = parts[2] if len(parts) > 2 else "{}"
                
                try:
                    raw_data = json.loads(payload)
                    
                    # SignalR Java client may send data as array: [contractId, actualData]
                    # or as object directly
                    if isinstance(raw_data, list) and len(raw_data) >= 2:
                        # Array format: [contractId, data]
                        data = raw_data[1] if isinstance(raw_data[1], dict) else raw_data[1]
                    elif isinstance(raw_data, dict):
                        # Direct object format
                        data = raw_data
                    else:
                        # Unknown format, wrap it
                        data = {"raw": raw_data}
                        
                except json.JSONDecodeError:
                    data = {"raw": payload}
                
                msg = {"type": msg_type, "contract": contract, "data": data}
                
                if msg_type == "log":
                    if isinstance(data, dict):
                        log_msg = data.get("raw", payload)
                    else:
                        log_msg = str(data)
                    self.logger.info(f"[JavaFeed] {log_msg}")
                else:
                    # Dispatch to callback for quotes, trades, depth
                    self.callback(msg)
            else:
                # Fallback: assume it's a raw JSON message (old style)
                try:
                    msg = json.loads(line)
                    self.callback(msg)
                except json.JSONDecodeError:
                    self.logger.warning(f"Unable to parse line: {line[:100]}")

        except Exception as e:
            self.logger.error(f"Failed to parse line from feed: {e} | line={line[:100]}")