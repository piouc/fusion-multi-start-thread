import math
import os
import traceback

import adsk.core
import adsk.fusion

from . import builder
from . import custom_feature
from . import geometry as G
from .params import (ThreadParams, LENGTH_PARAMS, ANGLE_PARAMS, FORM_PARAMS, LABELS,
                     PRESET_NAMES, PRESET_CUSTOM, load_defaults, save_defaults)

CREATE_CMD_ID = 'ytMultiStartThreadCreate'
WORKSPACE_ID = 'FusionSolidEnvironment'
PANEL_ID = 'SolidCreatePanel'
TITLE = 'Multi-Start Thread'
CM = 0.1

_app = None
_ui = None
_addin_dir = None
_handlers = []
_edit = {'feature': None, 'marker': -1, 'done': False, 'rolled': False}
_state = {'updating': False, 'preview': True}


def register(app, addin_dir):
    global _app, _ui, _addin_dir
    _app = app
    _ui = app.userInterface
    _addin_dir = addin_dir
    defs = _ui.commandDefinitions
    icon_dir = os.path.join(addin_dir, 'resources', 'command')

    _remove_ui()
    create_def = defs.addButtonDefinition(CREATE_CMD_ID, TITLE,
                                          'Creates a multi-start thread on the selected cylindrical face. '
                                          'An outer face gets an external thread cut into it; a hole gets the mating internal thread.',
                                          icon_dir)
    h = CreateCommandCreatedHandler()
    create_def.commandCreated.add(h)
    _handlers.append(h)

    edit_def = defs.addButtonDefinition(custom_feature.EDIT_CMD_ID, 'Edit Multi-Start Thread',
                                        'Edits the parameters of a multi-start thread', icon_dir)
    h = EditCommandCreatedHandler()
    edit_def.commandCreated.add(h)
    _handlers.append(h)

    panel = _ui.workspaces.itemById(WORKSPACE_ID).toolbarPanels.itemById(PANEL_ID)
    ctrl = panel.controls.addCommand(create_def)
    ctrl.isPromoted = False


def _remove_ui():
    if _ui is None:
        return
    panel = _ui.workspaces.itemById(WORKSPACE_ID).toolbarPanels.itemById(PANEL_ID)
    ctrl = panel.controls.itemById(CREATE_CMD_ID)
    if ctrl:
        ctrl.deleteMe()
    for cid in (CREATE_CMD_ID, custom_feature.EDIT_CMD_ID):
        d = _ui.commandDefinitions.itemById(cid)
        if d:
            d.deleteMe()


def unregister():
    try:
        _remove_ui()
    finally:
        _handlers.clear()


def _design():
    design = adsk.fusion.Design.cast(_app.activeProduct)
    if design is None:
        raise ValueError('Run this command in the Design workspace')
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError('Enable design history (parametric modeling) to use this command')
    return design


def build_inputs(inputs, params):
    if inputs.itemById('face') is not None:
        return
    sel = inputs.addSelectionInput('face', 'Cylindrical face',
                                   'Outer face: external thread (major diameter). Hole: mating internal thread')
    sel.addSelectionFilter('CylindricalFaces')
    sel.setSelectionLimits(1, 1)

    preset = inputs.addDropDownCommandInput('preset', LABELS['preset'], adsk.core.DropDownStyles.TextListDropDownStyle)
    for name in PRESET_NAMES:
        preset.listItems.add(name, name == params.preset)

    inputs.addIntegerSpinnerCommandInput('starts', LABELS['starts'], 1, 12, 1, int(params.starts))
    _add_length(inputs, 'pitch', params)
    _add_angle(inputs, 'thread_angle', params)
    _add_length(inputs, 'thread_depth', params)
    _add_length(inputs, 'crest_flat', params)
    _add_length(inputs, 'crest_chamfer', params)
    mode = inputs.addDropDownCommandInput('full_length', LABELS['full_length'], adsk.core.DropDownStyles.TextListDropDownStyle)
    mode.listItems.add('All', params.full_length)
    mode.listItems.add('Distance', not params.full_length)
    _add_length(inputs, 'length', params)
    inputs.itemById('length').isVisible = not params.full_length
    _add_length(inputs, 'start_offset', params)
    hand = inputs.addDropDownCommandInput('hand', 'Hand', adsk.core.DropDownStyles.TextListDropDownStyle)
    hand.listItems.add('Right-hand', not params.left_hand)
    hand.listItems.add('Left-hand', params.left_hand)

    g = inputs.addGroupCommandInput('runout_group', 'Run-out (PET bottle style thread ends)')
    g.isExpanded = True
    g.children.addBoolValueInput('runout_start', LABELS['runout_start'], True, '', params.runout_start)
    g.children.addBoolValueInput('runout_end', LABELS['runout_end'], True, '', params.runout_end)
    _add_angle(g.children, 'runout_angle', params)

    g = inputs.addGroupCommandInput('clearance_group', 'Clearance')
    g.isExpanded = True
    _add_length(g.children, 'radial_clearance', params)
    _add_length(g.children, 'axial_clearance', params)

    g = inputs.addGroupCommandInput('advanced_group', 'Advanced')
    g.isExpanded = False
    g.children.addBoolValueInput('flip_start', LABELS['flip_start'], True, '', params.flip_start)
    _add_length(g.children, 'overlap', params)
    g.children.addIntegerSpinnerCommandInput('segments_per_turn', LABELS['segments_per_turn'], 8, 90, 4, int(params.segments_per_turn))

    inputs.addBoolValueInput('preview', 'Preview', True, '', bool(_state['preview']))
    inputs.addTextBoxCommandInput('info', 'Info', '', 9, True)


