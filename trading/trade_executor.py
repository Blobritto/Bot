import logging
import time
import requests


class TradeExecutor:
    """
    Handles sending trade orders via BrokerAPI and executing entry/exit logic
    triggered by the strategy.
    """

    def __init__(self, broker_api, token_manager, logger=None):
        self.logger = logger or logging.getLogger(__name__)
        self.broker_api = broker_api
        self.token_manager = token_manager

        # Safely extract the trading symbol from BrokerAPI or its config
        self.symbol = getattr(broker_api, "symbol", None)
        if not self.symbol and hasattr(broker_api, "config"):
            self.symbol = broker_api.config.get("symbol", "MNQZ5")
        if not self.symbol:
            self.symbol = "MNQZ5"  # final fallback

        self.logger.info(f"✅ TradeExecutor initialized for symbol: {self.symbol}")

        # Internal state
        self.last_signal = None
        self.last_trade_time = 0
        self.cooldown_sec = 2  # minimum seconds between orders
        self.open_position = None

    # ------------------------------------------------------------------
    # Main trade interface
    # ------------------------------------------------------------------
    def execute_trade(self, symbol, signal, price):
        """
        Executes a live trade when a signal is generated.
        Supported signals: 'BUY', 'SELL', 'EXIT', 'HOLD'
        """
        now = time.time()

        if now - self.last_trade_time < self.cooldown_sec:
            self.logger.debug("Cooldown active — skipping this tick.")
            return

        self.last_trade_time = now

        try:
            # Avoid redundant actions
            if signal == self.last_signal:
                self.logger.debug(f"Duplicate signal ({signal}), skipping execution.")
                return

            self.last_signal = signal

            if signal == "BUY":
                self.logger.info(f"🟢 Executing BUY order for {symbol} @ {price}")
                self.open_position = self.broker_api.place_market_order(symbol, "BUY", size=1)

            elif signal == "SELL":
                self.logger.info(f"🔴 Executing SELL order for {symbol} @ {price}")
                self.open_position = self.broker_api.place_market_order(symbol, "SELL", size=1)

            elif signal == "EXIT":
                if self.open_position:
                    self.logger.info(f"🟡 Closing open position for {symbol}")
                    self.broker_api.close_open_position(self.open_position)
                    self.open_position = None
                else:
                    self.logger.info("EXIT signal received but no open position found.")

            elif signal == "HOLD":
                self.logger.debug("Holding position (no trade).")

        except Exception as e:
            self.logger.error(f"❌ Error during trade execution: {e}", exc_info=True)

    # ------------------------------------------------------------------
    # Helper methods
    # ------------------------------------------------------------------
    def flatten_all_positions(self):
        """Closes any open positions in the account."""
        try:
            positions = self.broker_api.get_open_positions()
            if not positions:
                self.logger.info("No open positions to flatten.")
                return

            for pos in positions:
                contract_id = pos.get("contractId")
                if contract_id:
                    self.logger.info(f"📉 Flattening open position contract {contract_id}")
                    self.broker_api.close_open_position(contract_id)
                    time.sleep(1)

            self.logger.info("✅ All positions flattened.")

        except Exception as e:
            self.logger.error(f"❌ Error flattening positions: {e}", exc_info=True)
