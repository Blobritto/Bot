"""
Brick Cache System for TopstepX Trading Bot

Caches recent Renko bricks to disk for instant warmup on subsequent starts.
First run: Slow (builds from historical/live data)
All subsequent runs: INSTANT (loads from cache + adds recent bricks)
"""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


class BrickCache:
    """
    Manages a local cache of historical Renko bricks.
    Enables instant warmup on bot restart.
    """
    
    def __init__(self, cache_dir="brick_cache", max_age_hours=72):
        """
        Initialize brick cache.
        
        Parameters:
        - cache_dir: Directory to store cache files
        - max_age_hours: Maximum age of cached data (72h = 3 days)
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.max_age_hours = max_age_hours
        logger.info(f"Brick cache initialized: {self.cache_dir}")
    
    def get_cache_file(self, contract_id, brick_size):
        """Get the cache filename for a specific contract and brick size."""
        # Sanitize contract_id for filename
        safe_contract = contract_id.replace(".", "_").replace("/", "_")
        filename = f"{safe_contract}_bricks_{brick_size}pt.json"
        return self.cache_dir / filename
    
    def save_bricks(self, contract_id, brick_size, bricks):
        """
        Save bricks to cache.
        
        Parameters:
        - contract_id: Contract identifier
        - brick_size: Brick size in points
        - bricks: List of brick close prices
        """
        cache_file = self.get_cache_file(contract_id, brick_size)
        
        # Keep last 150 bricks (more than enough for any indicator)
        bricks_to_save = bricks[-150:] if len(bricks) > 150 else bricks
        
        cache_data = {
            "contract_id": contract_id,
            "brick_size": brick_size,
            "timestamp": datetime.utcnow().isoformat(),
            "brick_count": len(bricks_to_save),
            "bricks": bricks_to_save,
            "first_brick": bricks_to_save[0] if bricks_to_save else None,
            "last_brick": bricks_to_save[-1] if bricks_to_save else None
        }
        
        try:
            with open(cache_file, 'w') as f:
                json.dump(cache_data, f, indent=2)
            logger.info(f"✓ Saved {len(bricks_to_save)} bricks to cache")
            print(f"[Brick Cache] ✓ Saved {len(bricks_to_save)} bricks to {cache_file.name}")
        except Exception as e:
            logger.error(f"Failed to save cache: {e}")
            print(f"[Brick Cache] ⚠ Failed to save cache: {e}")
    
    def load_bricks(self, contract_id, brick_size, min_bricks=70):
        """
        Load bricks from cache if available and valid.
        
        Parameters:
        - contract_id: Contract identifier  
        - brick_size: Brick size in points
        - min_bricks: Minimum number of bricks required
        
        Returns:
        - List of brick prices, or None if cache invalid/missing
        """
        cache_file = self.get_cache_file(contract_id, brick_size)
        
        if not cache_file.exists():
            logger.info("No cache file found")
            print(f"[Brick Cache] No existing cache found")
            return None
        
        try:
            with open(cache_file, 'r') as f:
                cache_data = json.load(f)
            
            # Check if cache is too old
            cache_time = datetime.fromisoformat(cache_data["timestamp"])
            age_hours = (datetime.utcnow() - cache_time).total_seconds() / 3600
            
            if age_hours > self.max_age_hours:
                logger.warning(f"Cache is {age_hours:.1f} hours old (max {self.max_age_hours}h)")
                print(f"[Brick Cache] Cache expired ({age_hours:.1f}h old, max {self.max_age_hours}h)")
                return None
            
            bricks = cache_data.get("bricks", [])
            
            if len(bricks) < min_bricks:
                logger.warning(f"Cache has only {len(bricks)} bricks (need {min_bricks})")
                print(f"[Brick Cache] Cache has only {len(bricks)}/{min_bricks} bricks")
                return None
            
            logger.info(f"✓ Loaded {len(bricks)} bricks from cache (age: {age_hours:.1f}h)")
            print(f"[Brick Cache] ✓ Loaded {len(bricks)} bricks from cache")
            print(f"[Brick Cache]   Age: {age_hours:.1f} hours")
            print(f"[Brick Cache]   Range: {bricks[0]:.2f} to {bricks[-1]:.2f}")
            
            return bricks
            
        except Exception as e:
            logger.error(f"Failed to load cache: {e}")
            print(f"[Brick Cache] ⚠ Failed to load cache: {e}")
            return None
    
    def append_brick(self, contract_id, brick_size, new_brick):
        """
        Add a new live brick to the cache.
        Called each time a brick closes during live trading.
        
        Parameters:
        - contract_id: Contract identifier
        - brick_size: Brick size in points
        - new_brick: New brick close price
        """
        cache_file = self.get_cache_file(contract_id, brick_size)
        
        # Load existing cache
        if cache_file.exists():
            try:
                with open(cache_file, 'r') as f:
                    cache_data = json.load(f)
                bricks = cache_data.get("bricks", [])
            except:
                bricks = []
        else:
            bricks = []
        
        # Add new brick if it's different from last
        if not bricks or bricks[-1] != new_brick:
            bricks.append(new_brick)
            logger.debug(f"Added brick {new_brick} to cache")
        
        # Save updated cache
        self.save_bricks(contract_id, brick_size, bricks)
    
    def get_cache_info(self, contract_id, brick_size):
        """Get information about cached data without loading it."""
        cache_file = self.get_cache_file(contract_id, brick_size)
        
        if not cache_file.exists():
            return {"exists": False}
        
        try:
            with open(cache_file, 'r') as f:
                cache_data = json.load(f)
            
            cache_time = datetime.fromisoformat(cache_data["timestamp"])
            age_hours = (datetime.utcnow() - cache_time).total_seconds() / 3600
            
            return {
                "exists": True,
                "brick_count": cache_data.get("brick_count", 0),
                "age_hours": age_hours,
                "timestamp": cache_data["timestamp"],
                "first_brick": cache_data.get("first_brick"),
                "last_brick": cache_data.get("last_brick"),
                "valid": age_hours <= self.max_age_hours
            }
        except:
            return {"exists": True, "valid": False, "error": "Parse error"}


# Singleton instance
_brick_cache = None

def get_brick_cache():
    """Get or create the global brick cache instance."""
    global _brick_cache
    if _brick_cache is None:
        _brick_cache = BrickCache()
    return _brick_cache
