"""Constants for Local Health."""

DOMAIN = "local_health"
DATABASE = "local_health/health.db"
SIGNAL_UPDATED = f"{DOMAIN}_updated"

# Subentry holding one paired device
SUBENTRY_DEVICE = "device"

# Device subentry data
CONF_ADDRESS = "address"
CONF_MODEL = "model"
CONF_AUTH_KEY = "auth_key"
CONF_ENC_KEY = "enc_key"
CONF_PIN = "pin"
# [{"person_id": store person id, "device_user": user button or absent}]
CONF_PEOPLE = "people"
CONF_NOTIFY = "notify"
CONF_ALWAYS_ASK = "always_ask"
CONF_DEFAULT_PERSON = "default_person"
CONF_DISABLED = "disabled"
# Entry option: show the sidebar panel. Off, Local Health works like Braun Health BLE did.
CONF_PANEL = "panel"

EVENT_MEASUREMENT = f"{DOMAIN}_measurement"
EVENT_ATTRIBUTION = f"{DOMAIN}_attribution"
EVENT_IGNORED = f"{DOMAIN}_ignored"
EVENT_FAILED = f"{DOMAIN}_failed_reading"
