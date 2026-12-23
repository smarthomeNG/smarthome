"""Test-only plugin that defines logic parameters, see tests/test_plugin_logic_parameters.py."""

from lib.model.smartplugin import SmartPlugin


class LogicParameterPlugin(SmartPlugin):
    PLUGIN_VERSION = '1.0.0'

    def __init__(self, sh, *args, **kwargs):
        super().__init__()
