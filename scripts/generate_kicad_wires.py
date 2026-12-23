"""Generate STEP wire bridges from User.1/User.2 graphics using KiCad 10 Python."""

import argparse
from collections import defaultdict
from math import cos, dist, radians, sin
from pathlib import Path
import json
import re
import tempfile

from wire_geometry import WireSpec, make_wire, write_step


MODEL_DIR = Path("3d_models", "wire_bridges")
SNAP_MM = 0.1


def take_route(edges, pads):
    """Consume the unbranched path between two plated holes, snapping its endpoints."""
    neighbors = defaultdict(list)
    for a, b in edges:
        if a == b:
            raise ValueError("zero-length drawing segment")
        neighbors[a].append(b)
        neighbors[b].append(a)
    terminals = []
    for pad in pads:
        matches = [point for point, adjacent in neighbors.items()
                   if len(adjacent) == 1 and dist(point, pad) <= SNAP_MM]
        if len(matches) != 1:
            raise ValueError(f"expected exactly one open drawing endpoint near {pad}")
        terminals.append(matches[0])
    start, end = terminals
    points = [start]
    visited = {start}
    consumed = set()
    while points[-1] != end:
        current = points[-1]
        candidates = [p for p in neighbors[current] if p not in visited]
        expected_degree = 1 if current == start else 2
        if len(neighbors[current]) != expected_degree or len(candidates) != 1:
            raise ValueError("drawing is branched, disconnected or does not end at the second hole")
        following = candidates[0]
        consumed.add(tuple(sorted((current, following))))
        points.append(following)
        visited.add(following)
    if not consumed:
        raise ValueError("both pads matched the same drawing endpoint")
    points[0], points[-1] = pads
    edges.difference_update(consumed)
    return points


def model_points(wire, origin, rotation_degrees):
    angle = radians(rotation_degrees)
    c, s = cos(angle), sin(angle)
    for x, y, z in wire.centerline:
        dx, dy = x - origin[0], origin[1] - y
        yield c * dx + s * dy, -s * dx + c * dy, z


def generate(board_path, settings, apply):
    import pcbnew as pcb

    def unlocked():
        if board_path.with_name(f"~{board_path.name}.lck").exists():
            raise ValueError("close the PCB Editor before regenerating this board")

    if apply:
        unlocked()
    board = pcb.LoadBoard(str(board_path))
    if board is None:
        raise ValueError(f"cannot load {board_path}")

    def xy(position):
        return pcb.ToMM(position.x), pcb.ToMM(position.y)

    layers = {"front": pcb.User_1, "back": pcb.User_2}
    edges = {layer: set() for layer in layers.values()}
    for drawing in board.GetDrawings():
        layer = drawing.GetLayer()
        if layer not in edges:
            continue
        if not isinstance(drawing, pcb.PCB_SHAPE) or drawing.GetShape() != pcb.SHAPE_T_SEGMENT:
            raise ValueError(f"{board.GetLayerName(layer)} must contain only wire path line segments")
        edge = tuple(sorted((xy(drawing.GetStart()), xy(drawing.GetEnd()))))
        if edge in edges[layer]:
            raise ValueError(f"duplicate drawing segment on {board.GetLayerName(layer)}: {edge}")
        edges[layer].add(edge)

    if not isinstance(settings, list) or not settings:
        raise ValueError("configuration must be a non-empty array of wires")
    thickness = pcb.ToMM(board.GetDesignSettings().GetBoardThickness())
    wires, entries, refs = [], [], set()
    for entry in settings:
        if not isinstance(entry, dict):
            raise ValueError("each wire configuration must be an object")
        ref = entry.get("ref")
        side = entry.get("side")
        if not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", ref):
            raise ValueError("each wire needs a valid footprint reference")
        try:
            if ref.casefold() in refs:
                raise ValueError("duplicate footprint reference")
            refs.add(ref.casefold())
            if side not in layers:
                raise ValueError("side must be front or back")
            spec = WireSpec(**{k: v for k, v in entry.items() if k not in ("ref", "side")})
            fp = board.FindFootprintByReference(ref)
            if fp is None or fp.GetLayer() != pcb.F_Cu:
                raise ValueError("expected a jumper footprint placed on F.Cu, even for a back wire")
            pads = list(fp.Pads())
            if (len(pads) != 2 or not fp.GetDuplicatePadNumbersAreJumpers()
                    or not pads[0].GetNumber() or pads[0].GetNumber() != pads[1].GetNumber()
                    or any(pad.GetNetCode() <= 0 or pad.GetAttribute() != pcb.PAD_ATTRIB_PTH
                           for pad in pads) or pads[0].GetNetCode() != pads[1].GetNetCode()):
                raise ValueError("expected two same-number plated jumper pads on the same assigned net")
            if any(min(tuple(pad.GetDrillSize())) <= pcb.FromMM(spec.diameter) for pad in pads):
                raise ValueError("wire diameter must be smaller than both drilled holes")
            plan = take_route(edges[layers[side]], sorted(xy(pad.GetPosition()) for pad in pads))
            wire = make_wire(plan, side, thickness, spec, wires)
            wires.append(wire)
            entries.append((ref, fp, wire))
        except (TypeError, ValueError) as error:
            raise ValueError(f"{ref}: {error}") from error
    if any(edges.values()):
        raise ValueError("some wire drawings were not matched to a configured footprint")

    if apply:
        output = board_path.parent / MODEL_DIR
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=board_path.parent) as stage:
            stage = Path(stage)
            for ref, fp, wire in entries:
                filename = f"{ref}.step"
                write_step(stage / filename, tuple(model_points(
                    wire, xy(fp.GetPosition()), fp.GetOrientationDegrees())), wire.spec)
                relative = "${KIPRJMOD}/" + (MODEL_DIR / filename).as_posix()
                models = fp.Models()
                if not any(model.m_Filename == relative for model in models):
                    model = pcb.FP_3DMODEL()
                    model.m_Filename = relative
                    fp.Add3DModel(model)
            temporary_board = stage / board_path.name
            if not pcb.SaveBoard(str(temporary_board), board):
                raise OSError("KiCad could not save the board")
            unlocked()
            for ref, _, _ in entries:
                filename = f"{ref}.step"
                (stage / filename).replace(output / filename)
            temporary_board.replace(board_path)

    for ref, _, wire in entries:
        raised = " (raised)" if wire.height > wire.spec.height else ""
        print(f"{ref} ({wire.side}): cut length {wire.length:.2f} mm, "
              f"centerline height {wire.height:.2f} mm{raised}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("--config", type=Path, help="defaults to BOARD.wires.json next to the board")
    parser.add_argument("--apply", action="store_true", help="write STEP models and update the closed board")
    args = parser.parse_args()
    board = args.board.resolve()
    config = args.config or board.with_suffix(".wires.json")
    try:
        if not board.is_file():
            raise ValueError(f"no board file: {board}")
        generate(board, json.loads(config.read_text(encoding="utf-8")), args.apply)
    except (ImportError, OSError, ValueError) as error:
        parser.exit(1, f"Wire generation failed: {error}\n")


if __name__ == "__main__":
    main()
