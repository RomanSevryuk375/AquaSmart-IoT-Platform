"""Multi-view 3D preview renderer and geometric inspector for CAD models.

Supports .stl, .3mf, .step/.stp (via build123d), and .FCStd (via FreeCAD 1.1 headless).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyvista as pv
import trimesh
from PIL import Image, ImageDraw, ImageFont

pv.OFF_SCREEN = True

FREECAD_PYTHON = Path(r"C:\Program Files\FreeCAD 1.1\bin\python.exe")

PALETTE = [
    "#4C78A8",  # steel blue
    "#F58518",  # amber orange
    "#54A24B",  # sage green
    "#E45756",  # coral red
    "#72B7B2",  # teal
    "#B279A2",  # muted purple
]

FREECAD_EXPORT_SCRIPT = r"""
import json
import os
import sys
import FreeCAD
import MeshPart

fcstd_path = sys.argv[1]
out_dir = sys.argv[2]
body_filter = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else None

doc = FreeCAD.openDocument(fcstd_path)
bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
if not bodies:
    bodies = [
        o for o in doc.Objects
        if hasattr(o, "Shape") and o.Shape and not o.Shape.isNull() and len(o.Shape.Solids) > 0
    ]

if body_filter:
    exact = [b for b in bodies if b.Name == body_filter or b.Label == body_filter]
    if not exact:
        low = body_filter.casefold()
        exact = [b for b in bodies if b.Name.casefold() == low or b.Label.casefold() == low]
    bodies = exact

if not bodies:
    raise RuntimeError(f"No matching bodies found in {fcstd_path} (filter={body_filter!r})")

manifest = []
for idx, body in enumerate(bodies):
    shape = body.Shape
    if shape is None or shape.isNull():
        continue
    stl_path = os.path.join(out_dir, f"body_{idx}.stl")
    mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.2, AngularDeflection=0.2)
    mesh.write(stl_path)
    manifest.append({
        "name": body.Name,
        "label": body.Label,
        "stl": stl_path,
        "cad_volume_mm3": float(shape.Volume),
    })

