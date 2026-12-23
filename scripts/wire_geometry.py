"""Geometry and STEP export for round, through-hole wire bridges (millimetres)."""

from dataclasses import dataclass
from math import acos, ceil, cos, dist, isfinite, pi, sin, sqrt, tan
from operator import add, sub
from pathlib import Path


def plus(a, b):
    return tuple(map(add, a, b))


def minus(a, b):
    return tuple(map(sub, a, b))


def scale(a, k):
    return tuple(x * k for x in a)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y * w - z * v, z * u - x * w, x * v - y * u


def unit(a):
    return scale(a, 1 / sqrt(dot(a, a)))


def segments(points):
    return zip(points, points[1:])


def segment_gap(a, b, c, d):
    u, v, w = minus(b, a), minus(d, c), minus(a, c)
    uu, vv, uv = dot(u, u), dot(v, v), dot(u, v)
    uw, vw = dot(u, w), dot(v, w)
    clamp = lambda x: max(0, min(1, x))
    candidates = [(0, clamp(vw / vv)), (1, clamp((vw + uv) / vv)),
                  (clamp(-uw / uu), 0), (clamp((uv - uw) / uu), 1)]
    determinant = uu * vv - uv * uv
    if determinant > 1e-12 * uu * vv:
        s, t = (uv * vw - vv * uw) / determinant, (uu * vw - uv * uw) / determinant
        if 0 <= s <= 1 and 0 <= t <= 1:
            candidates.append((s, t))
    return min(dist(plus(a, scale(u, s)), plus(c, scale(v, t))) for s, t in candidates)


def paths_within(first, second, gap):
    for a, b in segments(first):
        for c, d in segments(second):
            if all(max(x, y) + gap >= min(u, v) and max(u, v) + gap >= min(x, y)
                   for x, y, u, v in zip(a, b, c, d)) and segment_gap(a, b, c, d) < gap:
                return True
    return False


def rounded_path(points, radius):
    """Return sampled circular fillets and the exact, pre-tessellation length."""
    starts, ends, arcs = [points[0]], [], []
    length = 0.0
    for a, b, c in zip(points, points[1:], points[2:]):
        incoming, outgoing = unit(minus(b, a)), unit(minus(c, b))
        angle = acos(max(-1, min(1, dot(incoming, outgoing))))
        if angle < 1e-7:
            ends.append(b)
            starts.append(b)
            arcs.append(())
            continue
        if pi - angle < 1e-7:
            raise ValueError("the wire reverses direction at a vertex")
        inset = radius * tan(angle / 2)
        start, end = minus(b, scale(incoming, inset)), plus(b, scale(outgoing, inset))
        normal = unit(minus(outgoing, scale(incoming, cos(angle))))
        center = plus(start, scale(normal, radius))
        count = ceil(angle / min(pi / 18, sqrt(0.08 / radius)))
        arc = []
        for i in range(1, count):
            t = angle * i / count
            arc.append(plus(center, scale(minus(scale(incoming, sin(t)),
                                                scale(normal, cos(t))), radius)))
        ends.append(start)
        starts.append(end)
        arcs.append((*arc, end))
        length += radius * angle
    ends.append(points[-1])
    arcs.append(())
    result = [points[0]]
    for (a, b), start, end, arc in zip(segments(points), starts, ends, arcs):
        straight = dot(minus(end, start), unit(minus(b, a)))
        if straight < -1e-7:
            raise ValueError("not enough straight length for the requested bend radius")
        if straight > 1e-7:
            result.append(end)
            length += straight
        result.extend(arc)
    return tuple(result), length


@dataclass(frozen=True)
class WireSpec:
    diameter: float = 0.8
    insulation: float = 0.2
    height: float = 2.5
    bend_radius: float = 1.2
    color: str = "#E69F00"
    tail: float = 1.0

    def __post_init__(self):
        if not all(isfinite(x) and x > 0 for x in
                   (self.diameter, self.height, self.bend_radius)):
            raise ValueError("diameter, height and bend radius must be positive")
        if not isfinite(self.tail) or self.tail < 0:
            raise ValueError("solder tail must be non-negative")
        if not isfinite(self.insulation) or self.insulation < 0:
            raise ValueError("insulation thickness must be non-negative")
        if self.bend_radius <= self.outer_radius:
            raise ValueError("bend radius must exceed the insulated wire radius")
        if self.height < self.bend_radius + self.diameter / 2:
            raise ValueError("height must leave room for the bend above the board")
        if len(self.color) != 7 or self.color[0] != "#" or any(
                c not in "0123456789abcdefABCDEF" for c in self.color[1:]):
            raise ValueError("color must be #RRGGBB")

    @property
    def outer_radius(self):
        return self.diameter / 2 + self.insulation


