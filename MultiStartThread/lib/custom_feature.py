import math
import os
import traceback

import adsk.core
import adsk.fusion

from . import builder
from .params import (ThreadParams, LENGTH_PARAMS, ANGLE_PARAMS, INT_PARAMS, BOOL_PARAMS,
                     STRING_PARAMS, LABELS)

FEATURE_ID = 'ytMultiStartThreadSolid'
EDIT_CMD_ID = 'ytMultiStartThreadEdit'
DEP_FACE = 'face'
NV_EXTERNAL = 'isExternal'
CM = 0.1

_definition = None
_handlers = []


def register(app, addin_dir):
    global _definition
    icon_dir = os.path.join(addin_dir, 'resources', 'feature')
    _definition = adsk.fusion.CustomFeatureDefinition.create(FEATURE_ID, 'Multi-Start Thread', icon_dir)
    if _definition is None:
        raise RuntimeError('Could not create custom feature definition %s (restart Fusion)' % FEATURE_ID)
    _definition.editCommandId = EDIT_CMD_ID
    handler = ComputeHandler(app)
    _definition.customFeatureCompute.add(handler)
    _handlers.append(handler)


def unregister():
    _handlers.clear()


class ComputeHandler(adsk.fusion.CustomFeatureEventHandler):
    def __init__(self, app):
        super().__init__()
        self.app = app

    def notify(self, args):
        try:
            cf = adsk.fusion.CustomFeatureEventArgs.cast(args).customFeature
            face = dependency_face(cf)
            if face is None:
                return
            builder.update(cf, face, read_params(cf))
        except Exception:
            self.app.log('MultiStartThread compute:\n' + traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel)


def definition():
    return _definition


def _length_expr(v):
    return '%.6g mm' % v


def _angle_expr(v):
    return '%.6g deg' % v


def create_feature(built, params):
    comp = built.combine.parentComponent
    design = adsk.fusion.Design.cast(comp.parentDesign)
    cfs = comp.features.customFeatures
    cf_in = cfs.createInput(_definition)
    for name in LENGTH_PARAMS:
        cf_in.addCustomParameter(name, LABELS[name], adsk.core.ValueInput.createByString(_length_expr(getattr(params, name))), 'mm', True)
    for name in ANGLE_PARAMS:
        cf_in.addCustomParameter(name, LABELS[name], adsk.core.ValueInput.createByString(_angle_expr(getattr(params, name))), 'deg', True)
    for name in INT_PARAMS:
        cf_in.addCustomParameter(name, LABELS[name], adsk.core.ValueInput.createByReal(float(getattr(params, name))), '', True)
    cf_in.setStartAndEndFeatures(built.base, built.combine)
    found = design.findEntityByToken(built.face_token)
    face = adsk.fusion.BRepFace.cast(found[0]) if found else None
    survives = face is not None and face.isValid
    if survives:
        cf_in.addDependency(DEP_FACE, face)
    cf = cfs.add(cf_in)
    write_named_values(cf, params, built.info.is_external)
    if survives:
        return cf
    timeline = design.timeline
    marker = timeline.markerPosition
    cf.timelineObject.rollTo(True)
    try:
        found = design.findEntityByToken(built.face_token)
        face = adsk.fusion.BRepFace.cast(found[0]) if found else None
        if face is None:
            raise RuntimeError('The thread face could not be found again')
        cf.dependencies.add(DEP_FACE, face)
    finally:
        if marker >= timeline.count:
            timeline.moveToEnd()
        else:
            timeline.markerPosition = marker
    return cf


def write_named_values(cf, params, is_external=None):
    nv = cf.customNamedValues
    for name in BOOL_PARAMS:
        nv.addOrSetValue(name, '1' if getattr(params, name) else '0')
    for name in STRING_PARAMS:
        nv.addOrSetValue(name, str(getattr(params, name)))
    if is_external is not None:
        nv.addOrSetValue(NV_EXTERNAL, '1' if is_external else '0')


def write_params(cf, params):
    current = read_params(cf)
    ps = cf.parameters
    changed = False
    for name in LENGTH_PARAMS:
        if abs(getattr(current, name) - getattr(params, name)) > 1e-9:
            ps.itemById(name).expression = _length_expr(getattr(params, name))
            changed = True
    for name in ANGLE_PARAMS:
        if abs(getattr(current, name) - getattr(params, name)) > 1e-9:
            ps.itemById(name).expression = _angle_expr(getattr(params, name))
            changed = True
    for name in INT_PARAMS:
        if getattr(current, name) != getattr(params, name):
            ps.itemById(name).expression = str(int(getattr(params, name)))
            changed = True
    write_named_values(cf, params)
    return changed


def read_params(cf):
    defaults = ThreadParams()
    d = {}
    ps = cf.parameters
    for name in LENGTH_PARAMS:
        p = ps.itemById(name)
        d[name] = p.value / CM if p else getattr(defaults, name)
    for name in ANGLE_PARAMS:
        p = ps.itemById(name)
        d[name] = math.degrees(p.value) if p else getattr(defaults, name)
    for name in INT_PARAMS:
        p = ps.itemById(name)
        d[name] = int(round(p.value)) if p else getattr(defaults, name)
    nv = cf.customNamedValues
    for name in BOOL_PARAMS:
        d[name] = nv.value(name) == '1' if nv.isExistingValue(name) else getattr(defaults, name)
    for name in STRING_PARAMS:
        d[name] = nv.value(name) if nv.isExistingValue(name) else getattr(defaults, name)
    return ThreadParams.from_dict(d)


def is_external(cf):
    nv = cf.customNamedValues
    return nv.isExistingValue(NV_EXTERNAL) and nv.value(NV_EXTERNAL) == '1'


def set_face(cf, face):
    dep = cf.dependencies.itemById(DEP_FACE)
    if dep is None:
        cf.dependencies.add(DEP_FACE, face)
        return True
    if dep.entity != face:
        dep.entity = face
        return True
    return False


def dependency_face(cf):
    dep = cf.dependencies.itemById(DEP_FACE)
    if dep is None:
        return None
    return adsk.fusion.BRepFace.cast(dep.entity)
