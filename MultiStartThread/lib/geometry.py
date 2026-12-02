import math
from dataclasses import dataclass

SINK_MARGIN = 0.1
RUNOUT_SEGMENTS = 6


@dataclass
class FaceInfo:
    radius: float
    axis_point: tuple
    axis_dir: tuple
    radial_ref: tuple
    z_min: float
    z_max: float
    is_external: bool

    @property
    def length(self):
        return self.z_max - self.z_min


@dataclass
class Derived:
    is_external: bool
    lead: float
    sweep_deg: float
    turns: float
    major_dia: float
    pitch_dia: float
    minor_dia: float
    lead_angle: float
    crest_flat: float
    root_flat: float
    ridge_crest_width: float
    ridge_base_width: float
    base_radius: float
    mate_major_dia: float
    mate_minor_dia: float
    sink: float


@dataclass
class Frame:
    origin: tuple
    x: tuple
    y: tuple
    z: tuple


@dataclass
class Ridge:
    knots: list
    curves: list
    start_section: list
    end_section: list


def _v(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _s(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def normalize(a):
    n = math.sqrt(dot(a, a))
    if n == 0:
        raise ValueError('zero vector')
    return _s(a, 1.0 / n)


def half_tan(params):
    return math.tan(math.radians(params.thread_angle / 2.0))


def root_flat(params):
    return params.pitch - params.crest_flat - 2.0 * params.thread_depth * half_tan(params)


def ridge_widths(params, is_external):
    p = params
    if is_external:
        return p.crest_flat, p.pitch - root_flat(p)
    shrink = 2.0 * p.axial_clearance
    return root_flat(p) - shrink, p.pitch - p.crest_flat - shrink


def pitch_depth(params):
    t = half_tan(params)
    if t <= 0:
        return params.thread_depth / 2.0
    d = (params.pitch / 2.0 - params.crest_flat) / (2.0 * t)
    return min(max(d, 0.0), params.thread_depth)


def sink_depth(params):
    return params.thread_depth + SINK_MARGIN


def effective(params, face):
    if face is None or not params.full_length:
        return params
    return params.copy(length=face.length - 2.0 * params.start_offset)


def derive(params, face):
    p = params
    is_ext = face.is_external
    lead = p.pitch * p.starts
    turns = p.length / lead if lead > 0 else 0.0
    if is_ext:
        major = 2.0 * (face.radius - p.radial_clearance)
        minor = major - 2.0 * p.thread_depth
        pitch_dia = major - 2.0 * pitch_depth(p)
        base_radius = minor / 2.0
        mate_major = 2.0 * face.radius
    else:
        major = 2.0 * face.radius
        minor = major - 2.0 * p.thread_depth
        pitch_dia = major - 2.0 * p.radial_clearance - 2.0 * pitch_depth(p)
        base_radius = face.radius
        mate_major = major - 2.0 * p.radial_clearance
    lead_angle = math.degrees(math.atan2(lead, math.pi * pitch_dia)) if pitch_dia > 0 else 0.0
    crest_w, base_w = ridge_widths(p, is_ext)
    return Derived(
        is_external=is_ext,
        lead=lead,
        sweep_deg=360.0 * turns,
        turns=turns,
        major_dia=major,
        pitch_dia=pitch_dia,
        minor_dia=minor,
        lead_angle=lead_angle,
        crest_flat=p.crest_flat,
        root_flat=root_flat(p),
        ridge_crest_width=crest_w,
        ridge_base_width=base_w,
        base_radius=base_radius,
        mate_major_dia=mate_major,
        mate_minor_dia=mate_major - 2.0 * p.thread_depth,
        sink=sink_depth(p),
    )


def validate(params, face=None):
    errors = []
    p = params
    if p.starts < 1:
        errors.append('Number of starts must be at least 1')
    if p.pitch <= 0:
        errors.append('Pitch must be positive')
    if p.thread_depth <= 0:
        errors.append('Thread depth must be positive')
    if not 0 < p.thread_angle < 180:
        errors.append('Thread angle must be between 0° and 180°')
    if p.crest_flat < 0:
        errors.append('Crest flat width must be 0 or more')
    if p.length <= 0:
        errors.append('Thread length must be positive (the face is too short for the start offset)' if p.full_length else 'Thread length must be positive')
    if p.start_offset < 0:
        errors.append('Start offset must be 0 or more')
    if p.overlap < 0:
        errors.append('Root overlap must be 0 or more')
    if p.radial_clearance < 0 or p.axial_clearance < 0:
        errors.append('Clearances must be 0 or more')
    if p.crest_chamfer < 0:
        errors.append('Crest chamfer must be 0 or more')
    if p.segments_per_turn < 8:
        errors.append('Segments per turn must be at least 8')
    if (p.runout_start or p.runout_end) and p.runout_angle <= 0:
        errors.append('Run-out angle must be positive')
    if errors:
        return errors
    is_ext = True if face is None else face.is_external
    root = root_flat(p)
    if root < 0:
        errors.append('Root flat width is negative (%.3f mm): reduce thread depth, thread angle or crest flat width, or increase pitch' % root)
    crest_w, base_w = ridge_widths(p, is_ext)
    if crest_w <= 0:
        if is_ext:
            errors.append('Crest flat width must be positive')
        else:
            errors.append('Axial clearance is too large: internal thread crest width would be %.3f mm' % crest_w)
    elif p.crest_chamfer > 0 and 2.0 * p.crest_chamfer >= crest_w:
        errors.append('Crest chamfer must be less than half the thread crest width (%.3f mm)' % crest_w)
    if p.crest_chamfer >= p.thread_depth:
        errors.append('Crest chamfer must be less than the thread depth')
    sweep = 360.0 * p.length / (p.pitch * p.starts)
    fade_total = p.runout_angle * (int(p.runout_start) + int(p.runout_end))
    if fade_total >= sweep:
        errors.append('Total run-out angle (%.0f°) must be less than the sweep angle (%.0f°): lengthen the thread or reduce the run-out angle' % (fade_total, sweep))
    if face is not None:
        if p.start_offset + p.length > face.length + 1e-6:
            errors.append('Start offset + thread length (%.2f mm) exceeds the face length (%.2f mm)' % (p.start_offset + p.length, face.length))
        need = p.thread_depth + p.overlap + sink_depth(p) + (p.radial_clearance if is_ext else 0.0)
        if need >= face.radius:
            errors.append('Thread depth is too large for the face radius')
    return errors


def ridge_profile(params, is_external):
    p = params
    t = half_tan(p)
    h = p.thread_depth
    o = p.overlap
    c = p.crest_chamfer
    crest_w, base_w = ridge_widths(p, is_external)
    hw_base = base_w / 2.0 + o * t
    pts = [(-hw_base, -o), (hw_base, -o)]
    if c > 0:
        hw_flank = crest_w / 2.0 + c * t
        hw_crest = crest_w / 2.0 - c
        pts += [(hw_flank, h - c), (hw_crest, h), (-hw_crest, h), (-hw_flank, h - c)]
    else:
        pts += [(crest_w / 2.0, h), (-crest_w / 2.0, h)]
    return pts


def _edge_distance(deg, params, sweep_deg):
    e = float('inf')
    sign = 0.0
    if params.runout_start and deg < e:
        e = deg
        sign = 1.0
    if params.runout_end and sweep_deg - deg < e:
        e = sweep_deg - deg
        sign = -1.0
    return e, sign


def fade(deg, params, sweep_deg):
    e, _ = _edge_distance(deg, params, sweep_deg)
    f = params.runout_angle
    if e >= f:
        return 0.0
    return sink_depth(params) * 0.5 * (1.0 + math.cos(math.pi * e / f))


def fade_slope(deg, params, sweep_deg):
    e, sign = _edge_distance(deg, params, sweep_deg)
    f = params.runout_angle
    if e >= f or e <= 0:
        return 0.0
    per_deg = -sink_depth(params) * 0.5 * math.sin(math.pi * e / f) * math.pi / f
    return sign * per_deg * 180.0 / math.pi


def breakpoints(params, sweep_deg):
    step = 360.0 / max(8, params.segments_per_turn)
    f = params.runout_angle
    marks = [0.0]
    if params.runout_start:
        marks.append(f)
    if params.runout_end:
        marks.append(sweep_deg - f)
    marks.append(sweep_deg)
    out = [0.0]
    for i in range(len(marks) - 1):
        a, b = marks[i], marks[i + 1]
        span = b - a
        if span <= 1e-9:
            continue
        is_runout = (i == 0 and params.runout_start) or (i == len(marks) - 2 and params.runout_end)
        n = max(1, int(math.ceil(span / step - 1e-9)))
        if is_runout:
            n = max(n, RUNOUT_SEGMENTS)
        for k in range(1, n + 1):
            out.append(a + span * k / n)
    return out


def canonical_axis(axis):
    a = normalize(axis)
    k = max(range(3), key=lambda i: abs(a[i]))
    if a[k] < 0:
        return _s(a, -1.0)
    return a


def canonical_radial(axis):
    a = normalize(axis)
    best = None
    for ref in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)):
        r = _v(ref, _s(a, -dot(ref, a)))
        n = math.sqrt(dot(r, r))
        if n > 0.5:
            best = _s(r, 1.0 / n)
            break
    return best


