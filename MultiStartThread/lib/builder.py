import math

import adsk.core
import adsk.fusion
from . import geometry as G

CM = 0.1

BASE_NAME = 'Thread tool'
COMBINE_NAME = 'Thread combine'
TUBE_MARGIN = 1.0


class Built:
    def __init__(self):
        self.base = None
        self.combine = None
        self.info = None
        self.derived = None
        self.face_token = None


def native_face(face):
    face = adsk.fusion.BRepFace.cast(face)
    if face is None:
        raise ValueError('Select a cylindrical face')
    if face.assemblyContext is not None:
        return face.nativeObject
    return face


def _vec(v):
    return (v.x, v.y, v.z)


def _p3(p_mm):
    return adsk.core.Point3D.create(p_mm[0] * CM, p_mm[1] * CM, p_mm[2] * CM)


def _v3(v):
    return adsk.core.Vector3D.create(v[0], v[1], v[2])


def read_face(face):
    face = native_face(face)
    cyl = adsk.core.Cylinder.cast(face.geometry)
    if cyl is None:
        raise ValueError('The selected face is not cylindrical')
    a = G.canonical_axis(_vec(cyl.axis))
    o = _vec(cyl.origin)
    box = face.boundingBox
    lo, hi = _vec(box.minPoint), _vec(box.maxPoint)
    proj = []
    for i in range(8):
        corner = (hi[0] if i & 1 else lo[0], hi[1] if i & 2 else lo[1], hi[2] if i & 4 else lo[2])
        proj.append(G.dot(G._v(corner, G._s(o, -1.0)), a))
    r = cyl.radius
    slack = r * math.sqrt(max(0.0, 1.0 - max(abs(c) for c in a) ** 2)) * 2.0
    if slack > 1e-6:
        proj = []
        for e in face.edges:
            ev = e.evaluator
            ok, p0, p1 = ev.getParameterExtents()
            ok, strokes = ev.getStrokes(p0, p1, 0.01)
            for s in strokes:
                proj.append(G.dot((s.x - o[0], s.y - o[1], s.z - o[2]), a))
    if not proj:
        raise ValueError('Could not determine the extent of the cylindrical face')
    pt = face.pointOnFace
    ok, normal = face.evaluator.getNormalAtPoint(pt)
    rel = (pt.x - o[0], pt.y - o[1], pt.z - o[2])
    radial = G._v(rel, G._s(a, -G.dot(rel, a)))
    return G.FaceInfo(
        radius=r / CM,
        axis_point=(o[0] / CM, o[1] / CM, o[2] / CM),
        axis_dir=a,
        radial_ref=G.canonical_radial(a),
        z_min=min(proj) / CM,
        z_max=max(proj) / CM,
        is_external=G.dot(_vec(normal), radial) > 0,
    )


def _newell(points):
    n = (0.0, 0.0, 0.0)
    m = len(points)
    for i in range(m):
        a, b = points[i], points[(i + 1) % m]
        n = G._v(n, G.cross(a, b))
    return n


def _add_ridge(bd, ridge):
    m = len(ridge.curves)
    shell = bd.lumpDefinitions.add().shellDefinitions.add()
    sv = [bd.createVertexDefinition(_p3(p)) for p in ridge.start_section]
    ev = [bd.createVertexDefinition(_p3(p)) for p in ridge.end_section]
    points = [[_p3(p) for p in cps] for cps in ridge.curves]
    longs = []
    for j in range(m):
        curve = adsk.core.NurbsCurve3D.createNonRational(points[j], 3, ridge.knots, False)
        longs.append(bd.createEdgeDefinitionByCurve(sv[j], ev[j], curve))
    start_edges = []
    end_edges = []
    for j in range(m):
        k = (j + 1) % m
        start_edges.append(bd.createEdgeDefinitionByCurve(
            sv[j], sv[k], adsk.core.Line3D.create(_p3(ridge.start_section[j]), _p3(ridge.start_section[k]))))
        end_edges.append(bd.createEdgeDefinitionByCurve(
            ev[j], ev[k], adsk.core.Line3D.create(_p3(ridge.end_section[j]), _p3(ridge.end_section[k]))))

    centroid = G._s((sum(p[0] for p in ridge.start_section), sum(p[1] for p in ridge.start_section),
                     sum(p[2] for p in ridge.start_section)), 1.0 / m)
    count = len(ridge.curves[0])
    open_props = adsk.core.NurbsSurfaceProperties.OpenNurbsSurface
    for j in range(m):
        k = (j + 1) % m
        cps = []
        for i in range(count):
            cps.append(points[j][i])
            cps.append(points[k][i])
        surface = adsk.core.NurbsSurface.create(3, 1, count, 2, cps, ridge.knots, [0.0, 0.0, 1.0, 1.0], [], open_props, open_props)
        a, b = ridge.start_section[j], ridge.start_section[k]
        travel = G._v(ridge.curves[j][1], G._s(ridge.curves[j][0], -1.0))
        across = G._v(b, G._s(a, -1.0))
        outward = G._v(G._s(G._v(a, b), 0.5), G._s(centroid, -1.0))
        aligned = G.dot(G.cross(travel, across), outward) > 0
        face = shell.faceDefinitions.add(surface, not aligned)
        loop = face.loopDefinitions.add()
        if aligned:
            loop.bRepCoEdgeDefinitions.add(longs[j], False)
            loop.bRepCoEdgeDefinitions.add(end_edges[j], False)
            loop.bRepCoEdgeDefinitions.add(longs[k], True)
            loop.bRepCoEdgeDefinitions.add(start_edges[j], True)
        else:
            loop.bRepCoEdgeDefinitions.add(start_edges[j], False)
            loop.bRepCoEdgeDefinitions.add(longs[k], False)
            loop.bRepCoEdgeDefinitions.add(end_edges[j], True)
            loop.bRepCoEdgeDefinitions.add(longs[j], True)

    for section, edges, sign, idx in ((ridge.start_section, start_edges, -1.0, 0), (ridge.end_section, end_edges, 1.0, -1)):
        nrm = G.normalize(_newell(section))
        travel = G._v(ridge.curves[0][1], G._s(ridge.curves[0][0], -1.0)) if idx == 0 else \
            G._v(ridge.curves[0][-1], G._s(ridge.curves[0][-2], -1.0))
        ccw = G.dot(nrm, travel) * sign > 0
        out = nrm if ccw else G._s(nrm, -1.0)
        plane = adsk.core.Plane.create(_p3(section[0]), _v3(out))
        face = shell.faceDefinitions.add(plane, False)
        loop = face.loopDefinitions.add()
        order = range(m) if ccw else range(m - 1, -1, -1)
        for j in order:
            loop.bRepCoEdgeDefinitions.add(edges[j], not ccw)


