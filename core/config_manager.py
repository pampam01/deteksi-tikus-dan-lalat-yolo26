import yaml
from pathlib import Path

class ConfigManager:
    def __init__(self, config_path: str = "config.yaml"):
        self.config_path = Path(config_path)
        self.config = self.load_config()

    def load_config(self) -> dict:
        if not self.config_path.exists():
            return {}
        with open(self.config_path, "r") as f:
            try:
                return yaml.safe_load(f) or {}
            except yaml.YAMLError as e:
                print(f"Error loading config: {e}")
                return {}

    def save_config(self, new_config: dict):
        with open(self.config_path, "w") as f:
            yaml.safe_dump(new_config, f, sort_keys=False)
        self.config = new_config

    def get(self, section: str, key: str, default=None):
        return self.config.get(section, {}).get(key, default)

    def set(self, section: str, key: str, value):
        if section not in self.config:
            self.config[section] = {}
        self.config[section][key] = value

    def update(self):
        """Save current state to file."""
        self.save_config(self.config)
