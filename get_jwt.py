import json
import sys
from utils.token_manager import TokenManager

try:
    with open("config.json") as f:
        cfg = json.load(f)
    
    username = cfg.get("USERNAME")
    api_key = cfg.get("API_KEY")
    
    if not username or not api_key:
        print("ERROR: USERNAME or API_KEY not found in config.json")
        sys.exit(1)
    
    # Create TokenManager and authenticate
    tm = TokenManager(username, api_key)
    
    # Get the access token (this will trigger authentication)
    token = tm.get_access_token()
    
    # Output just the token (this is captured by run_bot.bat)
    print(token.strip())
    
except FileNotFoundError:
    print("ERROR: config.json not found")
    sys.exit(1)
except KeyError as e:
    print(f"ERROR: Missing key in config.json: {e}")
    sys.exit(1)
except Exception as e:
    print(f"ERROR: {e}")
    sys.exit(1)