@dataclass(frozen=True)
class Wire:
    plan: tuple
    centerline: tuple
    length: float
    height: float
    side: str
    spec: WireSpec


def make_wire(plan, side, thickness, spec, earlier=()):
    if side not in ("front", "back") or not isfinite(thickness) or thickness <= 0:
        raise ValueError("expected front/back and a positive board thickness")
    if len(plan) < 2 or len(set(plan)) != len(plan) or not all(
            len(point) == 2 and all(isfinite(v) for v in point) for point in plan):
        raise ValueError("expected a single open path with distinct finite XY vertices")
    radius = spec.outer_radius
    plan_sides = list(segments(plan))
    for i, (a, b) in enumerate(plan_sides):
        for c, d in plan_sides[i + 2:]:
            if segment_gap(a, b, c, d) < 2 * radius:
                raise ValueError("the wire path crosses or overlaps itself")

    height = spec.height
    end_z = -thickness - spec.tail if side == "front" else spec.tail
    while True:
        z = height if side == "front" else -thickness - height
        corners = ((*plan[0], end_z), *((*p, z) for p in plan), (*plan[-1], end_z))
        centerline, length = rounded_path(corners, spec.bend_radius)
        next_height = height
        for other in earlier:
            gap = radius + other.spec.outer_radius + 0.4
            clear_height = other.height + gap
            if (other.side == side and clear_height > next_height
                    and paths_within(centerline, other.centerline, gap - 1e-9)):
                next_height = clear_height
        if next_height == height:
            break
        height = next_height
    if spec.insulation and sum(abs(point[2] - z) < 1e-8 for point in centerline) < 2:
        raise ValueError("no horizontal span remains for insulation")
    for other in earlier:
        if paths_within(centerline, other.centerline, radius + other.spec.outer_radius + 0.07):
            raise ValueError("wires still collide near a terminal or on opposite faces")
    return Wire(tuple(plan), centerline, length, height, side, spec)


def tube_frames(centerline):
    normal = (1, 0, 0)
    last = len(centerline) - 1
    for i, p in enumerate(centerline):
        directions = []
        if i:
            directions.append(unit(minus(p, centerline[i - 1])))
        if i < last:
            directions.append(unit(minus(centerline[i + 1], p)))
        tangent = unit(plus(*directions) if len(directions) == 2 else directions[0])
        if abs(dot(normal, tangent)) > 0.99:
            normal = min(((1, 0, 0), (0, 1, 0), (0, 0, 1)), key=lambda a: abs(dot(a, tangent)))
        normal = unit(minus(normal, scale(tangent, dot(normal, tangent))))
        binormal = cross(tangent, normal)
        yield normal, binormal


def tube_vertices(centerline, frames, radius, sides):
    vertices = []
    for p, (normal, binormal) in zip(centerline, frames):
        for j in range(sides):
            angle = 2 * pi * j / sides
            vertices.append(plus(p, scale(plus(scale(normal, cos(angle)),
                                                 scale(binormal, sin(angle))), radius)))
    return vertices


def join_rings(first, second, sides):
    for j in range(sides):
        k = (j + 1) % sides
        yield first + j, first + k, second + k
        yield first + j, second + k, second + j


def wire_solids(centerline, spec):
    sides = 16
    frames = tuple(tube_frames(centerline))
    radius = spec.diameter / 2
    core = tube_vertices(centerline, frames, radius, sides)
    last = len(core) - sides
    faces = [tuple(reversed(range(sides))), tuple(range(last, last + sides))]
    for i in range(0, last, sides):
        faces.extend(join_rings(i, i + sides, sides))
    yield "Copper conductor", "#B87333", core, faces
    if spec.insulation == 0:
        return
    ends_z = centerline[0][2]
    span_z = max((p[2] for p in centerline), key=lambda z: abs(z - ends_z))
    span = [i for i, p in enumerate(centerline) if abs(p[2] - span_z) < 1e-8]
    start, end = span[0], span[-1] + 1
    outer = tube_vertices(centerline[start:end], frames[start:end], spec.outer_radius, sides)
    offset = len(outer)
    inner = core[start * sides:end * sides]
    faces = list(join_rings(offset, 0, sides))
    faces.extend(join_rings(offset - sides, 2 * offset - sides, sides))
    for i in range(0, offset - sides, sides):
        faces.extend(join_rings(i, i + sides, sides))
        faces.extend(join_rings(offset + i + sides, offset + i, sides))
    yield "Insulation", spec.color, outer + inner, faces


