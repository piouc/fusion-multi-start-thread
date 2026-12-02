import json
import os
from dataclasses import dataclass, asdict, fields

PRESET_CUSTOM = 'Custom'

PRESETS = {
    'ISO metric 60°': (60.0, 0.5413, 0.125),
    'Trapezoidal 30° (DIN 103)': (30.0, 0.5, 0.366),
    'ACME 29°': (29.0, 0.5, 0.3707),
    'FDM 70° (3D print)': (70.0, 1.0 / 3.0, 0.2),
}

PRESET_NAMES = [PRESET_CUSTOM] + list(PRESETS.keys())


@dataclass
class ThreadParams:
    preset: str = 'FDM 70° (3D print)'
    starts: int = 4
    pitch: float = 3.0
    thread_angle: float = 70.0
    thread_depth: float = 1.0
    crest_flat: float = 0.6
    crest_chamfer: float = 0.0
    length: float = 10.0
    full_length: bool = True
    start_offset: float = 1.0
    flip_start: bool = False
    left_hand: bool = False
    runout_start: bool = True
    runout_end: bool = True
    runout_angle: float = 25.0
    radial_clearance: float = 0.3
    axial_clearance: float = 0.2
    overlap: float = 0.2
    segments_per_turn: int = 12

    def copy(self, **changes):
        d = asdict(self)
        d.update(changes)
        return ThreadParams(**d)

    def to_dict(self):
        return asdict(self)

    def apply_preset(self):
        if self.preset not in PRESETS:
            return self
        angle, depth_ratio, crest_ratio = PRESETS[self.preset]
        return self.copy(thread_angle=angle,
                         thread_depth=self.pitch * depth_ratio,
                         crest_flat=self.pitch * crest_ratio)

    @staticmethod
    def from_dict(d):
        names = {f.name: f for f in fields(ThreadParams)}
        kwargs = {}
        for k, v in d.items():
            if k in names:
                t = names[k].type
                kwargs[k] = t(v) if t in (int, float, bool, str) else v
        if kwargs.get('preset') not in PRESET_NAMES:
            kwargs.pop('preset', None)
        return ThreadParams(**kwargs)


LENGTH_PARAMS = ('pitch', 'thread_depth', 'crest_flat', 'crest_chamfer', 'length', 'start_offset',
                 'radial_clearance', 'axial_clearance', 'overlap')
ANGLE_PARAMS = ('thread_angle', 'runout_angle')
INT_PARAMS = ('starts', 'segments_per_turn')
BOOL_PARAMS = ('flip_start', 'left_hand', 'runout_start', 'runout_end', 'full_length')
STRING_PARAMS = ('preset',)
FORM_PARAMS = ('thread_angle', 'thread_depth', 'crest_flat')

LABELS = {
    'preset': 'Thread form',
    'starts': 'Number of starts',
    'pitch': 'Pitch',
    'thread_angle': 'Thread angle',
    'thread_depth': 'Thread depth',
    'crest_flat': 'Crest flat width',
    'crest_chamfer': 'Crest chamfer',
    'length': 'Distance',
    'full_length': 'Length',
    'start_offset': 'Start offset',
    'flip_start': 'Start from opposite end',
    'left_hand': 'Left-hand thread',
    'runout_start': 'Run-out at start',
    'runout_end': 'Run-out at end',
    'runout_angle': 'Run-out angle',
    'radial_clearance': 'Radial clearance (external)',
    'axial_clearance': 'Axial clearance (internal)',
    'overlap': 'Root overlap',
    'segments_per_turn': 'Segments per turn',
}


def unit_of(name):
    if name in LENGTH_PARAMS:
        return 'mm'
    if name in ANGLE_PARAMS:
        return 'deg'
    return ''


def settings_path(addin_dir):
    return os.path.join(addin_dir, 'settings.json')


def load_defaults(addin_dir):
    path = settings_path(addin_dir)
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return ThreadParams.from_dict(json.load(f))
    except Exception:
        return ThreadParams()


def save_defaults(addin_dir, params):
    try:
        with open(settings_path(addin_dir), 'w', encoding='utf-8') as f:
            json.dump(params.to_dict(), f, indent=2, ensure_ascii=False)
    except Exception:
        pass
