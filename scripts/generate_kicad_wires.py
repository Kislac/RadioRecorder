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


def xy(position):
    import pcbnew as pcb

    return pcb.ToMM(position.x), pcb.ToMM(position.y)


def drawing_paths(board):
    import pcbnew as pcb
    layers = {"front": pcb.User_1, "back": pcb.User_2}
    edges = {side: set() for side in layers}
    sides = {layer: side for side, layer in layers.items()}
    for drawing in board.GetDrawings():
        layer = drawing.GetLayer()
        if layer not in sides:
            continue
        if not isinstance(drawing, pcb.PCB_SHAPE) or drawing.GetShape() != pcb.SHAPE_T_SEGMENT:
            raise ValueError(f"{board.GetLayerName(layer)} must contain only wire path line segments")
        edge = tuple(sorted((xy(drawing.GetStart()), xy(drawing.GetEnd()))))
        if edge in edges[sides[layer]]:
            raise ValueError(f"duplicate drawing segment on {board.GetLayerName(layer)}: {edge}")
        edges[sides[layer]].add(edge)
    return edges


def discover(board, settings):
    edges = drawing_paths(board)
    found = {}
    for fp in board.GetFootprints():
        pads = list(fp.Pads())
        if len(pads) != 2 or not fp.GetDuplicatePadNumbersAreJumpers():
            continue
        matching = []
        for side, drawings in edges.items():
            trial = drawings.copy()
            try:
                take_route(trial, sorted(xy(pad.GetPosition()) for pad in pads))
            except ValueError:
                continue
            matching.append((side, trial))
        if len(matching) > 1:
            raise ValueError(f"{fp.GetReference()}: wire drawn on both sides")
        if matching:
            side, remaining = matching[0]
            edges[side] = remaining
            found[fp.GetReference()] = side
    if any(edges.values()):
        raise ValueError("some drawings do not join the two holes of a jumper footprint")
    old = {entry["ref"]: entry for entry in settings}
    order = [ref for ref in old if ref in found] + sorted(found.keys() - old.keys())
    return [dict(old.get(ref, {}), ref=ref, side=found[ref]) for ref in order]


def attach_model(pcb, fp, ref):
    relative = "${KIPRJMOD}/" + (MODEL_DIR / f"{ref}.step").as_posix()
    if any(model.m_Filename == relative for model in fp.Models()):
        return False
    model = pcb.FP_3DMODEL()
    model.m_Filename = relative
    fp.Add3DModel(model)
    return True


def require_saved(pcb, live, disk, stage):
    # KiCad's board flag does not reliably reflect edits to individual items.
    for name, board in (("live", live), ("saved", disk)):
        if not pcb.SaveBoard(str(stage / f"{name}.kicad_pcb"), board):
            raise OSError("could not compare the live and saved PCB")
    if (stage / "live.kicad_pcb").read_bytes() != (stage / "saved.kicad_pcb").read_bytes():
        raise ValueError("The PCB has unsaved changes. Save it first (Ctrl+S).")


def generate(board_path, settings, apply, *, config_path=None, live=None):
    import pcbnew as pcb

    def unlocked():
        if live is None and board_path.with_name(f"~{board_path.name}.lck").exists():
            raise ValueError("PCB Editor is open; use its wire GUI to regenerate safely")

    if apply:
        unlocked()
    board = pcb.LoadBoard(str(board_path))
    if board is None:
        raise ValueError(f"cannot load {board_path}")
    if live is not None:
        with tempfile.TemporaryDirectory() as stage:
            require_saved(pcb, live, board, Path(stage))
    edges = drawing_paths(board)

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
            if side not in edges:
                raise ValueError("side must be front or back")
            spec = WireSpec(**{k: v for k, v in entry.items()
                               if k not in ("ref", "side", "length_mm", "effective_height_mm")})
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
                raise ValueError("copper diameter must be smaller than both drilled holes")
            plan = take_route(edges[side], sorted(xy(pad.GetPosition()) for pad in pads))
            wire = make_wire(plan, side, thickness, spec, wires)
            wires.append(wire)
            entries.append((ref, fp, wire))
        except (TypeError, ValueError) as error:
            raise ValueError(f"{ref}: {error}") from error
    if any(edges.values()):
        raise ValueError("some wire drawings were not matched to a configured footprint")

    results = [dict(entry, length_mm=round(wire.length, 2),
                    effective_height_mm=round(wire.height, 2))
               for entry, (_, _, wire) in zip(settings, entries)]
    if apply:
        output = board_path.parent / MODEL_DIR
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=board_path.parent) as stage:
            stage = Path(stage)
            changed = False
            for ref, fp, wire in entries:
                filename = f"{ref}.step"
                write_step(stage / filename, tuple(model_points(
                    wire, xy(fp.GetPosition()), fp.GetOrientationDegrees())), wire.spec)
                changed |= attach_model(pcb, fp, ref)
            temporary_board = stage / board_path.name
            if changed and not pcb.SaveBoard(str(temporary_board), board):
                raise OSError("KiCad could not save the board")
            unlocked()
            for ref, _, _ in entries:
                filename = f"{ref}.step"
                (stage / filename).replace(output / filename)
            if changed:
                temporary_board.replace(board_path)
                if live is not None:
                    for ref, _, _ in entries:
                        attach_model(pcb, live.FindFootprintByReference(ref), ref)
                    pcb.Refresh()
        if config_path is not None:
            with tempfile.TemporaryDirectory(dir=config_path.parent) as stage:
                saved = Path(stage) / config_path.name
                saved.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
                saved.replace(config_path)

    for ref, _, wire in entries:
        raised = " (raised)" if wire.height > wire.spec.height else ""
        print(f"{ref} ({wire.side}): cut length {wire.length:.2f} mm, "
              f"centerline height {wire.height:.2f} mm{raised}")
    return results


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
        generate(board, json.loads(config.read_text(encoding="utf-8")), args.apply, config_path=config)
    except (ImportError, OSError, ValueError) as error:
        parser.exit(1, f"Wire generation failed: {error}\n")


if __name__ == "__main__":
    main()
