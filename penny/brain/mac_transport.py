"""Fixed child process entrypoint for private Mac inference."""
from .transport import main

if __name__ == "__main__":
    raise SystemExit(main(mac=True))
