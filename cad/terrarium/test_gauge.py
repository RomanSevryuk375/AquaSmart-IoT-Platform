"""Stage 0: 30 mm quick calibration gauge for Creality Ender-3 V3 KE (PETG, 0.4 mm).

Combines all critical mating features in one ~20-minute print:
  1. Double sliding door track (2x 4.8 mm slots, 3.2 mm divider, 16 mm depth)
  2. Glued side/rear glass groove (5.2 mm width, 9.0 mm depth)
  3. 10x10 mm metal tube channel (10.6x10.6 mm with 0.6 mm corner reliefs)
  4. Mortise & chamfered male tenon pair (10.0x8.0x12.0 mm, 0.2 mm clearance/side)
"""

from __future__ import annotations

from pathlib import Path

import trimesh
from build123d import (
    Align,
    Box,
    BuildPart,
    Compound,
    Location,
    Locations,
    Mesher,
    Mode,
    chamfer,
    export_step,
)

from terrarium import config as cfg

OUT_ROOT = Path(__file__).resolve().parents[1] / "out" / "terrarium"


def build_test_gauge() -> tuple[object, object]:
    length = 30.0

    # 1. Main calibration block (64 x 38 x 30 mm)
    #    X: [-32 .. +32] (64 mm)
    #    Y: [-19 .. +19] (38 mm)
    #    Z: [0 .. 30]    (30 mm)
    block_w = 64.0
    block_d = 38.0
    block_h = length

    with BuildPart() as body:
        Box(block_w, block_d, block_h, align=(Align.CENTER, Align.CENTER, Align.MIN))

        # Double sliding track on top face (Z = 14..30 -> 16 mm deep) at X = -20 and -12
        for tx in (-20.0, -12.0):
            with Locations((tx, 0.0, block_h - 16.0)):
                Box(
                    cfg.SLIDE_SLOT_W,
                    block_d + 2.0,
                    16.0 + 1.0,
                    align=(Align.CENTER, Align.CENTER, Align.MIN),
                    mode=Mode.SUBTRACT,
                )

        # Glued 4 mm glass groove on top face (Z = 21..30 -> 9 mm deep) at X = +1.5
        with Locations((1.5, 0.0, block_h - cfg.GLUED_SLOT_DEPTH)):
            Box(
                cfg.GLUED_SLOT_W,
                block_d + 2.0,
                cfg.GLUED_SLOT_DEPTH + 1.0,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
                mode=Mode.SUBTRACT,
            )

        # 10.6 x 10.6 mm through-channel for 10x10 square tube at X = +18, Z = 15
        with Locations((18.0, 0.0, 15.0)):
            Box(
                cfg.TUBE_CH_SIZE,
                block_d + 2.0,
                cfg.TUBE_CH_SIZE,
                align=(Align.CENTER, Align.CENTER, Align.CENTER),
                mode=Mode.SUBTRACT,
            )
            # Small 0.6 mm corner dogbone reliefs along Y so print corner rounding never binds tube
            half = cfg.TUBE_CH_SIZE / 2.0
            for sx in (-1, 1):
                for sz in (-1, 1):
                    with Locations((sx * (half - 0.1), 0.0, sz * (half - 0.1))):
                        Box(1.2, block_d + 2.0, 1.2, mode=Mode.SUBTRACT)

        # Female mortise pocket on bottom face (Z=0..12.8) at X = +1.5
        mort_x = 1.5
        mort_w = 10.0 + 2.0 * cfg.JOINT_CLEAR   # 10.4 mm along X
        mort_d = 8.0 + 2.0 * cfg.JOINT_CLEAR    # 8.4 mm along Y
        mort_h = 12.0 + 0.8                     # 12.8 mm along Z
        with Locations((mort_x, 0.0, -0.5)):
            Box(
                mort_w,
                mort_d,
                mort_h + 0.5,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
                mode=Mode.SUBTRACT,
            )

    # 2. Matching male tenon test plug (placed next to gauge block on print bed)
    #    Base grip: 22 x 18 x 14 mm, tenon: 10.0 x 8.0 x 12.0 mm on top with 0.6 mm chamfer
    with BuildPart() as tenon:
        Box(22.0, 18.0, 14.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((0.0, 0.0, 14.0)):
            Box(10.0, 8.0, 12.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
        # Chamfer top perimeter edges of the tenon at Z = 26.0
        top_edges = tenon.edges().filter_by(lambda e: abs(e.center().Z - 26.0) < 0.05)
        chamfer(top_edges, length=cfg.TENON_CHAMFER)

    body_part = body.part
    tenon_part = tenon.part.locate(Location((52.0, 0.0, 0.0)))
    body_part.label = "test_gauge_body"
    tenon_part.label = "test_gauge_tenon"
    return body_part, tenon_part


def export_and_validate() -> None:
    body_part, tenon_part = build_test_gauge()

    for sub in ("3mf", "stl", "step", "previews"):
        (OUT_ROOT / sub).mkdir(parents=True, exist_ok=True)

    # Export individual watertight STLs via Mesher
    stl_body = OUT_ROOT / "stl" / "00_test_gauge_body.stl"
    stl_tenon = OUT_ROOT / "stl" / "00_test_gauge_tenon.stl"
    for part, out_stl in ((body_part, stl_body), (tenon_part, stl_tenon)):
        m = Mesher()
        m.add_shape(part)
        m.write(str(out_stl))
        tm = trimesh.load(str(out_stl), force="mesh")
        broken = len(trimesh.repair.broken_faces(tm))
        print(
            f"[STL] {out_stl.name}: bounds={tm.bounds.round(2).tolist()} "
            f"vol={tm.volume/1000:.2f}cm3 watertight={tm.is_watertight} broken={broken}"
        )
        assert tm.is_watertight, f"{out_stl.name} is NOT watertight!"
        assert broken == 0, f"{out_stl.name} has {broken} broken faces!"

    # Export combined 3MF plate via Mesher
    out_3mf = OUT_ROOT / "3mf" / "00_test_gauge.3mf"
    mesher_3mf = Mesher()
    mesher_3mf.add_shape(body_part)
    mesher_3mf.add_shape(tenon_part)
    mesher_3mf.write(str(out_3mf))
    print(f"[3MF] {out_3mf}")

    # Export STEP assembly
    out_step = OUT_ROOT / "step" / "00_test_gauge.step"
    comp = Compound([body_part, tenon_part])
    export_step(comp, str(out_step))
    print(f"[STEP] {out_step}")


if __name__ == "__main__":
    export_and_validate()