def _add_length(inputs, name, params):
    inputs.addValueInput(name, LABELS[name], 'mm', adsk.core.ValueInput.createByReal(getattr(params, name) * CM))


def _add_angle(inputs, name, params):
    inputs.addValueInput(name, LABELS[name], 'deg', adsk.core.ValueInput.createByReal(math.radians(getattr(params, name))))


def _set_length(inputs, name, value_mm):
    adsk.core.ValueCommandInput.cast(inputs.itemById(name)).value = value_mm * CM


def _set_angle(inputs, name, value_deg):
    adsk.core.ValueCommandInput.cast(inputs.itemById(name)).value = math.radians(value_deg)


def _select_preset(inputs, name):
    dd = adsk.core.DropDownCommandInput.cast(inputs.itemById('preset'))
    for item in dd.listItems:
        if item.name == name:
            item.isSelected = True
            return


def _is_full_length(inputs):
    mode = adsk.core.DropDownCommandInput.cast(inputs.itemById('full_length'))
    return mode.selectedItem is None or mode.selectedItem.index == 0


def read_inputs(inputs):
    d = {}
    for name in LENGTH_PARAMS:
        d[name] = adsk.core.ValueCommandInput.cast(inputs.itemById(name)).value / CM
    for name in ANGLE_PARAMS:
        d[name] = math.degrees(adsk.core.ValueCommandInput.cast(inputs.itemById(name)).value)
    d['starts'] = adsk.core.IntegerSpinnerCommandInput.cast(inputs.itemById('starts')).value
    d['segments_per_turn'] = adsk.core.IntegerSpinnerCommandInput.cast(inputs.itemById('segments_per_turn')).value
    for name in ('runout_start', 'runout_end', 'flip_start'):
        d[name] = adsk.core.BoolValueCommandInput.cast(inputs.itemById(name)).value
    d['full_length'] = _is_full_length(inputs)
    hand = adsk.core.DropDownCommandInput.cast(inputs.itemById('hand'))
    d['left_hand'] = hand.selectedItem is not None and hand.selectedItem.index == 1
    preset = adsk.core.DropDownCommandInput.cast(inputs.itemById('preset'))
    d['preset'] = preset.selectedItem.name if preset.selectedItem is not None else PRESET_CUSTOM
    return ThreadParams(**d)


def selected_face(inputs):
    sel = adsk.core.SelectionCommandInput.cast(inputs.itemById('face'))
    if sel.selectionCount < 1:
        return None
    return adsk.fusion.BRepFace.cast(sel.selection(0).entity)


def _face_info(inputs):
    face = selected_face(inputs)
    if face is None:
        return None
    try:
        return builder.read_face(face)
    except Exception:
        return None


def _sync_length(inputs):
    full = _is_full_length(inputs)
    length = adsk.core.ValueCommandInput.cast(inputs.itemById('length'))
    length.isVisible = not full
    info = _face_info(inputs)
    if full and info is not None:
        offset = adsk.core.ValueCommandInput.cast(inputs.itemById('start_offset')).value / CM
        if info.length - 2.0 * offset > 0:
            length.value = (info.length - 2.0 * offset) * CM


