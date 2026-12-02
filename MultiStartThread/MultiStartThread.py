import importlib
import os
import traceback

import adsk.core
import adsk.fusion

from .lib import geometry
from .lib import params
from .lib import builder
from .lib import custom_feature
from .lib import command

ADDIN_DIR = os.path.dirname(os.path.abspath(__file__))


def _reload():
    for m in (geometry, params, builder, custom_feature, command):
        importlib.reload(m)


def run(context):
    app = adsk.core.Application.get()
    try:
        _reload()
        command.register(app, ADDIN_DIR)
        custom_feature.register(app, ADDIN_DIR)
    except Exception:
        app.userInterface.messageBox('MultiStartThread failed to start:\n' + traceback.format_exc())


def stop(context):
    app = adsk.core.Application.get()
    try:
        command.unregister()
        custom_feature.unregister()
    except Exception:
        app.log('MultiStartThread stop:\n' + traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel)
