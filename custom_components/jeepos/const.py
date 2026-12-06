"""JeepOS Home Assistant integration constants."""

DOMAIN = "jeepos"

CONF_DEVICE = "device"
CONF_SOURCE = "source"

DEFAULT_DEVICE = "wrangler"
DEFAULT_SOURCE = "obd"

SUPPORTED_SOURCES = (
    "obd",
    "simulator",
)

MAX_QUEUE_SIZE = 16

MIN_FREE_BYTES = 512 * 1024 * 1024