def ridges_body(params, info):
    params = G.effective(params, info)
    errors = G.validate(params, info)
    if errors:
        raise ValueError('\n'.join(errors))
    derived, frame, ridges = G.all_ridges(params, info)
    bd = adsk.fusion.BRepBodyDefinition.create()
    bd.doFullHealing = True
    for ridge in ridges:
        _add_ridge(bd, ridge)
    body = bd.createBody()
    if body is None or not body.isSolid or body.volume <= 0:
        raise RuntimeError('Could not build the thread ridge solid')
    return derived, body


def _face_cylinder(info, radius, margin):
    tm = adsk.fusion.TemporaryBRepManager.get()
    a = info.axis_dir
    lo = G._v(info.axis_point, G._s(a, info.z_min - margin))
    hi = G._v(info.axis_point, G._s(a, info.z_max + margin))
    return tm.createCylinderOrCone(_p3(lo), radius * CM, _p3(hi), radius * CM)


def _tube(info, derived):
    tm = adsk.fusion.TemporaryBRepManager.get()
    tube = _face_cylinder(info, info.radius, 0.0)
    core = _face_cylinder(info, derived.base_radius, TUBE_MARGIN)
    tm.booleanOperation(tube, core, adsk.fusion.BooleanTypes.DifferenceBooleanType)
    return tube


def tool_body(params, info):
    tm = adsk.fusion.TemporaryBRepManager.get()
    derived, ridges = ridges_body(params, info)
    if not info.is_external:
        clip = _face_cylinder(info, info.radius + params.overlap, 0.0)
        tm.booleanOperation(ridges, clip, adsk.fusion.BooleanTypes.IntersectionBooleanType)
        return derived, ridges
    tube = _tube(info, derived)
    tm.booleanOperation(tube, ridges, adsk.fusion.BooleanTypes.DifferenceBooleanType)
    return derived, tube


def preview_body(params, info):
    if not info.is_external:
        return tool_body(params, info)
    tm = adsk.fusion.TemporaryBRepManager.get()
    derived, ridges = ridges_body(params, info)
    tm.booleanOperation(ridges, _tube(info, derived), adsk.fusion.BooleanTypes.IntersectionBooleanType)
    return derived, ridges


PREVIEW_COLOR = (255, 140, 0, 255)


def show_preview(face, params):
    selected = adsk.fusion.BRepFace.cast(face)
    native = native_face(selected)
    info = read_face(native)
    derived, ridges = preview_body(params, info)
    design = adsk.fusion.Design.cast(native.body.parentComponent.parentDesign)
    group = design.rootComponent.customGraphicsGroups.add()
    occurrence = selected.assemblyContext
    if occurrence is not None:
        group.transform = occurrence.transform2
    graphics = group.addBRepBody(ridges)
    r, g, b, a = PREVIEW_COLOR
    graphics.color = adsk.fusion.CustomGraphicsSolidColorEffect.create(adsk.core.Color.create(r, g, b, a))
    graphics.depthPriority = 1
    return derived


def _operation(is_external):
    if is_external:
        return adsk.fusion.FeatureOperations.CutFeatureOperation
    return adsk.fusion.FeatureOperations.JoinFeatureOperation


def create(face, params):
    face = native_face(face)
    body = face.body
    comp = body.parentComponent
    b = Built()
    b.face_token = face.entityToken
    b.info = read_face(face)
    b.derived, tool = tool_body(params, b.info)
    b.base = comp.features.baseFeatures.add()
    b.base.name = BASE_NAME
    b.base.startEdit()
    comp.bRepBodies.add(tool, b.base)
    b.base.finishEdit()
    tools = adsk.core.ObjectCollection.create()
    tools.add(b.base.bodies.item(0))
    comb_in = comp.features.combineFeatures.createInput(body, tools)
    comb_in.operation = _operation(b.info.is_external)
    comb_in.isKeepToolBodies = False
    comb_in.isNewComponent = False
    b.combine = comp.features.combineFeatures.add(comb_in)
    b.combine.name = COMBINE_NAME
    return b


def find_base(custom_feature):
    for f in custom_feature.features:
        base = adsk.fusion.BaseFeature.cast(f)
        if base is not None:
            return base
    return None


def update(custom_feature, face, params):
    base = find_base(custom_feature)
    if base is None:
        raise RuntimeError('The thread tool feature is missing')
    info = read_face(face)
    derived, tool = tool_body(params, info)
    base.startEdit()
    base.updateBody(base.bodies.item(0), tool)
    base.finishEdit()
    return info, derived
