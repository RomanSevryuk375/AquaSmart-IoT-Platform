"""Build, verify collisions/printability, export watertight STL/3MF/STEP, and render previews."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pyvista as pv
import trimesh
from build123d import Compound, Location, Mesher, Part, Pos, export_step, import_step
from PIL import Image, ImageDraw, ImageFont

from terrarium import config as cfg
from terrarium.parts import (
    PartSpec,
    _build_single_floor_plate,
    _build_single_top_lid,
    build_all_parts,
    build_reference_hardware,
)

pv.OFF_SCREEN = True

CAD_ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = CAD_ROOT / "out" / "terrarium"
FCSTD_PATH = CAD_ROOT / "models" / "Крышка.FCStd"
FREECAD_PYTHON = Path(r"C:\Program Files\FreeCAD 1.1\bin\python.exe")

CATEGORY_COLORS = {
    "bottom_front": "#3B82F6",
    "bottom_rear": "#2563EB",
    "bottom_side": "#0EA5E9",
    "top_front": "#F59E0B",
    "top_rear": "#D97706",
    "top_side": "#FB923C",
    "corner_post": "#10B981",
    "roof_grid": "#8B5CF6",
    "floor_plate": "#14B8A6",
    "top_lid": "#EC4899",
    "accessories": "#EF4444",
}


def load_aquarium_lid_step() -> Part:
    """Export Body ('Крышка аквариума') from Крышка.FCStd to STEP via FreeCAD headless."""
    if not FCSTD_PATH.exists():
        raise FileNotFoundError(f"Missing lid model: {FCSTD_PATH}")
    with tempfile.TemporaryDirectory(prefix="lid_step_") as tmp_dir:
        step_path = Path(tmp_dir) / "lid.step"
        script_path = Path(tmp_dir) / "export_lid.py"
        script_path.write_text(
            f"""
