import yaml
from pathlib import Path
from typing import Any, Dict

CONFIG_PATH = Path("/etc/goblin-speaks/config.yml")
CONFIG_VERSION = 3      # the newest config format this release reads; see config_migrations.py



class ConfigError(ValueError):
    """The config file exists but cannot be read as YAML settings."""


class Config:
    """Loads and manages application configuration from config.yml"""
    
    _instance = None
    _config: Dict[str, Any] = {}
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(Config, cls).__new__(cls)
            cls._instance._load_config()
        return cls._instance
    
    def _load_config(self):
        """Load configuration from config.yml if it exists"""
        config_path = CONFIG_PATH
        
        if config_path.exists():
            try:
                with open(config_path, 'r') as f:
                    self._config = yaml.safe_load(f) or {}
                print(f"Configuration loaded from {config_path}")
            except Exception as e:      # a typo must stop the machine, not quietly start it with nothing configured
                raise ConfigError(f"Could not read {config_path}: {e}") from e
            if not isinstance(self._config, dict):
                raise ConfigError(f"{config_path} must hold settings as name: value lines, "
                                  f"not {type(self._config).__name__}.")
            version = self._config.get('config_version', 0)
            if isinstance(version, bool) or not isinstance(version, int) or version < 0:
                raise ConfigError(f"{config_path}: config_version must be a whole number, not {version!r}.")
            if version > CONFIG_VERSION:
                raise ConfigError(f"{config_path} is for a newer Goblin Speaks (config_version {version}; this "
                                  f"one reads up to {CONFIG_VERSION}). Update with 'goblin-speaks update', or "
                                  "restore an older config.")
        else:
            print("No config file found. Using default values.")
            self._config = {}
        
        print("")
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get a configuration value with optional default"""
        keys = key.split('.')
        value = self._config
        
        try:
            for k in keys:
                value = value[k]
        except (KeyError, TypeError):
            return default
        return default if value is None else value      # a setting left blank counts as not set
    
    @staticmethod
    def reload():
        """Reload configuration from file"""
        Config._instance = None
        return Config()