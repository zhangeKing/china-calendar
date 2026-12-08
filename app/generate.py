from pathlib import Path
from .calendar_builder import build

if __name__ == '__main__':
    build(Path('public'))
