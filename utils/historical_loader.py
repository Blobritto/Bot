"""
Historical Data Loader for TopstepX Trading Bot - WORKING VERSION

Successfully tested! Uses STRING contractId like "CON.F.US.MNQ.Z25"
Based on official ProjectX API documentation.
"""

import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


def load_historical_renko_data(broker_api, contract_id, brick_size, timeframe_seconds, bars_needed=70):
    """
    Load historical bars from TopstepX and convert to Renko bricks.
    
    Parameters:
    - broker_api: BrokerAPI instance with authentication
    - contract_id: Contract STRING (e.g., "CON.F.US.MNQ.Z25")
    - brick_size: Brick size in points
    - timeframe_seconds: Not used (kept for compatibility)
    - bars_needed: Number of Renko bricks needed (default 70)
    
    Returns:
    - List of Renko brick close prices
    """
    
    print("\n" + "="*70)
    print("LOADING HISTORICAL RENKO BRICKS")
    print("="*70)
    print(f"Contract: {contract_id}")
    print(f"Brick Size: {brick_size} points")
    print(f"Target: {bars_needed}+ bricks")
    print("="*70 + "\n")
    
    # Calculate how many bars to fetch
    # Estimate: 5-8 bars per brick on average
    bars_to_fetch = min(bars_needed * 8, 500)
    
    # Fetch historical bars
    print(f"[1] Fetching {bars_to_fetch} 1-minute bars from API...")
    
    bars = fetch_historical_bars(
        broker_api=broker_api,
        contract_id=contract_id,
        bars_to_fetch=bars_to_fetch
    )
    
    if not bars or len(bars) == 0:
        print("❌ API returned no bars")
        print("Bot will warm up from live data instead\n")
        return []
    
    print(f"✓ Received {len(bars)} bars\n")
    
    # Convert bars to Renko bricks
    print(f"[2] Converting bars to Renko bricks...")
    
    renko_bricks = convert_bars_to_renko_bricks(bars, brick_size)
    
    print(f"✓ Generated {len(renko_bricks)} Renko bricks\n")
    
    # Check if we have enough
    if len(renko_bricks) >= bars_needed:
        final_bricks = renko_bricks[-bars_needed:]
        
        print("="*70)
        print("✓ HISTORICAL RENKO BRICKS LOADED SUCCESSFULLY")
        print("="*70)
        print(f"Total bricks generated: {len(renko_bricks)}")
        print(f"Using most recent: {len(final_bricks)} bricks")
        print(f"Brick range: {final_bricks[0]:.2f} to {final_bricks[-1]:.2f}")
        print("✓ Ready to calculate indicators!")
        print("="*70 + "\n")
        
        logger.info(f"Successfully loaded {len(final_bricks)} historical Renko bricks")
        return final_bricks
    
    else:
        print("="*70)
        print("⚠ PARTIAL HISTORICAL DATA")
        print("="*70)
        print(f"Got: {len(renko_bricks)}/{bars_needed} bricks")
        print(f"Missing: {bars_needed - len(renko_bricks)} bricks")
        print("Bot will complete warmup from live data")
        print("="*70 + "\n")
        
        logger.warning(f"Only loaded {len(renko_bricks)}/{bars_needed} bricks")
        return renko_bricks


def fetch_historical_bars(broker_api, contract_id, bars_to_fetch=500):
    """
    Fetch historical bars using TopstepX API.
    
    Parameters:
    - broker_api: BrokerAPI instance
    - contract_id: Contract STRING (e.g., "CON.F.US.MNQ.Z25")
    - bars_to_fetch: Number of bars to fetch (max 20,000)
    
    Returns:
    - List of bars with t, o, h, l, c, v fields
    """
    
    url = "https://api.topstepx.com/api/History/retrieveBars"
    
    # Calculate time range (last 12 hours for 1-minute bars)
    now = datetime.utcnow()
    hours_back = max((bars_to_fetch / 60) * 1.5, 4)  # At least 4 hours
    start_time = now - timedelta(hours=hours_back)
    
    # Payload from documentation (uses STRING contractId!)
    payload = {
        "contractId": contract_id,           # STRING not integer!
        "live": False,                        # Historical data
        "startTime": start_time.isoformat() + "Z",
        "endTime": now.isoformat() + "Z",
        "unit": 2,                           # 2 = Minute
        "unitNumber": 1,                     # 1-minute bars
        "limit": bars_to_fetch,              # Max bars
        "includePartialBar": False
    }
    
    token = broker_api.token_mgr.get_access_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "accept": "text/plain",
        "Content-Type": "application/json"
    }
    
    logger.debug(f"Fetching bars: {payload}")
    
    try:
        response = broker_api.session.post(
            url,
            json=payload,
            headers=headers,
            timeout=30
        )
        
        logger.debug(f"Response status: {response.status_code}")
        
        if response.status_code != 200:
            logger.error(f"API error: {response.status_code}")
            logger.error(f"Response: {response.text[:500]}")
            return []
        
        data = response.json()
        
        if not data.get("success"):
            error_msg = data.get("errorMessage", "Unknown error")
            logger.error(f"API failed: {error_msg}")
            return []
        
        bars = data.get("bars", [])
        
        if not bars:
            logger.warning("API returned success but no bars")
            return []
        
        logger.info(f"Successfully fetched {len(bars)} bars")
        return bars
        
    except Exception as e:
        logger.error(f"Exception fetching bars: {e}")
        import traceback
        traceback.print_exc()
        return []


def convert_bars_to_renko_bricks(bars, brick_size):
    """
    Convert OHLC bars to Renko bricks.
    Processes high/low to capture all brick formations.
    
    Bar format from API:
    {
      "t": "2025-11-08T07:00:00+00:00",  # timestamp
      "o": 25778.25,                      # open
      "h": 25789.25,                      # high
      "l": 25777.0,                       # low
      "c": 25781.75,                      # close
      "v": 345                            # volume
    }
    
    Parameters:
    - bars: List of bars from API
    - brick_size: Brick size in points
    
    Returns:
    - List of Renko brick close prices
    """
    
    if not bars or len(bars) == 0:
        logger.warning("No bars to convert")
        return []
    
    bricks = []
    
    # Initialize first brick from first bar's close
    first_close = bars[0]["c"]
    last_brick = round(first_close / brick_size) * brick_size
    bricks.append(last_brick)
    
    logger.debug(f"First brick at {last_brick:.2f} (from close {first_close:.2f})")
    
    # Process each subsequent bar
    for i, bar in enumerate(bars[1:], 1):
        high = bar["h"]
        low = bar["l"]
        
        # Track bricks before this bar
        bricks_before = len(bricks)
        
        # Form upward bricks
        while high >= last_brick + brick_size:
            last_brick += brick_size
            bricks.append(last_brick)
        
        # Form downward bricks
        while low <= last_brick - brick_size:
            last_brick -= brick_size
            bricks.append(last_brick)
        
        # Log if bricks formed
        if len(bricks) > bricks_before:
            logger.debug(f"Bar {i}: H={high:.2f} L={low:.2f} formed {len(bricks)-bricks_before} brick(s)")
    
    logger.info(f"Converted {len(bars)} bars into {len(bricks)} Renko bricks")
    return bricks