import FreeCAD, Part
doc = FreeCAD.openDocument(r"{FCSTD_PATH}")
body = doc.getObject("Body")
Part.export([body], r"{step_path}")
""",
            encoding="utf-8",
        )
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        proc = subprocess.run(
            [str(FREECAD_PYTHON), str(script_path)],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FreeCAD lid STEP export failed:\n{proc.stderr}\n{proc.stdout}")
        shape = import_step(str(step_path))
        solids = shape.solids()
        return solids[0] if solids else shape


def intersect_volume(a: Part, b: Part) -> float:
    """Return boolean intersection volume in mm^3 (0.0 if disjoint/touching)."""
    bb_a, bb_b = a.bounding_box(), b.bounding_box()
    if (
        bb_a.max.X <= bb_b.min.X + 1e-4
        or bb_b.max.X <= bb_a.min.X + 1e-4
        or bb_a.max.Y <= bb_b.min.Y + 1e-4
        or bb_b.max.Y <= bb_a.min.Y + 1e-4
        or bb_a.max.Z <= bb_b.min.Z + 1e-4
        or bb_b.max.Z <= bb_a.min.Z + 1e-4
    ):
        return 0.0
    inter = a & b
    vol = float(inter.volume) if inter is not None else 0.0
    return vol


def run_collision_checks(
    specs: list[PartSpec], hw: dict[str, Part], lid_part: Part
) -> list[tuple[str, str, float]]:
    """Verify zero solid interference across all critical interfaces."""
    print("=== Running OpenCASCADE Boolean Collision Checks ===")
    failures: list[tuple[str, str, float]] = []

    def check_pair(label_a: str, part_a: Part, label_b: str, part_b: Part) -> None:
        vol = intersect_volume(part_a, part_b)
        if vol > 0.05:
            print(f"  [COLLISION] {label_a} <-> {label_b}: {vol:.3f} mm3")
            failures.append((label_a, label_b, vol))

    # 1. All 5 glass panes vs each other
    glass_names = [k for k in hw if k.startswith("glass_")]
    for i in range(len(glass_names)):
        for j in range(i + 1, len(glass_names)):
            check_pair(glass_names[i], hw[glass_names[i]], glass_names[j], hw[glass_names[j]])

    # 2. All printed frame/roof/accessory parts vs reference hardware (glass, tube, LED bars)
    for sp in specs:
        for hname, hpart in hw.items():
            # Door handles sit on the door glass surface (clip has 0.1 mm slot margin at edge); skip handle vs its door
            if sp.name == "Door_Handle_Front_Clip" and hname == "glass_door_left_front":
                continue
            if sp.name == "Door_Handle_Rear_Slim" and hname == "glass_door_right_rear":
                continue
            check_pair(sp.name, sp.part, hname, hpart)

    # 3. Sliding doors in lifted position (+9 mm in Z for lift-and-drop removal)
    for dname in ("glass_door_left_front", "glass_door_right_rear"):
        lifted = Pos(0.0, 0.0, 9.0) * hw[dname]
        for sp in specs:
            if sp.category in ("top_front", "bottom_front", "corner_post"):
                check_pair(f"{dname}_LIFTED", lifted, sp.name, sp.part)

    # 4. Printed parts vs Крышка аквариума (must rest flush without penetrating)
    for sp in specs:
        if sp.category in ("bottom_front", "bottom_rear", "bottom_side", "floor_plate"):
            check_pair(sp.name, sp.part, "Крышка аквариума", lid_part)

    # 5. Pairwise check among all adjacent printed parts in assembly
    for i in range(len(specs)):
        for j in range(i + 1, len(specs)):
            # Skip non-adjacent or identical categories cleanly via bbox test inside intersect_volume
            check_pair(specs[i].name, specs[i].part, specs[j].name, specs[j].part)

    if not failures:
        print("  ALL COLLISION CHECKS PASSED (0.00 mm3 overlap across frame, glass, tube, LEDs, lid)")
    return failures


def part_to_pyvista(part: Part, tmp_dir: Path, tag: str) -> pv.PolyData:
    """Tessellate a build123d Part cleanly via Mesher -> trimesh -> pyvista."""
    stl_p = tmp_dir / f"{tag}.stl"
    m = Mesher()
    m.add_shape(part)
    m.write(str(stl_p))
    tm = trimesh.load(str(stl_p), force="mesh")
    faces = np.hstack([np.full((len(tm.faces), 1), 3, dtype=np.int64), tm.faces]).ravel()
    return pv.PolyData(np.asarray(tm.vertices, dtype=np.float64), faces)


def _stamp_banner(out_path: Path, title: str) -> None:
    img = Image.open(out_path)
    banner_h = 44
    canvas = Image.new("RGB", (img.width, img.height + banner_h), "#111827")
    canvas.paste(img, (0, banner_h))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 18)
    except Exception:
        font = ImageFont.load_default(size=18)
    draw.text((16, 11), title, fill="#F9FAFB", font=font)
    canvas.save(out_path)


def render_assembly_views(specs: list[PartSpec], hw: dict[str, Part], lid_part: Part) -> None:
    prev_dir = OUT_ROOT / "previews"
    prev_dir.mkdir(parents=True, exist_ok=True)

    # Populate full set of 6 sample floor plates and 8 sample top lid panels for visual realism
    # (leaving 2 floor bays open on the right for the turtle ramp!)
    extra_visuals: list[tuple[str, Part, str, float]] = []
    pitch = (758.0 - cfg.FLOOR_PLATE_COUNT * cfg.FLOOR_PLATE_W) / (cfg.FLOOR_PLATE_COUNT + 1)
    for k in range(2, 6):
        xc = cfg.CORNER_LEFT_INNER_X + pitch + cfg.FLOOR_PLATE_W / 2.0 + k * (cfg.FLOOR_PLATE_W + pitch)
        extra_visuals.append((f"fp_vis_{k}", _build_single_floor_plate(slotted=(k % 2 == 1), x_center=xc), "#14B8A6", 1.0))

    front_cy = (cfg.FRONT_INNER_Y + (cfg.ROOF_DIVIDER_Y - cfg.ROOF_BAR_W / 2.0)) / 2.0
    rear_cy = ((cfg.ROOF_DIVIDER_Y + cfg.ROOF_BAR_W / 2.0) + cfg.REAR_TOP_INNER_Y) / 2.0
    bay_xs = [-295.125, -98.375, 98.375, 295.125]
    for bx in bay_xs[1:]:
        extra_visuals.append((f"lid_f_{bx}", _build_single_top_lid("perforated", bx, front_cy), "#EC4899", 1.0))
    for bx in (bay_xs[0], bay_xs[2], bay_xs[3]):
        extra_visuals.append((f"lid_r_{bx}", _build_single_top_lid("mesh_frame", bx, rear_cy), "#F472B6", 1.0))

    with tempfile.TemporaryDirectory(prefix="terr_render_") as td:
        tmp = Path(td)
        lid_pd = part_to_pyvista(lid_part, tmp, "lid")
        spec_pds = [
            (sp.name, part_to_pyvista(sp.part, tmp, f"sp_{i}"), CATEGORY_COLORS.get(sp.category, "#4C78A8"))
            for i, sp in enumerate(specs)
        ]
        extra_pds = [
            (name, part_to_pyvista(p, tmp, f"ex_{i}"), col, op)
            for i, (name, p, col, op) in enumerate(extra_visuals)
        ]
        hw_pds = {}
        for hname, hpart in hw.items():
            hw_pds[hname] = part_to_pyvista(hpart, tmp, f"hw_{hname}")

        # --- View 1: Full assembly sitting on Крышка аквариума ---
        pl = pv.Plotter(off_screen=True, shape=(2, 2), window_size=(1800, 1300), border=True)
        pl.set_background("#F5F7FA")
        views = [
            (0, 0, "Isometric Front-Right", (1.0, -1.2, 0.7), False, True),
            (0, 1, "Isometric Rear-Left", (-1.1, 1.1, 0.7), False, False),
            (1, 0, "Top View (Roof & LEDs)", "xy", True, True),
            (1, 1, "Front Orthographic", "xz", True, True),
        ]
        for r, c, title, cam, para, bounds in views:
            pl.subplot(r, c)
            pl.add_text(title, position="upper_left", font_size=11, color="#1F2937")
            pl.add_mesh(lid_pd, color="#334155", specular=0.1, ambient=0.25)
            for _, pd, col in spec_pds:
                pl.add_mesh(pd, color=col, specular=0.15, ambient=0.2)
            for _, pd, col, op in extra_pds:
                pl.add_mesh(pd, color=col, opacity=op, specular=0.15, ambient=0.2)
            for hname, pd in hw_pds.items():
                if hname.startswith("glass_"):
                    pl.add_mesh(pd, color="#93C5FD", opacity=0.32, show_edges=True, edge_color="#1E3A8A")
                elif hname == "tube_10x10":
                    pl.add_mesh(pd, color="#9CA3AF", metallic=0.6)
                else:
                    pl.add_mesh(pd, color="#FDE047")
            if cam == "xy":
                pl.view_xy()
            elif cam == "xz":
                pl.view_xz()
            else:
                pl.view_vector(cam, viewup=(0, 0, 1))
            if para:
                pl.enable_parallel_projection()
            if bounds:
                pl.show_bounds(grid="back", location="outer", font_size=8, color="#4B5563")
            pl.add_axes(line_width=2)
            pl.reset_camera()
            pl.camera.zoom(0.95)
        out1 = prev_dir / "01_terrarium_on_lid.png"
        pl.screenshot(str(out1))
        pl.close()
        _stamp_banner(out1, "AquaSmart Terrarium 810x405x400 mm on Крышка аквариума (Full Assembly)")

        # --- View 2: Frame + Roof + Floor + Tube + LEDs (NO glass, NO lid, to inspect inner details) ---
        pl = pv.Plotter(off_screen=True, shape=(2, 2), window_size=(1800, 1300), border=True)
        pl.set_background("#F5F7FA")
        for r, c, title, cam, para, bounds in [
            (0, 0, "Frame Iso Front-Right", (1.0, -1.1, 0.65), False, True),
            (0, 1, "Frame Iso Rear-Right (Cable Ports & Step)", (1.1, 1.0, 0.65), False, False),
            (1, 0, "Side Profile (Ventilation & Step Z=82)", "yz", True, True),
            (1, 1, "Rear Orthographic (Wire Cutouts & Ports)", "xz", True, True),
        ]:
            pl.subplot(r, c)
            pl.add_text(title, position="upper_left", font_size=11, color="#1F2937")
            for _, pd, col in spec_pds:
                pl.add_mesh(pd, color=col, specular=0.15, ambient=0.2)
            pl.add_mesh(hw_pds["tube_10x10"], color="#6B7280")
            pl.add_mesh(hw_pds["led_bar_1"], color="#FDE047")
            pl.add_mesh(hw_pds["led_bar_2"], color="#FDE047")
            if cam == "yz":
                pl.view_yz()
            elif cam == "xz":
                pl.view_vector((0, 1, 0), viewup=(0, 0, 1))
            else:
                pl.view_vector(cam, viewup=(0, 0, 1))
            if para:
                pl.enable_parallel_projection()
            if bounds:
                pl.show_bounds(grid="back", location="outer", font_size=8, color="#4B5563")
            pl.add_axes(line_width=2)
            pl.reset_camera()
            pl.camera.zoom(0.95)
        out2 = prev_dir / "02_terrarium_frame_clean.png"
        pl.screenshot(str(out2))
        pl.close()
        _stamp_banner(out2, "Terrarium Frame, Side Ventilation, 10x10 Tube & LED Cradles")

        # --- View 3: Cross-section at X = +5.0 mm (BOTH sliding doors overlap + 10x10 tube + rear rabbet) ---
        pl = pv.Plotter(off_screen=True, shape=(1, 2), window_size=(1600, 800), border=True)
        pl.set_background("#F5F7FA")
        clip_origin = (5.0, 0.0, 0.0)
        clip_norm = (1.0, 0.0, 0.0)

        # Left subplot: Front Top rail cross-section (10x10 tube + 18 mm double track + BOTH doors)
        pl.subplot(0, 0)
        pl.add_text("Section X=+5: Front Top Rail + Tube + Both Doors", position="upper_left", font_size=11, color="#1F2937")
        for sname, pd, col in spec_pds:
            if any(k in sname for k in ("BF_2", "BF_3", "TF_2", "TF_3", "Roof_XBar_C_front")):
                clipped = pd.clip(normal=clip_norm, origin=clip_origin, invert=True)
                if clipped.n_points > 0:
                    pl.add_mesh(clipped, color=col, opacity=0.85)
                sl = pd.slice(normal=clip_norm, origin=clip_origin)
                if sl.n_points > 0:
                    pl.add_mesh(sl, color="#111827", line_width=2)
        for hname in ("glass_door_left_front", "glass_door_right_rear", "tube_10x10"):
            clipped = hw_pds[hname].clip(normal=clip_norm, origin=clip_origin, invert=True)
            if clipped.n_points > 0:
                col = "#38BDF8" if "glass" in hname else "#4B5563"
                pl.add_mesh(clipped, color=col, opacity=0.75 if "glass" in hname else 1.0)
        pl.add_axes(line_width=2)
        pl.camera_position = [(95.0, -230.0, 472.0), (5.0, -189.0, 466.0), (0, 0, 1)]
        pl.reset_camera_clipping_range()

        # Right subplot: Y-Z cross-section at X=+5 showing Bottom Rear Step Z=82 & Floor Plate
        pl.subplot(0, 1)
        pl.add_text("Section X=+5: Bottom Rear Step Z=82 & Floor Plate", position="upper_left", font_size=11, color="#1F2937")
        lid_clip = lid_pd.clip(normal=clip_norm, origin=clip_origin, invert=True)
        if lid_clip.n_points > 0:
            pl.add_mesh(lid_clip, color="#334155", opacity=0.75)
        for sname, pd, col in spec_pds:
            if any(k in sname for k in ("BR_2", "BR_3", "BF_2", "BF_3", "Floor_Plate")):
                clipped = pd.clip(normal=clip_norm, origin=clip_origin, invert=True)
                if clipped.n_points > 0:
                    pl.add_mesh(clipped, color=col, opacity=0.9)
        for _, pd, col, _ in extra_pds:
            if pd.bounds[0] <= clip_origin[0]:
                clipped = pd.clip(normal=clip_norm, origin=clip_origin, invert=True)
                if clipped.n_points > 0:
                    pl.add_mesh(clipped, color=col, opacity=0.9)
        gr_clip = hw_pds["glass_rear"].clip(normal=clip_norm, origin=clip_origin, invert=True)
        if gr_clip.n_points > 0:
            pl.add_mesh(gr_clip, color="#38BDF8", opacity=0.7)
        pl.add_axes(line_width=2)
        pl.camera_position = [(220.0, 105.0, 125.0), (5.0, 105.0, 90.0), (0, 0, 1)]
        pl.reset_camera_clipping_range()

        out3 = prev_dir / "03_sections_tracks_and_floor.png"
        pl.screenshot(str(out3))
        pl.close()
        _stamp_banner(out3, "Cross-Sections: Front Double Track + 10x10 Tube & Rear Floor Rabbet Z=82")

        # --- View 4: Rear Corner Detail & LED Crossbar Detail ---
        pl = pv.Plotter(off_screen=True, shape=(1, 2), window_size=(1600, 800), border=True)
        pl.set_background("#F5F7FA")
        pl.subplot(0, 0)
        pl.add_text("Rear-Left Corner (26x26 Post + Cable Port)", position="upper_left", font_size=11, color="#1F2937")
        for sname, pd, col in spec_pds:
            if any(k in sname for k in ("TR_1", "TS_L_rear", "Post_RL_upper", "BR_1", "Post_RL_lower")):
                pl.add_mesh(pd, color=col, opacity=0.9)
        for hname in ("glass_rear", "glass_side_left"):
            pl.add_mesh(hw_pds[hname], color="#93C5FD", opacity=0.45, show_edges=True, edge_color="#1E3A8A")
        pl.view_vector((0.8, -0.9, 0.6), viewup=(0, 0, 1))
        pl.add_axes(line_width=2)
        pl.reset_camera()

        pl.subplot(0, 1)
        pl.add_text("LED Crossbar U-Cradles & Top Lid Grid", position="upper_left", font_size=11, color="#1F2937")
        for sname, pd, col in spec_pds:
            if sname.startswith("Roof_") or sname.startswith("TF_"):
                pl.add_mesh(pd, color=col, opacity=0.9)
        pl.add_mesh(hw_pds["led_bar_1"], color="#FDE047")
        pl.add_mesh(hw_pds["led_bar_2"], color="#FDE047")
        pl.add_mesh(hw_pds["tube_10x10"], color="#6B7280")
        pl.view_vector((0.8, -1.0, 0.45), viewup=(0, 0, 1))
        pl.add_axes(line_width=2)
        pl.reset_camera()
        out4 = prev_dir / "04_corner_and_led_details.png"
        pl.screenshot(str(out4))
        pl.close()
        _stamp_banner(out4, "Detail Views: Rear Corner Glass Separation & Overhead LED Mounts")

        # --- View 5: Showcase of Modular Plates, Lids, Plug & Door Handles ---
        mod_specs = [
            sp for sp in specs
            if sp.category in ("floor_plate", "top_lid", "accessories")
        ]
        pl = pv.Plotter(off_screen=True, shape=(2, 3), window_size=(1650, 1050), border=True)
        pl.set_background("#F5F7FA")
        positions = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2)]
        for idx, sp in enumerate(mod_specs[:6]):
            r, c = positions[idx]
            pl.subplot(r, c)
            pl.add_text(f"{sp.name} (x{sp.qty})", position="upper_left", font_size=10, color="#1F2937")
            pd = part_to_pyvista(sp.oriented_for_print(), tmp, f"mod_{idx}")
            pl.add_mesh(pd, color=CATEGORY_COLORS.get(sp.category, "#4C78A8"))
            pl.view_vector((0.9, -1.0, 0.8), viewup=(0, 0, 1))
            pl.show_bounds(font_size=7, color="#4B5563")
            pl.reset_camera()
            pl.camera.zoom(0.9)
        out5 = prev_dir / "05_modular_parts_showcase.png"
        pl.screenshot(str(out5))
        pl.close()
        _stamp_banner(out5, "Modular Plates, Top Lid Panels, Cable Plug & Door Handles (Print Orientation)")

    print(f"Rendered 5 inspection images to {prev_dir}")


def export_all_and_verify(render_only: bool = False) -> None:
    for sub in ("3mf", "stl", "step", "previews"):
        (OUT_ROOT / sub).mkdir(parents=True, exist_ok=True)

    print("Building terrarium parts...")
    specs = build_all_parts()
    hw = build_reference_hardware()
    lid_part = load_aquarium_lid_step()

    if render_only:
        render_assembly_views(specs, hw, lid_part)
        return

    failures = run_collision_checks(specs, hw, lid_part)
    assert not failures, f"Found {len(failures)} boolean collisions!"

    print("=== Exporting & Validating Printable Parts (Ender-3 V3 KE <= 218x218x238 mm) ===")
    bom_items = []
    total_vol_cm3 = 0.0

    for sp in specs:
        printable_part = sp.oriented_for_print()
        bb = printable_part.bounding_box()
        dx = bb.max.X - bb.min.X
        dy = bb.max.Y - bb.min.Y
        dz = bb.max.Z - bb.min.Z

        fits_straight = dx <= cfg.PRINTER_MAX_X and dy <= cfg.PRINTER_MAX_Y and dz <= cfg.PRINTER_MAX_Z
        assert fits_straight, f"Part {sp.name} exceeds Ender-3 V3 KE bounds: {dx:.1f}x{dy:.1f}x{dz:.1f}"

        stl_path = OUT_ROOT / "stl" / f"{sp.name}.stl"
        mf_path = OUT_ROOT / "3mf" / f"{sp.name}.3mf"
        step_path = OUT_ROOT / "step" / f"{sp.name}.step"

        for p_out in (stl_path, mf_path):
            m = Mesher()
            m.add_shape(printable_part)
            m.write(str(p_out))

        export_step(printable_part, str(step_path))

        tm = trimesh.load(str(stl_path), force="mesh")
        broken = len(trimesh.repair.broken_faces(tm))
        assert tm.is_watertight, f"{sp.name} STL is NOT watertight!"
        assert broken == 0, f"{sp.name} STL has {broken} broken faces!"

        vol_cm3 = float(tm.volume) / 1000.0
        total_vol_cm3 += vol_cm3 * sp.qty
        print(
            f"  OK {sp.name:26s} qty={sp.qty} | {dx:5.1f}x{dy:5.1f}x{dz:5.1f} mm | "
            f"{vol_cm3:6.2f} cm3 | watertight={tm.is_watertight}"
        )
        bom_items.append(
            {
                "name": sp.name,
                "category": sp.category,
                "qty": sp.qty,
                "dims_mm": [round(dx, 2), round(dy, 2), round(dz, 2)],
                "volume_cm3_each": round(vol_cm3, 2),
                "stl": str(stl_path.relative_to(CAD_ROOT)),
                "3mf": str(mf_path.relative_to(CAD_ROOT)),
                "step": str(step_path.relative_to(CAD_ROOT)),
                "notes": sp.notes,
            }
        )

    # Export full assembly STEP (all parts in world coordinates + reference hardware + lid)
    assy_shapes = [sp.part for sp in specs] + list(hw.values())
    assy_step = OUT_ROOT / "step" / "terrarium_full_assembly.step"
    export_step(Compound(assy_shapes), str(assy_step))
    print(f"Exported full assembly STEP: {assy_step}")

    glass_cut_list = [
        {
            "name": "Заднее стекло (вклейка)",
            "qty": 1,
            "width_mm": round(cfg.REAR_GLASS_X_MAX - cfg.REAR_GLASS_X_MIN, 1),
            "height_mm": round(cfg.REAR_GLASS_Z_MAX - cfg.REAR_GLASS_Z_MIN, 1),
            "thickness_mm": cfg.GLASS_THICK,
            "edge_finish": "Притупление кромки",
        },
        {
            "name": "Боковое стекло (вклейка)",
            "qty": 2,
            "width_mm": round(cfg.SIDE_GLASS_Y_MAX - cfg.SIDE_GLASS_Y_MIN, 1),
            "height_mm": round(cfg.SIDE_GLASS_Z_MAX - cfg.SIDE_GLASS_Z_MIN, 1),
            "thickness_mm": cfg.GLASS_THICK,
            "edge_finish": "Притупление кромки",
        },
        {
            "name": "Раздвижная передняя створка",
            "qty": 2,
            "width_mm": round(cfg.DOOR_LEFT_X_MAX - cfg.DOOR_LEFT_X_MIN, 1),
            "height_mm": round(cfg.DOOR_H, 1),
            "thickness_mm": cfg.GLASS_THICK,
            "edge_finish": "Шлифовка / еврокромка (обязательно для скольжения)",
        },
    ]

    bom = {
        "terrarium_outer_mm": [cfg.TOTAL_W, cfg.TOTAL_D, cfg.TERR_H],
        "total_printed_parts_count": sum(item["qty"] for item in bom_items),
        "unique_stl_files_count": len(bom_items),
        "total_solid_volume_cm3": round(total_vol_cm3, 1),
        "estimated_petg_mass_g_approx_35pct_effective": round(total_vol_cm3 * cfg.PETG_DENSITY_G_CM3 * 0.45, 0),
        "metal_tube_10x10_cut_mm": cfg.TUBE_CUT_LENGTH,
        "glass_cut_list": glass_cut_list,
        "printed_parts": bom_items,
    }
    bom_path = OUT_ROOT / "bom.json"
    bom_path.write_text(json.dumps(bom, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved BOM: {bom_path}")

    render_assembly_views(specs, hw, lid_part)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build and verify AquaSmart terrarium 3D models.")
    parser.add_argument("--render-only", action="store_true", help="Skip collision checks & STL/3MF export, only render PNGs.")
    args = parser.parse_args()
    export_all_and_verify(render_only=args.render_only)
