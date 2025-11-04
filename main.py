import logging
import time
import json
import os
import sys
from datetime import datetime

from strategies.renko_stoch_strategy import RenkoStochStrategy
from utils.projectx_bridge import ProjectXBridge
from utils.token_manager import TokenManager
from broker_api import BrokerAPI
from trading.trade_executor import TradeExecutor


# ----------------------------------------------------------------------
# Setup logger (file only during live display mode)
# ----------------------------------------------------------------------
if not os.path.exists("logs"):
    os.makedirs("logs")

log_filename = os.path.join("logs", f"bot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

# Create file handler only (no console output during live display)
file_handler = logging.FileHandler(log_filename, mode="w", encoding="utf-8")
file_handler.setLevel(logging.INFO)
file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

# Configure root logger
logging.basicConfig(
    level=logging.INFO,
    handlers=[file_handler]
)
logger = logging.getLogger(__name__)

# ----------------------------------------------------------------------
# Load configuration
# ----------------------------------------------------------------------
# Print to console during startup
print("=" * 70)
print("  TopstepX Renko-Stoch Trading Bot - Initializing...")
print("=" * 70)

try:
    with open("config.json", "r", encoding="utf-8") as f:
        config = json.load(f)
    print("✓ Configuration loaded")
except FileNotFoundError:
    print("❌ config.json not found! Please create it with your credentials.")
    exit(1)
except json.JSONDecodeError as e:
    print(f"❌ config.json is not valid JSON: {e}")
    exit(1)

symbol = config.get("symbol", "MNQZ5")
brick_size = config.get("renko_brick_size", 5.0)
username = config.get("USERNAME")
api_key = config.get("API_KEY")
contract_id = config.get("contractId", "CON.F.US.MNQ.Z25")

if not username or not api_key:
    print("❌ USERNAME and API_KEY must be set in config.json")
    exit(1)

print(f"✓ Symbol: {symbol}")
print(f"✓ Contract: {contract_id}")
print(f"✓ Brick Size: {brick_size}")
print(f"✓ Account: {config.get('account_name', 'N/A')}")
print()

# ----------------------------------------------------------------------
# Initialize components
# ----------------------------------------------------------------------
print("Initializing components...")

try:
    token_mgr = TokenManager(username, api_key, logger=logger)
    print("✓ Authentication successful")
except Exception as e:
    print(f"❌ Failed to authenticate with TopstepX: {e}")
    print("Please check your USERNAME and API_KEY in config.json")
    exit(1)

try:
    broker_api = BrokerAPI(config, logger=logger)
    print("✓ BrokerAPI initialized")
except Exception as e:
    print(f"❌ Failed to initialize BrokerAPI: {e}")
    exit(1)

logger.info("Initializing trading strategy...")
strategy_config = config.get("strategy", {})

# Get timeframe from config (default to 1 second)
timeframe_str = config.get("timeframe", "1s")
# Parse timeframe (e.g., "1s" -> 1.0 seconds)
if timeframe_str.endswith("s"):
    timeframe_seconds = float(timeframe_str[:-1])
elif timeframe_str.endswith("m"):
    timeframe_seconds = float(timeframe_str[:-1]) * 60
else:
    timeframe_seconds = 1.0

strategy = RenkoStochStrategy(
    brick_size_points=brick_size,
    length_rsi=strategy_config.get("length_rsi", 50),
    length_stoch=strategy_config.get("length_stoch", 10),
    stoch_k=strategy_config.get("stoch_k", 3),
    stoch_d=strategy_config.get("stoch_d", 2),
    overbought=strategy_config.get("overbought", 99),
    oversold=strategy_config.get("oversold", 1),
    timeframe_seconds=timeframe_seconds,
)

# Initialize display variables BEFORE historical loading
# so they can be updated with preloaded indicator values
last_price = 0.0
last_k = 0.0
last_d = 0.0
last_signal = "NONE"
last_brick_count = 0
last_brick_price = 0.0

# Preload historical data for strategy
print("Loading historical data for indicator warmup...")
try:
    from utils.historical_loader import load_historical_renko_data
    
    # Calculate how much data we need for full warmup
    # Need: length_rsi + length_stoch + stoch_k + stoch_d + buffer
    bars_needed = strategy_config.get("length_rsi", 50) + strategy_config.get("length_stoch", 10) + 10
    
    print(f"  Fetching {bars_needed}+ historical Renko bricks for instant warmup...")
    
    historical_prices = load_historical_renko_data(
        broker_api=broker_api,
        contract_id=contract_id,
        brick_size=brick_size,
        timeframe_seconds=timeframe_seconds,
        bars_needed=bars_needed
    )
    
    if historical_prices and len(historical_prices) >= bars_needed:
        print(f"✓ Loaded {len(historical_prices)} historical brick closes")
        strategy.preload_historical_data(historical_prices)
        
        # Check if indicators are ready
        debug_info = strategy.get_debug_info()
        k_count = debug_info.get("k_count", 0)
        d_count = debug_info.get("d_count", 0)
        k_val = debug_info.get("current_k", 0)
        d_val = debug_info.get("current_d", 0)
        
        # Update display variables with preloaded values
        last_k = k_val
        last_d = d_val
        last_brick_count = len(historical_prices)
        
        if k_count > 0 and d_count > 0:
            print(f"✓ Indicators calculated and READY FOR TRADING!")
            print(f"  Initial Stoch K: {k_val:.2f}%, D: {d_val:.2f}%")
            print(f"  Bot can start trading immediately!")
        else:
            print(f"⚠ Indicators partially loaded (K count: {k_count}, D count: {d_count})")
            print(f"  Need {bars_needed - len(historical_prices)} more bricks")
    
    elif historical_prices and len(historical_prices) > 0:
        print(f"⚠ Loaded {len(historical_prices)}/{bars_needed} historical bricks")
        strategy.preload_historical_data(historical_prices)
        remaining = bars_needed - len(historical_prices)
        print(f"  Bot needs {remaining} more live bricks to warm up (~{remaining} seconds)")
        
    else:
        print("⚠ Could not load historical data from TopstepX API")
        print(f"  Bot will warm up from live data ({bars_needed} bricks needed)")
        print(f"  This may take 5-15 minutes depending on market volatility")
        
except Exception as e:
    print(f"⚠ Could not load historical data: {e}")
    print("  Strategy will build indicators from live data")
    import traceback
    traceback.print_exc()

print("✓ Trade executor initialized")
executor = TradeExecutor(broker_api, token_mgr, logger=logger)

# Statistics
tick_count = 0
last_status_time = time.time()
signal_count = {"BUY": 0, "SELL": 0, "EXIT": 0}
start_time = time.time()

# Display state variables (already initialized before historical loading above)
# last_price, last_k, last_d, last_signal, last_brick_count, last_brick_price
last_display_update = 0.0  # Track when we last updated display
display_update_interval = 0.5  # Update display every 0.5 seconds

# ----------------------------------------------------------------------
# Console display helper
# ----------------------------------------------------------------------
def clear_console():
    """Clear the console screen"""
    os.system('cls' if os.name == 'nt' else 'clear')

def draw_display():
    """Draw the live updating display"""
    global tick_count, last_price, last_k, last_d, last_signal, signal_count, start_time, last_brick_count, last_brick_price
    
    # Calculate uptime
    uptime = int(time.time() - start_time)
    uptime_str = f"{uptime//3600:02d}:{(uptime%3600)//60:02d}:{uptime%60:02d}"
    
    # Signal display
    signal_display = {
        "BUY": "BUY ",
        "SELL": "SELL",
        "EXIT": "EXIT",
        "NONE": "NONE"
    }.get(last_signal, "NONE")
    
    # Clear screen and draw
    clear_console()
    
    print("=" * 80)
    print(" " * 25 + "TopstepX Renko-Stoch Trading Bot")
    print("=" * 80)
    print(f"  Symbol: {symbol:<15} | Contract: {contract_id:<35}")
    print(f"  Uptime: {uptime_str:<15} | Ticks: {tick_count:<10} | Brick Size: {brick_size:.2f}")
    
    # Show indicator status
    indicators_ready = (last_k != 0.0 or last_d != 0.0) or last_brick_count >= 65
    indicator_status = "READY ✓" if indicators_ready else f"WARMING UP ({last_brick_count}/65)"
    print(f"  Indicators: {indicator_status:<25}")
    
    print("=" * 80)
    print(" " * 30 + "RENKO BRICK STATUS")
    print("=" * 80)
    print()
    print(f"    Bricks Closed:  {last_brick_count:>6}")
    print(f"    Last Brick:   $ {last_brick_price:>10.2f}")
    print()
    print("=" * 80)
    print(" " * 26 + "STOCHASTIC RSI (On Brick Close)")
    print("=" * 80)
    print()
    print(f"    Current Price:  $ {last_price:>10.2f}")
    print()
    
    # Show warmup status only if indicators truly aren't ready
    if last_k == 0.0 and last_d == 0.0:
        warmup_needed = 65  # length_rsi(50) + length_stoch(10) + stoch_k(3) + stoch_d(2)
        if last_brick_count < warmup_needed:
            warmup_progress = (last_brick_count / warmup_needed) * 100
            print(f"    ⏳ WARMING UP: {last_brick_count}/{warmup_needed} bricks ({warmup_progress:.1f}%)")
            print(f"    Stochastic K:     {'PENDING':<6}")
            print(f"    Stochastic D:     {'PENDING':<6}")
        else:
            # Enough bricks but values still 0 - show zeros
            print(f"    Stochastic K:     {last_k:>6.2f}%")
            print(f"    Stochastic D:     {last_d:>6.2f}%")
    else:
        # Normal display with actual values
        print(f"    Stochastic K:     {last_k:>6.2f}%")
        print(f"    Stochastic D:     {last_d:>6.2f}%")
    print()
    print(f"    Signal:           {signal_display}")
    print()
    print("=" * 80)
    print(" " * 30 + "SIGNAL STATISTICS")
    print("=" * 80)
    print(f"    BUY Signals:    {signal_count['BUY']:>5}")
    print(f"    SELL Signals:   {signal_count['SELL']:>5}")
    print(f"    EXIT Signals:   {signal_count['EXIT']:>5}")
    print("=" * 80)
    print(" " * 28 + "Press CTRL+C to stop")
    print("=" * 80)
    
    # Flush to ensure immediate display
    sys.stdout.flush()

# ----------------------------------------------------------------------
# Tick callback for ProjectXBridge
# ----------------------------------------------------------------------
def _on_tick_msg(msg: dict):
    """
    Callback function that handles incoming market data from the Java feed.
    Processes each tick and sends it to the strategy for signal generation.
    """
    global tick_count, last_status_time, last_price, last_k, last_d, last_signal, signal_count, last_display_update, last_brick_count, last_brick_price
    
    try:
        msg_type = msg.get("type", "")
        data = msg.get("data", {})
        
        # Handle if data is a list (SignalR sends [contractId, payload])
        if isinstance(data, list):
            if len(data) >= 2:
                # data[0] is contract ID, data[1] is the actual data
                data = data[1] if isinstance(data[1], dict) else {}
            else:
                return
        
        # Ensure data is a dictionary
        if not isinstance(data, dict):
            return
        
        # Try different price fields from the feed
        price = None
        
        # For TRADE messages
        if msg_type == "trade":
            price = (
                data.get("Price")
                or data.get("price")
                or data.get("Last")
            )
        # For QUOTE messages
        elif msg_type == "quote":
            price = (
                data.get("LastPrice")
                or data.get("Last")
                or data.get("Bid")  # Fallback to bid
            )
        # Generic fallback
        else:
            price = (
                data.get("LastPrice")
                or data.get("Price")
                or data.get("price")
                or data.get("last")
                or data.get("Bid")
            )
        
        if price is None:
            # No price data in this message, skip it
            return

        price = float(price)
        tick_count += 1
        last_price = price
        
        # Feed price to strategy - only calculates on brick close
        signal = strategy.on_price_tick(price)
        
        # Get current values (may not change every tick)
        k, d = strategy.get_last_stoch_values()
        last_k = k
        last_d = d
        
        # Get brick info
        debug_info = strategy.get_debug_info()
        last_brick_count = debug_info.get("brick_count", 0)
        last_brick_price = debug_info.get("last_brick_price", 0.0)
        
        # Format signal display
        if signal and signal != "HOLD":
            last_signal = signal
            if signal in signal_count:
                signal_count[signal] += 1
        else:
            last_signal = "NONE"
        
        # Only update display every 0.5 seconds to prevent flickering
        current_time = time.time()
        if current_time - last_display_update >= display_update_interval:
            draw_display()
            last_display_update = current_time
        
        # Print status update every 60 seconds
        current_time = time.time()
        if current_time - last_status_time >= 60:
            logger.info(f"📊 Status Update - Ticks: {tick_count} | Bot Running: OK")
            last_status_time = current_time

        # Execute trades based on strategy signals
        if signal in ("BUY", "SELL"):
            logger.info(f"")
            logger.info(f"{'='*70}")
            logger.info(f"🔔 STRATEGY SIGNAL TRIGGERED!")
            logger.info(f"{'='*70}")
            logger.info(f"Signal: {signal}")
            logger.info(f"Price: ${price:.2f}")
            logger.info(f"Stochastic K: {k:.2f}")
            logger.info(f"Stochastic D: {d:.2f}")
            logger.info(f"{'='*70}")
            logger.info(f"")
            executor.execute_trade(symbol, signal, price)
        elif signal == "EXIT":
            logger.info(f"")
            logger.info(f"🔔 EXIT signal at ${price:.2f}")
            logger.info(f"")
            executor.execute_trade(symbol, signal, price)

    except Exception as e:
        logger.exception(f"Error in tick callback: {e}")

# ----------------------------------------------------------------------
# Connect to the local Java feed via ProjectXBridge
# ----------------------------------------------------------------------
logger.info("=" * 70)
logger.info("Connecting to market data feed...")
logger.info("=" * 70)

# Create bridge with callback
bridge = ProjectXBridge(callback=_on_tick_msg, logger=logger)

# Get JWT token from TokenManager and set it in the bridge
logger.info("Retrieving JWT token...")
try:
    jwt_token = token_mgr.get_access_token()
    bridge.set_jwt_token(jwt_token)
    logger.info("✅ JWT token ready")
except Exception as e:
    logger.error(f"❌ Failed to get JWT token: {e}")
    exit(1)

# Start bridge and wait for connection (60 second timeout)
logger.info("Starting ProjectXBridge...")
if not bridge.start_and_wait_connected(timeout=60):
    logger.error("=" * 70)
    logger.error("❌ FAILED TO CONNECT TO JAVA FEED")
    logger.error("=" * 70)
    logger.error("Possible causes:")
    logger.error("  1. Java feed not running - make sure run_bot.bat started it")
    logger.error("  2. Port 5678 is blocked by firewall")
    logger.error("  3. Java compilation failed")
    logger.error("=" * 70)
    exit(1)

logger.info("=" * 70)
logger.info("✅ ALL SYSTEMS READY - BOT IS LIVE")
logger.info("=" * 70)
logger.info("Subscribing to market data...")

# Send subscription command to Java feed
try:
    time.sleep(2)  # Give feed time to fully connect
    bridge.send_command(f"SUB {contract_id}")
    logger.info(f"📢 Sent subscription request for {contract_id}")
    time.sleep(1)
except Exception as e:
    logger.warning(f"Could not send subscription command: {e}")

# Clear console and show initial display
logger.info("Starting live display...")
time.sleep(1)
draw_display()

# ----------------------------------------------------------------------
# Main event loop
# ----------------------------------------------------------------------
try:
    while True:
        time.sleep(10.0)  # Main loop just keeps program alive

except KeyboardInterrupt:
    # Clear display and show shutdown message
    clear_console()
    print("")
    print("=" * 70)
    print("⚠  Interrupted by user. Shutting down...")
    print("=" * 70)
    
finally:
    try:
        print("Closing bridge connection...")
        bridge.stop()
    except Exception as e:
        print(f"Error stopping bridge: {e}")
    
    uptime = int(time.time() - start_time)
    print("")
    print("=" * 70)
    print("📊 Session Statistics:")
    print(f"   Total Ticks Received: {tick_count}")
    print(f"   Session Duration: {uptime//3600:02d}:{(uptime%3600)//60:02d}:{uptime%60:02d}")
    print(f"   BUY Signals: {signal_count['BUY']}")
    print(f"   SELL Signals: {signal_count['SELL']}")
    print(f"   EXIT Signals: {signal_count['EXIT']}")
    print("=" * 70)
    print("✓ Bot stopped cleanly.")
    print(f"✓ Full logs saved to: {log_filename}")
    print("=" * 70)