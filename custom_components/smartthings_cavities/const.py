"""Constants for SmartThings Extra Cavities."""

from datetime import timedelta

DOMAIN = "smartthings_cavities"
# Only used to link our devices to the appliance device that the built-in
# SmartThings integration created, through the public device registry.
SMARTTHINGS_DOMAIN = "smartthings"
MAIN = "main"

SMARTTHINGS_API_URL = "https://api.smartthings.com"
SMARTTHINGS_AUTH_URL = "https://auth-global.api.smartthings.com"
PAT_TOKEN_URL = "https://account.smartthings.com/tokens"
MANAGE_PLANS_URL = (
    "https://developer.smartthings.com/console/service-integrations/manage-plans"
)

# Read-only: this integration never sends commands.
SCOPES = ["r:devices:*", "r:locations:*", "sse"]

APP_NAME_PREFIX = "ha-cavities."
APP_DISPLAY_NAME = "Home Assistant Extra Cavities"

CONF_APP_ID = "app_id"
CONF_LOCATION_ID = "location_id"
CONF_PAT_TOKEN = "pat_token"
CONF_SUBSCRIPTION_ID = "subscription_id"

# The event stream makes no API calls, so nothing else would refresh the token.
TOKEN_CHECK_INTERVAL = timedelta(minutes=30)