def refresh_info(inputs):
    info_box = adsk.core.TextBoxCommandInput.cast(inputs.itemById('info'))
    info = _face_info(inputs)
    params = G.effective(read_inputs(inputs), info)
    errors = G.validate(params, info)
    lines = []
    if info is None:
        lines.append('Select a cylindrical face')
    else:
        d = G.derive(params, info)
        kind = 'External thread (face cut down to the root, crest at face − clearance)' if d.is_external else 'Internal thread (ridges added, root at the hole surface)'
        lines.append('<b>%s</b>' % kind)
        lines.append('Face: diameter %.3f mm, length %.2f mm' % (info.radius * 2, info.length))
        lines.append('Major / pitch / minor diameter: %.3f / %.3f / %.3f mm' % (d.major_dia, d.pitch_dia, d.minor_dia))
        lines.append('Lead %.3f mm (%d × %.3f), lead angle %.2f°, sweep %.0f°' % (d.lead, params.starts, params.pitch, d.lead_angle, d.sweep_deg))
        lines.append('Crest flat %.3f mm, root flat %.3f mm' % (d.crest_flat, d.root_flat))
        mate = 'internal' if d.is_external else 'external'
        lines.append('Mating %s thread: major %.3f mm, minor %.3f mm' % (mate, d.mate_major_dia, d.mate_minor_dia))
    for e in errors:
        lines.append('<span style="color:#d33">%s</span>' % e)
    info_box.formattedText = '<br>'.join(lines)
    return errors, info


class CreateCommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        try:
            _design()
            cmd = adsk.core.CommandCreatedEventArgs.cast(args).command
            cmd.isRepeatable = True
            params = load_defaults(_addin_dir)
            build_inputs(cmd.commandInputs, params)
            _connect(cmd, is_edit=False)
        except ValueError as e:
            _ui.messageBox(str(e), TITLE)
        except Exception:
            _ui.messageBox('%s:\n%s' % (TITLE, traceback.format_exc()))


class EditCommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        try:
            _design()
            cmd = adsk.core.CommandCreatedEventArgs.cast(args).command
            cf = None
            if _ui.activeSelections.count > 0:
                cf = adsk.fusion.CustomFeature.cast(_ui.activeSelections.item(0).entity)
            if cf is None:
                raise ValueError('Select the multi-start thread feature to edit')
            _edit['feature'] = cf
            _edit['done'] = False
            _edit['rolled'] = False
            build_inputs(cmd.commandInputs, custom_feature.read_params(cf))
            _connect(cmd, is_edit=True)
        except ValueError as e:
            _ui.messageBox(str(e), TITLE)
        except Exception:
            _ui.messageBox('%s:\n%s' % (TITLE, traceback.format_exc()))


def _connect(cmd, is_edit):
    for event, handler in ((cmd.inputChanged, InputChangedHandler()),
                           (cmd.validateInputs, ValidateInputsHandler()),
                           (cmd.execute, EditExecuteHandler() if is_edit else CreateExecuteHandler()),
                           (cmd.executePreview, PreviewHandler()),
                           (cmd.destroy, DestroyHandler())):
        event.add(handler)
        _handlers.append(handler)
    if is_edit:
        h = EditActivateHandler()
        cmd.activate.add(h)
        _handlers.append(h)


