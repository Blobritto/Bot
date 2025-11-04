import numpy as np
from collections import deque
import time


class RenkoStochStrategy:
    def __init__(
        self,
        brick_size_points: float = 5.0,
        length_rsi: int = 50,
        length_stoch: int = 10,
        stoch_k: int = 3,
        stoch_d: int = 2,
        overbought: float = 99,
        oversold: float = 1,
        timeframe_seconds: float = 1.0,
    ):
        """
        Renko-based Stochastic RSI trading strategy.
        Matches TradingView Stoch RSI indicator settings.
        Bricks close on timeframe intervals (1 second default).
        
        Parameters:
        - brick_size_points: Size of each Renko brick in points
        - length_rsi: RSI calculation period (50 in your setup)
        - length_stoch: Stochastic lookback period (10 in your setup)
        - stoch_k: %K smoothing period (3 in your setup)
        - stoch_d: %D smoothing period (2 in your setup)
        - overbought: Overbought threshold (99 in your setup)
        - oversold: Oversold threshold (1 in your setup)
        - timeframe_seconds: Time interval for brick evaluation (1 second)
        """
        self.brick_size = brick_size_points
        self.length_rsi = length_rsi
        self.length_stoch = length_stoch
        self.stoch_k = stoch_k
        self.stoch_d = stoch_d
        self.overbought = overbought
        self.oversold = oversold
        self.timeframe_seconds = timeframe_seconds

        # Price history - need enough for RSI + Stochastic calculations
        max_length = length_rsi + length_stoch + stoch_k + stoch_d + 10
        self.prices = deque(maxlen=max_length)
        
        # RSI values
        self.rsi_values = deque(maxlen=length_stoch + 10)
        
        # Raw Stochastic RSI values (before smoothing)
        self.raw_stoch_rsi = deque(maxlen=stoch_k + 5)
        
        # %K values (smoothed Stoch RSI)
        self.k_values = deque(maxlen=stoch_d + 5)
        
        # %D values (smoothed %K)
        self.d_values = deque(maxlen=5)
        
        self.last_signal = None
        self.last_brick = None
        self.current_position = None  # None, "LONG", "SHORT"
        self.brick_count = 0  # Track number of bricks closed
        self.last_brick_price = 0.0  # Track last brick close price
        
        # Time-based brick tracking
        self.last_brick_time = 0.0
        self.current_period_high = 0.0
        self.current_period_low = float('inf')
        self.last_tick_price = 0.0

    def on_price_tick(self, price: float):
        """
        Handle a new tick price and update indicators.
        Evaluates bricks on 1-second intervals (timeframe-based Renko).
        Returns signal string like 'BUY','SELL','EXIT', or None.
        """
        if price is None:
            return None

        current_time = time.time()
        self.last_tick_price = price
        
        # Track high/low for current period
        if price > self.current_period_high:
            self.current_period_high = price
        if price < self.current_period_low:
            self.current_period_low = price

        # Check if it's time to evaluate brick (1 second interval)
        if self.last_brick_time == 0:
            # First tick - initialize brick at proper multiple
            self.last_brick_time = current_time
            # Snap first brick to brick_size multiple
            self.last_brick = round(price / self.brick_size) * self.brick_size
            self.current_period_high = price
            self.current_period_low = price
            print(f"[DEBUG] First brick initialized at {self.last_brick:.2f} (from price {price:.2f})")
            return None
        
        time_elapsed = current_time - self.last_brick_time
        
        # Only evaluate brick formation at timeframe intervals (1 second)
        if time_elapsed < self.timeframe_seconds:
            return None
        
        # Time to check for brick formation
        # Use the close price (last tick price) for the period
        close_price = self.last_tick_price
        brick_closed = False
        
        # Check if price moved enough to form brick(s)
        diff = close_price - self.last_brick
        
        if abs(diff) >= self.brick_size:
            # New brick(s) formed!
            # Use proper directional formation
            bricks_formed = 0
            
            if diff > 0:
                # Upward bricks
                while close_price >= self.last_brick + self.brick_size:
                    self.last_brick += self.brick_size
                    self.prices.append(self.last_brick)
                    bricks_formed += 1
            else:
                # Downward bricks
                while close_price <= self.last_brick - self.brick_size:
                    self.last_brick -= self.brick_size
                    self.prices.append(self.last_brick)
                    bricks_formed += 1
            
            if bricks_formed > 0:
                self.brick_count += bricks_formed
                self.last_brick_price = self.last_brick
                brick_closed = True
                
                # Validate brick is properly aligned
                expected_alignment = round(self.last_brick / self.brick_size) * self.brick_size
                if abs(self.last_brick - expected_alignment) > 0.01:
                    print(f"[WARNING] Brick misalignment detected! {self.last_brick:.2f} vs expected {expected_alignment:.2f}")
                
                print(f"\n{'='*70}")
                print(f"[DEBUG] {bricks_formed} BRICK(S) CLOSED, Total: #{self.brick_count}, Last brick: {self.last_brick:.2f}")
                print(f"[DEBUG] Close price was {close_price:.2f}, Last brick now at {self.last_brick:.2f}")
                print(f"[DEBUG] Brick alignment check: {self.last_brick:.2f} % {self.brick_size:.2f} = {self.last_brick % self.brick_size:.4f} (should be 0.0000)")
                print(f"{'='*70}")
        
        # Reset period tracking for next interval
        self.last_brick_time = current_time
        self.current_period_high = close_price
        self.current_period_low = close_price

        # ONLY calculate indicators when a brick closes
        if not brick_closed:
            return None

        # Need enough data for calculations
        if len(self.prices) < self.length_rsi + 1:
            return None

        # Calculate indicators on brick close
        self._update_rsi()
        
        print(f"[DEBUG] After RSI calc: rsi_values count={len(self.rsi_values)}")
        if self.rsi_values:
            print(f"[DEBUG] Last RSI value: {self.rsi_values[-1]:.2f}")
        
        if len(self.rsi_values) < self.length_stoch:
            print(f"[DEBUG] Not enough RSI values yet ({len(self.rsi_values)}/{self.length_stoch})")
            return None
            
        self._update_stoch_rsi()
        
        print(f"[DEBUG] After Stoch calc: k_values={len(self.k_values)}, d_values={len(self.d_values)}")
        if self.k_values and self.d_values:
            print(f"[DEBUG] Last K={self.k_values[-1]:.2f}, Last D={self.d_values[-1]:.2f}")

        # Generate trading signal
        signal = self.evaluate_signal()
        
        if signal:
            self.last_signal = signal
            return signal
        
        return None

    def _update_rsi(self):
        """
        Calculate RSI (Relative Strength Index).
        
        RSI Formula:
        1. Calculate price changes
        2. Separate gains and losses
        3. Calculate average gain and average loss
        4. RSI = 100 - (100 / (1 + RS))
           where RS = Average Gain / Average Loss
        """
        prices_array = np.array(list(self.prices))
        
        # Need at least length_rsi + 1 prices for RSI
        if len(prices_array) < self.length_rsi + 1:
            return
        
        # Calculate price changes
        deltas = np.diff(prices_array)
        
        # Separate gains and losses
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        
        # Get the last length_rsi values
        recent_gains = gains[-(self.length_rsi):]
        recent_losses = losses[-(self.length_rsi):]
        
        # Calculate average gain and loss
        avg_gain = np.mean(recent_gains)
        avg_loss = np.mean(recent_losses)
        
        # Calculate RSI
        if avg_loss == 0:
            rsi = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi = 100.0 - (100.0 / (1.0 + rs))
        
        self.rsi_values.append(rsi)

    def _update_stoch_rsi(self):
        """
        Calculate Stochastic RSI.
        
        Stoch RSI Formula:
        1. Raw Stoch RSI = (RSI - Lowest RSI) / (Highest RSI - Lowest RSI) * 100
        2. %K = SMA of Raw Stoch RSI over stoch_k periods
        3. %D = SMA of %K over stoch_d periods
        
        This matches TradingView's Stoch RSI calculation.
        """
        # Get the last length_stoch RSI values
        rsi_window = list(self.rsi_values)[-self.length_stoch:]
        
        if len(rsi_window) < self.length_stoch:
            return
        
        current_rsi = rsi_window[-1]
        lowest_rsi = min(rsi_window)
        highest_rsi = max(rsi_window)
        
        # Calculate raw Stochastic RSI
        if highest_rsi - lowest_rsi == 0:
            raw_stoch = 50.0  # Neutral when no range
        else:
            raw_stoch = ((current_rsi - lowest_rsi) / (highest_rsi - lowest_rsi)) * 100.0
        
        self.raw_stoch_rsi.append(raw_stoch)
        
        # Calculate %K (smoothed Stoch RSI)
        if len(self.raw_stoch_rsi) >= self.stoch_k:
            k_value = np.mean(list(self.raw_stoch_rsi)[-self.stoch_k:])
            self.k_values.append(k_value)
            print(f"[DEBUG calc_stoch] K calculated: {k_value:.2f}, k_values now has {len(self.k_values)} items")
        
        # Calculate %D (smoothed %K)
        if len(self.k_values) >= self.stoch_d:
            d_value = np.mean(list(self.k_values)[-self.stoch_d:])
            self.d_values.append(d_value)
            print(f"[DEBUG calc_stoch] D calculated: {d_value:.2f}, d_values now has {len(self.d_values)} items")
            print(f"[DEBUG calc_stoch] RSI range: min={lowest_rsi:.2f}, max={highest_rsi:.2f}, current={current_rsi:.2f}, raw_stoch={raw_stoch:.2f}")

    def get_last_stoch_values(self):
        """Return the latest %K and %D values."""
        # DEBUG: Print deque status
        print(f"[DEBUG get_last_stoch_values] k_values len={len(self.k_values)}, d_values len={len(self.d_values)}")
        
        k = self.k_values[-1] if self.k_values else 0.0
        d = self.d_values[-1] if self.d_values else 0.0
        
        print(f"[DEBUG get_last_stoch_values] Returning K={k:.2f}, D={d:.2f}")
        return k, d

    def evaluate_signal(self):
        """
        Generate trading signals based on Stochastic RSI crossovers and your levels.
        
        Your Strategy (keeping your existing rules):
        - BUY: When %K crosses above %D in oversold region (< 1)
        - SELL: When %K crosses below %D in overbought region (> 99)
        - EXIT: When momentum reverses (opposite crossover)
        """
        # Need at least 2 periods to detect crossovers
        if len(self.k_values) < 2 or len(self.d_values) < 2:
            return None

        # Current values
        k_curr = self.k_values[-1]
        d_curr = self.d_values[-1]
        
        # Previous values
        k_prev = self.k_values[-2]
        d_prev = self.d_values[-2]

        # Detect crossovers
        bullish_cross = k_prev <= d_prev and k_curr > d_curr  # %K crosses above %D
        bearish_cross = k_prev >= d_prev and k_curr < d_curr  # %K crosses below %D

        # === ENTRY SIGNALS ===
        
        # BUY signal: Bullish crossover in oversold region
        if bullish_cross and k_curr < self.oversold:
            if self.current_position == "SHORT":
                self.current_position = None
                return "EXIT"
            elif self.current_position is None:
                self.current_position = "LONG"
                return "BUY"
        
        # SELL signal: Bearish crossover in overbought region
        if bearish_cross and k_curr > self.overbought:
            if self.current_position == "LONG":
                self.current_position = None
                return "EXIT"
            elif self.current_position is None:
                self.current_position = "SHORT"
                return "SELL"

        # === EXIT SIGNALS ===
        
        # Exit LONG: Bearish crossover
        if bearish_cross and self.current_position == "LONG":
            self.current_position = None
            return "EXIT"
        
        # Exit SHORT: Bullish crossover
        if bullish_cross and self.current_position == "SHORT":
            self.current_position = None
            return "EXIT"

        return None

    def get_current_rsi(self):
        """Get the current RSI value for debugging."""
        return self.rsi_values[-1] if self.rsi_values else 0.0
    
    def preload_historical_data(self, historical_prices):
        """
        Preload historical brick close prices to warm up indicators.
        
        Parameters:
        - historical_prices: List of historical brick close prices (oldest to newest)
        """
        if not historical_prices or len(historical_prices) == 0:
            return
        
        print(f"  Preloading {len(historical_prices)} historical bricks...")
        
        # Add each historical price
        for price in historical_prices:
            self.prices.append(price)
            self.brick_count += 1
            self.last_brick = price
            self.last_brick_price = price
        
        # Calculate RSI for all historical data
        if len(self.prices) >= self.length_rsi + 1:
            # Calculate RSI for each point where we have enough data
            for i in range(self.length_rsi, len(self.prices)):
                # Get slice for RSI calculation
                price_slice = list(self.prices)[i-self.length_rsi:i+1]
                
                # Calculate RSI
                prices_array = np.array(price_slice)
                deltas = np.diff(prices_array)
                gains = np.where(deltas > 0, deltas, 0)
                losses = np.where(deltas < 0, -deltas, 0)
                
                avg_gain = np.mean(gains)
                avg_loss = np.mean(losses)
                
                if avg_loss == 0:
                    rsi = 100.0
                else:
                    rs = avg_gain / avg_loss
                    rsi = 100.0 - (100.0 / (1.0 + rs))
                
                self.rsi_values.append(rsi)
        
        # Calculate Stochastic RSI if we have enough RSI values
        if len(self.rsi_values) >= self.length_stoch:
            print(f"  [DEBUG preload] Calculating Stochastic RSI for {len(self.rsi_values)} RSI values...")
            
            # Calculate Stoch RSI for EACH point where we have enough RSI data
            # Start from the first point where we have length_stoch RSI values
            num_points = len(self.rsi_values) - self.length_stoch + 1
            print(f"  [DEBUG preload] Will calculate {num_points} Stochastic values")
            
            for i in range(self.length_stoch - 1, len(self.rsi_values)):
                # Get window of RSI values
                rsi_window = list(self.rsi_values)[i-self.length_stoch+1:i+1]
                
                current_rsi = rsi_window[-1]
                lowest_rsi = min(rsi_window)
                highest_rsi = max(rsi_window)
                
                if highest_rsi - lowest_rsi == 0:
                    raw_stoch = 50.0
                else:
                    raw_stoch = ((current_rsi - lowest_rsi) / (highest_rsi - lowest_rsi)) * 100.0
                
                self.raw_stoch_rsi.append(raw_stoch)
                
                # Calculate %K if we have enough raw stoch values
                if len(self.raw_stoch_rsi) >= self.stoch_k:
                    k_value = np.mean(list(self.raw_stoch_rsi)[-self.stoch_k:])
                    self.k_values.append(k_value)
                
                # Calculate %D if we have enough K values
                if len(self.k_values) >= self.stoch_d:
                    d_value = np.mean(list(self.k_values)[-self.stoch_d:])
                    self.d_values.append(d_value)
            
            print(f"  [DEBUG preload] Generated {len(self.raw_stoch_rsi)} raw stoch, {len(self.k_values)} K, {len(self.d_values)} D values")
        
        k, d = self.get_last_stoch_values()
        print(f"  Historical indicators calculated:")
        print(f"    - RSI values: {len(self.rsi_values)}")
        print(f"    - Stoch RSI K: {k:.2f}%")
        print(f"    - Stoch RSI D: {d:.2f}%")
        print(f"  Strategy ready for live trading!")

    def get_debug_info(self):
        """Get detailed information for debugging."""
        k, d = self.get_last_stoch_values()
        return {
            "price_count": len(self.prices),
            "brick_count": self.brick_count,
            "last_brick_price": self.last_brick_price,
            "rsi_count": len(self.rsi_values),
            "current_rsi": self.get_current_rsi(),
            "raw_stoch_rsi_count": len(self.raw_stoch_rsi),
            "k_count": len(self.k_values),
            "d_count": len(self.d_values),
            "current_k": k,
            "current_d": d,
            "position": self.current_position,
            "last_signal": self.last_signal,
            "oversold": self.oversold,
            "overbought": self.overbought,
            "settings": {
                "brick_size": self.brick_size,
                "length_rsi": self.length_rsi,
                "length_stoch": self.length_stoch,
                "stoch_k": self.stoch_k,
                "stoch_d": self.stoch_d,
            }
        }
    
    def did_brick_close(self):
        """Check if the last tick closed a brick."""
        return self.brick_count > 0