def frame_from_face(face, params):
    axis = normalize(face.axis_dir)
    x = normalize(face.radial_ref)
    x = normalize(_v(x, _s(axis, -dot(x, axis))))
    if params.flip_start:
        z = _s(axis, -1.0)
        s = face.z_max - params.start_offset
    else:
        z = axis
        s = face.z_min + params.start_offset
    y = cross(z, x)
    origin = _v(face.axis_point, _s(axis, s))
    return Frame(origin=origin, x=x, y=y, z=z)


def phase_angle(params, is_external):
    if is_external:
        return math.pi / params.starts
    return 0.0


def build_ridge(params, face):
    d = derive(params, face)
    frame = frame_from_face(face, params)
    profile = ridge_profile(params, face.is_external)
    side = 1.0 if face.is_external else -1.0
    hand = -1.0 if params.left_hand else 1.0
    phase = phase_angle(params, face.is_external)
    climb = d.lead / (2.0 * math.pi)
    marks = breakpoints(params, d.sweep_deg)
    stations = []
    for deg in marks:
        w = math.radians(deg)
        theta = phase + hand * w
        e_r = _v(_s(frame.x, math.cos(theta)), _s(frame.y, math.sin(theta)))
        e_t = _v(_s(frame.x, -math.sin(theta)), _s(frame.y, math.cos(theta)))
        stations.append((w, e_r, e_t, climb * w, fade(deg, params, d.sweep_deg), fade_slope(deg, params, d.sweep_deg)))

    def point(st, a, h):
        w, e_r, e_t, z, f, df = st
        rho = d.base_radius + side * (h - f)
        return _v(_v(frame.origin, _s(e_r, rho)), _s(frame.z, z + a))

    def handle(st, a, h, span):
        w, e_r, e_t, z, f, df = st
        rho = d.base_radius + side * (h - f)
        arc = 4.0 / 3.0 * math.tan(span / 4.0)
        return _v(_v(_s(e_r, -side * df * arc), _s(e_t, rho * hand * arc)), _s(frame.z, climb * span / 3.0))

    n = len(stations) - 1
    knots = [stations[0][0]] * 4
    for i in range(1, n):
        knots += [stations[i][0]] * 2
    knots += [stations[n][0]] * 4
    curves = []
    for (a, h) in profile:
        cps = [point(stations[0], a, h)]
        for i in range(n):
            span = stations[i + 1][0] - stations[i][0]
            cps.append(_v(point(stations[i], a, h), handle(stations[i], a, h, span)))
            cps.append(_v(point(stations[i + 1], a, h), _s(handle(stations[i + 1], a, h, span), -1.0)))
        cps.append(point(stations[n], a, h))
        curves.append(cps)
    start_section = [point(stations[0], a, h) for (a, h) in profile]
    end_section = [point(stations[n], a, h) for (a, h) in profile]
    return d, frame, Ridge(knots=knots, curves=curves, start_section=start_section, end_section=end_section)


def rotate_point(p, origin, axis, angle):
    v = _v(p, _s(origin, -1.0))
    c, sn = math.cos(angle), math.sin(angle)
    r = _v(_v(_s(v, c), _s(cross(axis, v), sn)), _s(axis, dot(axis, v) * (1.0 - c)))
    return _v(origin, r)


def rotate_ridge(ridge, frame, angle):
    def turn(points):
        return [rotate_point(p, frame.origin, frame.z, angle) for p in points]
    return Ridge(knots=ridge.knots, curves=[turn(c) for c in ridge.curves],
                 start_section=turn(ridge.start_section), end_section=turn(ridge.end_section))


def all_ridges(params, face):
    d, frame, first = build_ridge(params, face)
    ridges = [first]
    for k in range(1, params.starts):
        ridges.append(rotate_ridge(first, frame, 2.0 * math.pi * k / params.starts))
    return d, frame, ridges
