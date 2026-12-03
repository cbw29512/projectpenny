"""Reuse the certified bounded child transport; no personal context on Mac."""
import logging
from .local import LocalBrain

logger = logging.getLogger(__name__)


class MacBrain(LocalBrain):
    _transport_module = "penny.brain.mac_transport"

    def generate_with_preferences(self, prompt, timeout, preferences):
        logger.warning("Mac route refused personal context")
        raise PermissionError("personal context is local only")