def write_step(path: Path, centerline, spec):
    """Write closed AP214 solids for the copper core and the optional jacket."""
    entities = []

    def entity(record):
        entities.append(record)
        return f"#{len(entities)}"

    def refs(items):
        return "(" + ",".join(items) + ")"

    def real(value):
        return f"{value:.8f}".rstrip("0")

    app = entity("APPLICATION_CONTEXT('core data for automotive mechanical design processes')")
    entity(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,{app})")
    product_context = entity(f"PRODUCT_CONTEXT('',{app},'mechanical')")
    product = entity(f"PRODUCT('WIRE','Wire bridge','',({product_context}))")
    formation = entity(f"PRODUCT_DEFINITION_FORMATION('','',{product})")
    context = entity(f"PRODUCT_DEFINITION_CONTEXT('part definition',{app},'design')")
    definition = entity(f"PRODUCT_DEFINITION('design','',{formation},{context})")
    shape = entity(f"PRODUCT_DEFINITION_SHAPE('','',{definition})")
    mm = entity("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))")
    rad = entity("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))")
    sr = entity("(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT())")
    tol = entity(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-6),{mm},'distance_accuracy_value','')")
    context = entity(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(({tol})) "
                     f"GLOBAL_UNIT_ASSIGNED_CONTEXT(({mm},{rad},{sr})) REPRESENTATION_CONTEXT('',''))")
    def direction(v):
        return entity(f"DIRECTION('',{refs(map(real, unit(v)))})")

    solids, styles = [], []
    for name, hex_color, vertices, faces in wire_solids(centerline, spec):
        points = [entity(f"CARTESIAN_POINT('',{refs(map(real, p))})") for p in vertices]
        topology = [entity(f"VERTEX_POINT('',{p})") for p in points]
        edges, face_refs = {}, []
        for face in faces:
            oriented = []
            for i, j in zip(face, (*face[1:], face[0])):
                a, b = sorted((i, j))
                if (a, b) not in edges:
                    v = minus(vertices[b], vertices[a])
                    vec = entity(f"VECTOR('',{direction(v)},{real(sqrt(dot(v, v)))})")
                    line = entity(f"LINE('',{points[a]},{vec})")
                    edges[a, b] = entity(f"EDGE_CURVE('',{topology[a]},{topology[b]},{line},.T.)")
                oriented.append(entity(f"ORIENTED_EDGE('',*,*,{edges[a, b]},{'.T.' if i == a else '.F.'})"))
            a, b, c = face[:3]
            u, v = minus(vertices[b], vertices[a]), minus(vertices[c], vertices[a])
            axis = entity(f"AXIS2_PLACEMENT_3D('',{points[a]},{direction(cross(u, v))},{direction(u)})")
            plane = entity(f"PLANE('',{axis})")
            loop = entity(f"EDGE_LOOP('',{refs(oriented)})")
            bound = entity(f"FACE_OUTER_BOUND('',{loop},.T.)")
            face_refs.append(entity(f"ADVANCED_FACE('',({bound}),{plane},.T.)"))
        shell = entity(f"CLOSED_SHELL('',{refs(face_refs)})")
        solid = entity(f"MANIFOLD_SOLID_BREP('{name}',{shell})")
        solids.append(solid)
        rgb = [real(int(hex_color[i:i + 2], 16) / 255) for i in (1, 3, 5)]
        color = entity(f"COLOUR_RGB('',{','.join(rgb)})")
        fill_color = entity(f"FILL_AREA_STYLE_COLOUR('',{color})")
        fill = entity(f"FILL_AREA_STYLE('',({fill_color}))")
        surface_fill = entity(f"SURFACE_STYLE_FILL_AREA({fill})")
        surface = entity(f"SURFACE_SIDE_STYLE('',({surface_fill}))")
        usage = entity(f"SURFACE_STYLE_USAGE(.BOTH.,{surface})")
        style = entity(f"PRESENTATION_STYLE_ASSIGNMENT(({usage}))")
        styles.append(entity(f"STYLED_ITEM('',({style}),{solid})"))
    rep = entity(f"ADVANCED_BREP_SHAPE_REPRESENTATION('',{refs(solids)},{context})")
    entity(f"SHAPE_DEFINITION_REPRESENTATION({shape},{rep})")
    entity(f"MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',{refs(styles)},{context})")
    records = "".join(f"#{i}={record};\n" for i, record in enumerate(entities, 1))
    path.write_text(
        "ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('Through-hole wire bridge'),'2;1');\n"
        "FILE_NAME('wire.step','2000-01-01T00:00:00',(''),(''),'Wire bridge generator','','');\n"
        "FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));\nENDSEC;\nDATA;\n"
        + records + "ENDSEC;\nEND-ISO-10303-21;\n", encoding="ascii",
    )
