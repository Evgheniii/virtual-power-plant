"""FlexMeasures plugin for a virtual power plant of electric boilers in Moldova and Romania.

Load it by listing ``flexmeasures_vpp`` in FLEXMEASURES_PLUGINS. It adds a ``flexmeasures vpp``
command group (see ``cli.py``); it serves no pages yet.
"""

from flask import Blueprint

__version__ = "0.1.0"

__settings__ = {
    "VPP_MQTT_HOST": {
        "description": "Host of the MQTT broker that zigbee2mqtt and the tank sensors publish to.",
        "level": "warning",
    },
    "VPP_MQTT_PORT": {"description": "Port of the MQTT broker.", "default": 1883, "level": "debug"},
    "VPP_MQTT_USER": {"description": "MQTT user name, if the broker needs one.", "level": "debug"},
    "VPP_MQTT_PASSWORD": {"description": "MQTT password, if the broker needs one.", "level": "debug"},
}

vpp_bp = Blueprint("flexmeasures_vpp", __name__, cli_group="vpp")

from flexmeasures_vpp import cli  # noqa: E402,F401  (registers the commands on vpp_bp)
