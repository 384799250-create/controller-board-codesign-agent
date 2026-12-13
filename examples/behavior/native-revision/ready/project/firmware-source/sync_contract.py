"""Run the shared interface checker from the repository or portable Skill runtime."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from codesign_agent.logic_firmware import sync_logic


if __name__ == "__main__":
    sys.exit(sync_logic(HERE, model="ESP32-S3-WROOM-1-N8R8", reference="logic4_reference", flash_mb=8))