manifest_path = os.path.join(out_dir, "manifest.json")
with open(manifest_path, "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2)
"""


@dataclass
class MeshEntry:
    name: str
    mesh: trimesh.Trimesh
    cad_volume_mm3: float | None = None


def _ensure_trimesh_list(loaded: trimesh.Trimesh | trimesh.Scene, fallback_name: str) -> list[MeshEntry]:
    if isinstance(loaded, trimesh.Trimesh):
        return [MeshEntry(name=fallback_name, mesh=loaded)]
    if isinstance(loaded, trimesh.Scene):
        entries: list[MeshEntry] = []
        for idx, node_name in enumerate(loaded.graph.nodes_geometry):
            transform, geom_name = loaded.graph[node_name]
            geom = loaded.geometry.get(geom_name)
            if not isinstance(geom, trimesh.Trimesh) or len(geom.faces) == 0:
                continue
            m = geom.copy()
            m.apply_transform(transform)
            label = geom_name if geom_name else f"{fallback_name}_{idx}"
            entries.append(MeshEntry(name=str(label), mesh=m))
        if not entries:
            for idx, m in enumerate(loaded.dump(concatenate=False)):
                if isinstance(m, trimesh.Trimesh) and len(m.faces) > 0:
                    entries.append(MeshEntry(name=f"{fallback_name}_{idx}", mesh=m))
        return entries
    raise TypeError(f"Unsupported trimesh load result: {type(loaded)}")


def _load_step_meshes(path: Path, body_filter: str | None) -> list[MeshEntry]:
    from build123d import Mesher, import_step

    shape = import_step(str(path))
    solids = list(shape.solids()) if hasattr(shape, "solids") else []
    parts = solids if solids else [shape]
    entries: list[MeshEntry] = []
    with tempfile.TemporaryDirectory(prefix="step_preview_") as tmp_dir:
        for idx, part in enumerate(parts):
            name = getattr(part, "label", "") or f"solid_{idx}"
            if body_filter and body_filter.casefold() not in (name.casefold(), f"solid_{idx}"):
                continue
            stl_path = Path(tmp_dir) / f"part_{idx}.stl"
            mesher = Mesher()
            mesher.add_shape(part)
            mesher.write(str(stl_path))
            mesh = trimesh.load(str(stl_path), force="mesh")
            entries.append(MeshEntry(name=name, mesh=mesh, cad_volume_mm3=float(part.volume)))
    return entries


def _load_fcstd_meshes(path: Path, body_filter: str | None) -> list[MeshEntry]:
    if not FREECAD_PYTHON.exists():
        raise FileNotFoundError(f"FreeCAD Python not found at {FREECAD_PYTHON}")
    with tempfile.TemporaryDirectory(prefix="fc_preview_") as tmp_dir:
        script_path = Path(tmp_dir) / "export_fc.py"
        script_path.write_text(FREECAD_EXPORT_SCRIPT, encoding="utf-8")
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        cmd = [str(FREECAD_PYTHON), str(script_path), str(path), tmp_dir]
        if body_filter:
            cmd.append(body_filter)
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError(f"FreeCAD export failed:\n{proc.stderr}\n{proc.stdout}")
        manifest = json.loads((Path(tmp_dir) / "manifest.json").read_text(encoding="utf-8"))
        entries: list[MeshEntry] = []
        for item in manifest:
            mesh = trimesh.load(item["stl"], force="mesh")
            label = item["label"]
            name = item["name"]
            display = f"{name} ({label})" if label and label != name else name
            entries.append(
                MeshEntry(
                    name=display,
                    mesh=mesh,
                    cad_volume_mm3=item.get("cad_volume_mm3"),
                )
            )
        return entries


def load_meshes(input_path: Path, body_filter: str | None = None) -> list[MeshEntry]:
    suffix = input_path.suffix.lower()
    if suffix == ".fcstd":
        return _load_fcstd_meshes(input_path, body_filter)
    if suffix in (".step", ".stp"):
        return _load_step_meshes(input_path, body_filter)
    if suffix in (".stl", ".3mf", ".obj", ".ply"):
        loaded = trimesh.load(str(input_path))
        entries = _ensure_trimesh_list(loaded, input_path.stem)
        if body_filter:
            entries = [e for e in entries if body_filter.casefold() in e.name.casefold()]
        return entries
    raise ValueError(f"Unsupported file format: {suffix}")


def trimesh_to_pyvista(mesh: trimesh.Trimesh) -> pv.PolyData:
    faces = np.hstack([np.full((len(mesh.faces), 1), 3, dtype=np.int64), mesh.faces]).ravel()
    return pv.PolyData(np.asarray(mesh.vertices, dtype=np.float64), faces)


def print_geometric_report(entries: list[MeshEntry], source_path: Path) -> tuple[np.ndarray, np.ndarray]:
    print(f"=== Geometric Report: {source_path.name} ===")
    all_mins = []
    all_maxs = []
    for entry in entries:
        m = entry.mesh
        bmin, bmax = m.bounds
        dims = bmax - bmin
        all_mins.append(bmin)
        all_maxs.append(bmax)
        vol_cm3 = (abs(float(m.volume)) / 1000.0) if m.is_volume else (
            (entry.cad_volume_mm3 / 1000.0) if entry.cad_volume_mm3 is not None else float("nan")
        )
        print(
            f"  [{entry.name}] "
            f"X[{bmin[0]:.2f}..{bmax[0]:.2f}] ({dims[0]:.2f} mm), "
            f"Y[{bmin[1]:.2f}..{bmax[1]:.2f}] ({dims[1]:.2f} mm), "
            f"Z[{bmin[2]:.2f}..{bmax[2]:.2f}] ({dims[2]:.2f} mm) | "
            f"Vol={vol_cm3:.2f} cm3 | Tris={len(m.faces)} | Watertight={m.is_watertight}"
        )
    gmin = np.min(all_mins, axis=0)
    gmax = np.max(all_maxs, axis=0)
    gdims = gmax - gmin
    print(
        f"  [TOTAL] "
        f"X[{gmin[0]:.2f}..{gmax[0]:.2f}] ({gdims[0]:.2f} mm), "
        f"Y[{gmin[1]:.2f}..{gmax[1]:.2f}] ({gdims[1]:.2f} mm), "
        f"Z[{gmin[2]:.2f}..{gmax[2]:.2f}] ({gdims[2]:.2f} mm)"
    )
    return gmin, gmax


def render_multiview(
    entries: list[MeshEntry],
    out_path: Path,
    title: str,
    gmin: np.ndarray,
    gmax: np.ndarray,
) -> None:
    pv_meshes = [(e.name, trimesh_to_pyvista(e.mesh), PALETTE[i % len(PALETTE)]) for i, e in enumerate(entries)]
    dims = gmax - gmin
    side_is_xz = dims[0] >= dims[1]
    side_title = "Front Orthographic (X-Z)" if side_is_xz else "Side Orthographic (Y-Z)"

    plotter = pv.Plotter(off_screen=True, shape=(2, 2), window_size=(1600, 1200), border=True)
    plotter.set_background("#F5F7FA")

    views = [
        (0, 0, "Isometric (Front-Right)", "iso_fr", True, False),
        (0, 1, "Isometric (Back-Left)", "iso_bl", False, False),
        (1, 0, "Top Orthographic (X-Y)", "top", True, True),
        (1, 1, side_title, "side", True, True),
    ]

    for row, col, subtitle, kind, show_bounds, parallel in views:
        plotter.subplot(row, col)
        plotter.add_text(subtitle, position="upper_left", font_size=11, color="#1F2937")
        for _, pd, color in pv_meshes:
            plotter.add_mesh(
                pd,
                color=color,
                smooth_shading=False,
                show_edges=False,
                specular=0.15,
                diffuse=0.85,
                ambient=0.2,
            )
        if kind == "iso_fr":
            plotter.view_vector((1.0, -1.0, 0.75), viewup=(0.0, 0.0, 1.0))
        elif kind == "iso_bl":
            plotter.view_vector((-1.0, 1.0, 0.75), viewup=(0.0, 0.0, 1.0))
        elif kind == "top":
            plotter.view_xy()
        elif kind == "side":
            if side_is_xz:
                plotter.view_xz()
            else:
                plotter.view_yz()
        if parallel:
            plotter.enable_parallel_projection()
        if show_bounds:
            plotter.show_bounds(
                grid="back",
                location="outer",
                color="#4B5563",
                font_size=9,
                xtitle="X",
                ytitle="Y",
                ztitle="Z",
            )
        plotter.add_axes(line_width=2)
        plotter.reset_camera()
        plotter.camera.zoom(0.95)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    plotter.screenshot(str(out_path))
    plotter.close()

    # Stamp a clean header bar with title and overall dimensions
    img = Image.open(out_path)
    banner_h = 44
    canvas = Image.new("RGB", (img.width, img.height + banner_h), "#111827")
    canvas.paste(img, (0, banner_h))
    draw = ImageDraw.Draw(canvas)
    header = (
        f"{title}   |   "
        f"X: {dims[0]:.1f} mm   Y: {dims[1]:.1f} mm   Z: {dims[2]:.1f} mm   "
        f"({len(entries)} body/mesh)"
    )
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 18)
    except Exception:
        font = ImageFont.load_default(size=18)
    draw.text((16, 11), header, fill="#F9FAFB", font=font)
    canvas.save(out_path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render 2x2 CAD inspection preview and geometric stats.")
    parser.add_argument("input", type=Path, help="Input model (.stl, .3mf, .step, .stp, .FCStd)")
    parser.add_argument("--out", type=Path, required=True, help="Output PNG path")
    parser.add_argument("--body", type=str, default=None, help="Filter by body/mesh name or label")
    parser.add_argument("--title", type=str, default=None, help="Header title for PNG")
    args = parser.parse_args()

    input_path = args.input.resolve()
    if not input_path.exists():
        print(f"Input file not found: {input_path}", file=sys.stderr)
        return 1

    entries = load_meshes(input_path, args.body)
    if not entries:
        print("No geometry found to render.", file=sys.stderr)
        return 1

    gmin, gmax = print_geometric_report(entries, input_path)
    title = args.title or (f"{input_path.name} [{args.body}]" if args.body else input_path.name)
    render_multiview(entries, args.out.resolve(), title, gmin, gmax)
    print(f"Rendered: {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