class InputChangedHandler(adsk.core.InputChangedEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        if _state['updating']:
            return
        _state['updating'] = True
        try:
            ea = adsk.core.InputChangedEventArgs.cast(args)
            inputs = ea.inputs
            changed = ea.input.id
            if changed in ('face', 'start_offset', 'full_length'):
                _sync_length(inputs)
            if changed in ('preset', 'pitch'):
                params = read_inputs(inputs)
                if params.preset != PRESET_CUSTOM:
                    applied = params.apply_preset()
                    _set_angle(inputs, 'thread_angle', applied.thread_angle)
                    _set_length(inputs, 'thread_depth', applied.thread_depth)
                    _set_length(inputs, 'crest_flat', applied.crest_flat)
            elif changed in FORM_PARAMS:
                _select_preset(inputs, PRESET_CUSTOM)
            if changed == 'preview':
                _state['preview'] = adsk.core.BoolValueCommandInput.cast(ea.input).value
            else:
                refresh_info(inputs)
        except Exception:
            _app.log('MultiStartThread inputChanged:\n' + traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel)
        finally:
            _state['updating'] = False


class ValidateInputsHandler(adsk.core.ValidateInputsEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        ea = adsk.core.ValidateInputsEventArgs.cast(args)
        try:
            inputs = ea.inputs
            if selected_face(inputs) is None:
                ea.areInputsValid = False
                return
            info = _face_info(inputs)
            ea.areInputsValid = info is not None and not G.validate(G.effective(read_inputs(inputs), info), info)
        except Exception:
            ea.areInputsValid = False


def _feature_name(params, is_external):
    kind = 'external' if is_external else 'internal'
    return 'Thread %d-start P%g %s' % (params.starts, params.pitch, kind)


class CreateExecuteHandler(adsk.core.CommandEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        ea = adsk.core.CommandEventArgs.cast(args)
        try:
            inputs = ea.command.commandInputs
            face = builder.native_face(selected_face(inputs))
            params = read_inputs(inputs)
            built = builder.create(face, params)
            cf = custom_feature.create_feature(built, params)
            cf.name = _feature_name(params, built.info.is_external)
            save_defaults(_addin_dir, params)
        except ValueError as e:
            ea.executeFailed = True
            ea.executeFailedMessage = str(e)
        except Exception:
            ea.executeFailed = True
            ea.executeFailedMessage = 'Creating the thread failed:\n' + traceback.format_exc()


class PreviewHandler(adsk.core.CommandEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        ea = adsk.core.CommandEventArgs.cast(args)
        try:
            if not _state['preview']:
                return
            inputs = ea.command.commandInputs
            face = selected_face(inputs)
            if face is None:
                return
            builder.show_preview(face, read_inputs(inputs))
            ea.isValidResult = False
        except Exception:
            _app.log('MultiStartThread preview:\n' + traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel)


class EditActivateHandler(adsk.core.CommandEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        command = adsk.core.CommandEventArgs.cast(args).command
        inputs = command.commandInputs
        try:
            cf = _edit['feature']
            if not _edit['rolled']:
                design = _design()
                _edit['marker'] = design.timeline.markerPosition
                cf.timelineObject.rollTo(True)
                command.beginStep()
                _edit['rolled'] = True
            sel = adsk.core.SelectionCommandInput.cast(inputs.itemById('face'))
            face = custom_feature.dependency_face(cf)
            if face is not None and sel.selectionCount == 0:
                _state['updating'] = True
                try:
                    sel.addSelection(face)
                    _sync_length(inputs)
                finally:
                    _state['updating'] = False
            refresh_info(inputs)
        except Exception:
            message = traceback.format_exc()
            _app.log('MultiStartThread activate:\n' + message, adsk.core.LogLevels.ErrorLogLevel)
            box = adsk.core.TextBoxCommandInput.cast(inputs.itemById('info'))
            if box is not None:
                box.text = 'Could not prepare the edit:\n' + message


class EditExecuteHandler(adsk.core.CommandEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        ea = adsk.core.CommandEventArgs.cast(args)
        try:
            cf = _edit['feature']
            inputs = ea.command.commandInputs
            params = read_inputs(inputs)
            face = builder.native_face(selected_face(inputs))
            info = builder.read_face(face)
            old_face = custom_feature.dependency_face(cf)
            same_body = old_face is not None and old_face.body == face.body
            if same_body and info.is_external == custom_feature.is_external(cf):
                recomputes = custom_feature.set_face(cf, face)
                recomputes = custom_feature.write_params(cf, params) or recomputes
                if not recomputes:
                    builder.update(cf, face, params)
                cf.name = _feature_name(params, info.is_external)
            else:
                design = _design()
                index = cf.timelineObject.index
                cf.deleteMe()
                design.timeline.markerPosition = index
                built = builder.create(face, params)
                cf = custom_feature.create_feature(built, params)
                cf.name = _feature_name(params, built.info.is_external)
                _edit['feature'] = cf
            save_defaults(_addin_dir, params)
            _edit['done'] = True
            _restore_marker()
        except ValueError as e:
            ea.executeFailed = True
            ea.executeFailedMessage = str(e)
        except Exception:
            ea.executeFailed = True
            ea.executeFailedMessage = 'Editing the thread failed:\n' + traceback.format_exc()


def _restore_marker():
    cf = _edit['feature']
    marker = _edit['marker']
    if cf is None or marker < 0:
        return
    try:
        design = adsk.fusion.Design.cast(_app.activeProduct)
        if marker >= design.timeline.count:
            design.timeline.moveToEnd()
        else:
            design.timeline.markerPosition = marker
    except Exception:
        _app.log('MultiStartThread restore marker:\n' + traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel)
    _edit['marker'] = -1


class DestroyHandler(adsk.core.CommandEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        try:
            if _edit['feature'] is not None and not _edit['done']:
                _restore_marker()
            _edit['feature'] = None
            _edit['done'] = False
        except Exception:
            _app.log('MultiStartThread destroy:\n' + traceback.format_exc(), adsk.core.LogLevels.ErrorLogLevel)
