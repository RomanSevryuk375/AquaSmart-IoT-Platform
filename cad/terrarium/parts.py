"""Parametric 3D builders for every printable part and reference hardware in the terrarium."""

from __future__ import annotations

from dataclasses import dataclass

from build123d import (
    Align,
    Box,
    BuildPart,
    BuildSketch,
    Cylinder,
    Locations,
    Mode,
    Part,
    Plane,
    Pos,
    RectangleRounded,
    Rot,
    Solid,
    chamfer,
    extrude,
)

from terrarium import config as cfg


@dataclass
class PartSpec:
    """Printable or reference part with world-space geometry and print-bed orientation."""

    name: str
    part: Solid | Part
    qty: int = 1
    category: str = "frame"
    print_rot: tuple[float, float, float] = (0.0, 0.0, 0.0)
    notes: str = ""
    printable: bool = True

    def oriented_for_print(self) -> Solid | Part:
        rx, ry, rz = self.print_rot
        p = Rot(rx, ry, rz) * self.part
        bb = p.bounding_box()
        cx = (bb.min.X + bb.max.X) / 2.0
        cy = (bb.min.Y + bb.max.Y) / 2.0
        return Pos(-cx, -cy, -bb.min.Z) * p


def make_box_bounds(
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float
) -> Solid:
    """Create a box solid spanning exact world bounds [x0..x1] x [y0..y1] x [z0..z1] without builder context."""
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    if dx <= 0 or dy <= 0 or dz <= 0:
        raise ValueError(f"Invalid box bounds: X[{x0},{x1}] Y[{y0},{y1}] Z[{z0},{z1}]")
    return Pos(x0, y0, z0) * Solid.make_box(dx, dy, dz)


def make_cyl_z(cx: float, cy: float, z0: float, radius: float, height: float) -> Solid:
    """Create a Z-aligned cylinder without builder context."""
    return Pos(cx, cy, z0) * Solid.make_cylinder(radius, height)


def make_chamfered_tenon_x(
    x_seam: float, length: float, cy: float, cz: float, wy: float, hz: float, direction: int = 1
) -> Part:
    """Male tenon along X with 0.5 mm root overlap and chamfered tip."""
    overlap = 0.5
    with BuildPart() as bp:
        Box(length + overlap, wy, hz, align=(Align.MIN, Align.CENTER, Align.CENTER))
        tip_x = length + overlap
        tip_edges = bp.edges().filter_by(lambda e: abs(e.center().X - tip_x) < 0.05)
        chamfer(tip_edges, length=cfg.TENON_CHAMFER)
    p = bp.part
    if direction < 0:
        p = Rot(0, 0, 180) * p
        return Pos(x_seam + overlap, cy, cz) * p
    return Pos(x_seam - overlap, cy, cz) * p


def make_mortise_x(
    x_seam: float, length: float, cy: float, cz: float, wy: float, hz: float, direction: int = 1
) -> Solid:
    """Female mortise pocket along X with 0.2 mm/side clearance and 0.8 mm end clearance."""
    depth = length + 0.8
    w = wy + 2.0 * cfg.JOINT_CLEAR
    h = hz + 2.0 * cfg.JOINT_CLEAR
    if direction > 0:
        return make_box_bounds(
            x_seam - 0.5, x_seam + depth, cy - w / 2.0, cy + w / 2.0, cz - h / 2.0, cz + h / 2.0
        )
    return make_box_bounds(
        x_seam - depth, x_seam + 0.5, cy - w / 2.0, cy + w / 2.0, cz - h / 2.0, cz + h / 2.0
    )


def make_chamfered_tenon_y(
    y_seam: float, length: float, cx: float, cz: float, wx: float, hz: float, direction: int = 1
) -> Part:
    """Male tenon along Y with 0.5 mm root overlap and chamfered tip."""
    overlap = 0.5
    with BuildPart() as bp:
        Box(wx, length + overlap, hz, align=(Align.CENTER, Align.MIN, Align.CENTER))
        tip_y = length + overlap
        tip_edges = bp.edges().filter_by(lambda e: abs(e.center().Y - tip_y) < 0.05)
        chamfer(tip_edges, length=cfg.TENON_CHAMFER)
    p = bp.part
    if direction < 0:
        p = Rot(0, 0, 180) * p
        return Pos(cx, y_seam + overlap, cz) * p
    return Pos(cx, y_seam - overlap, cz) * p


def make_mortise_y(
    y_seam: float, length: float, cx: float, cz: float, wx: float, hz: float, direction: int = 1
) -> Solid:
    """Female mortise pocket along Y."""
    depth = length + 0.8
    w = wx + 2.0 * cfg.JOINT_CLEAR
    h = hz + 2.0 * cfg.JOINT_CLEAR
    if direction > 0:
        return make_box_bounds(
            cx - w / 2.0, cx + w / 2.0, y_seam - 0.5, y_seam + depth, cz - h / 2.0, cz + h / 2.0
        )
    return make_box_bounds(
        cx - w / 2.0, cx + w / 2.0, y_seam - depth, y_seam + 0.5, cz - h / 2.0, cz + h / 2.0
    )


def make_chamfered_tenon_z(
    z_seam: float, length: float, cx: float, cy: float, wx: float, dy: float, direction: int = 1
) -> Part:
    """Male tenon along Z with 0.5 mm root overlap and chamfered tip."""
    overlap = 0.5
    with BuildPart() as bp:
        Box(wx, dy, length + overlap, align=(Align.CENTER, Align.CENTER, Align.MIN))
        tip_z = length + overlap
        tip_edges = bp.edges().filter_by(lambda e: abs(e.center().Z - tip_z) < 0.05)
        chamfer(tip_edges, length=cfg.TENON_CHAMFER)
    p = bp.part
    if direction < 0:
        p = Rot(180, 0, 0) * p
        return Pos(cx, cy, z_seam + overlap) * p
    return Pos(cx, cy, z_seam - overlap) * p


def make_mortise_z(
    z_seam: float, length: float, cx: float, cy: float, wx: float, dy: float, direction: int = 1
) -> Solid:
    """Female mortise pocket along Z."""
    depth = length + 0.8
    w = wx + 2.0 * cfg.JOINT_CLEAR
    d = dy + 2.0 * cfg.JOINT_CLEAR
    if direction > 0:
        return make_box_bounds(
            cx - w / 2.0, cx + w / 2.0, cy - d / 2.0, cy + d / 2.0, z_seam - 0.5, z_seam + depth
        )
    return make_box_bounds(
        cx - w / 2.0, cx + w / 2.0, cy - d / 2.0, cy + d / 2.0, z_seam - depth, z_seam + 0.5
    )


def make_vent_cutter_x(x0: float, x1: float, y_centers: list[float], z_mid: float) -> Part:
    """Stadium-slot cutter extending beyond [x0..x1] along X for side ventilation."""
    thickness = (x1 - x0) + 6.0
    x_start = x0 - 3.0
    with BuildPart() as bp:
        with BuildSketch(Plane.YZ.offset(x_start)):
            with Locations(*[(yc, z_mid) for yc in y_centers]):
                RectangleRounded(cfg.VENT_SLOT_W, cfg.VENT_SLOT_H, radius=2.15)
        extrude(amount=thickness)
    return bp.part


def _vent_y_centers(half_side: str) -> list[float]:
    ys = []
    y = 18.0
    while y <= 156.0:
        ys.append(-y if half_side == "front" else y)
        y += cfg.VENT_PITCH
    return sorted(ys)


# ---------------------------------------------------------------------------
# 1. Bottom Front Rail (4 segments)
# ---------------------------------------------------------------------------
def build_bottom_front_segments() -> list[PartSpec]:
    specs: list[PartSpec] = []
    splits = cfg.LONG_RAIL_SPLITS_X
    names = ["BF_1_left", "BF_2_midL", "BF_3_midR", "BF_4_right"]
    tenon_len = 10.0

    for idx, name in enumerate(names):
        x0, x1 = splits[idx], splits[idx + 1]
        part = make_box_bounds(
            x0, x1, cfg.Y_MIN, cfg.FRONT_INNER_Y, cfg.Z_BASE, cfg.Z_BOT_RAIL_TOP
        )

        # Double sliding tracks Z[106..112.5] across X[-383..+383]
        tx0 = max(x0 - 0.5, cfg.CORNER_LEFT_INNER_X - cfg.SLIDE_POST_BUMPER_DEPTH)
        tx1 = min(x1 + 0.5, cfg.CORNER_RIGHT_INNER_X + cfg.SLIDE_POST_BUMPER_DEPTH)
        if tx1 > tx0:
            for yc in (cfg.SLIDE_FRONT_Y_CENTER, cfg.SLIDE_REAR_Y_CENTER):
                part = part - make_box_bounds(
                    tx0,
                    tx1,
                    yc - cfg.SLIDE_SLOT_W / 2.0,
                    yc + cfg.SLIDE_SLOT_W / 2.0,
                    cfg.Z_BOT_RAIL_TOP - cfg.SLIDE_BOT_DEPTH,
                    cfg.Z_BOT_RAIL_TOP + 1.0,
                )

        # Seam tenon/mortise along X
        if idx < 3:
            part = part + make_chamfered_tenon_x(
                x1, tenon_len, -189.5, 96.5, 12.0, 10.0, direction=1
            )
        if idx > 0:
            part = part - make_mortise_x(
                x0, tenon_len, -189.5, 96.5, 12.0, 10.0, direction=1
            )

        # Vertical corner tenons protruding UP (+Z) into lower corner posts + side rail mortise
        if idx == 0:
            part = part + make_chamfered_tenon_z(
                cfg.Z_BOT_RAIL_TOP, 10.0, -388.0, -194.0, 8.0, 8.0, direction=1
            )
            part = part - make_mortise_y(
                cfg.FRONT_INNER_Y, 8.0, -cfg.SIDE_GLASS_X_CENTER, 93.0, 10.0, 8.0, direction=-1
            )
        if idx == 3:
            part = part + make_chamfered_tenon_z(
                cfg.Z_BOT_RAIL_TOP, 10.0, 388.0, -194.0, 8.0, 8.0, direction=1
            )
            part = part - make_mortise_y(
                cfg.FRONT_INNER_Y, 8.0, cfg.SIDE_GLASS_X_CENTER, 93.0, 10.0, 8.0, direction=-1
            )

        specs.append(
            PartSpec(
                name=name,
                part=part,
                category="bottom_front",
                print_rot=(0.0, 0.0, 0.0),
                notes="Нижняя передняя рельса (двойной паз 4.8x6 мм)",
            )
        )
    return specs


# ---------------------------------------------------------------------------
# 2. Bottom Rear Rail (4 segments)
# ---------------------------------------------------------------------------
def build_bottom_rear_segments() -> list[PartSpec]:
    specs: list[PartSpec] = []
    splits = cfg.LONG_RAIL_SPLITS_X
    names = ["BR_1_left", "BR_2_midL", "BR_3_midR", "BR_4_right"]
    tenon_len = 10.0

    for idx, name in enumerate(names):
        x0, x1 = splits[idx], splits[idx + 1]
        part = make_box_bounds(
            x0, x1, cfg.REAR_BOT_INNER_Y, cfg.Y_MAX, cfg.Z_BASE, cfg.Z_BOT_RAIL_TOP
        )
        # Corner widening Y[176.5..184] on end segments
        if idx == 0:
            part = part + make_box_bounds(
                cfg.X_MIN,
                cfg.CORNER_LEFT_INNER_X,
                cfg.REAR_CORNER_INNER_Y,
                cfg.REAR_BOT_INNER_Y + 0.2,
                cfg.Z_BASE,
                cfg.Z_BOT_RAIL_TOP,
            )
        if idx == 3:
            part = part + make_box_bounds(
                cfg.CORNER_RIGHT_INNER_X,
                cfg.X_MAX,
                cfg.REAR_CORNER_INNER_Y,
                cfg.REAR_BOT_INNER_Y + 0.2,
                cfg.Z_BASE,
                cfg.Z_BOT_RAIL_TOP,
            )

        # Stepped drop to Z=82 inside lid rabbet (X[-401..401], Y[184..198.5]), bridging wire cutouts
        rx0 = max(x0, -401.0)
        rx1 = min(x1, 401.0)
        drop_spans = [(rx0, rx1)]
        for cx0, cx1 in cfg.LID_WIRE_CUTOUTS_X:
            next_spans = []
            for sx0, sx1 in drop_spans:
                if cx1 <= sx0 or cx0 >= sx1:
                    next_spans.append((sx0, sx1))
                else:
                    if sx0 < cx0:
                        next_spans.append((sx0, cx0))
                    if cx1 < sx1:
                        next_spans.append((cx1, sx1))
            drop_spans = next_spans

        for sx0, sx1 in drop_spans:
            if sx1 > sx0 + 0.1:
                part = part + make_box_bounds(
                    sx0, sx1, cfg.REAR_BOT_INNER_Y, 198.5, cfg.Z_RABBET, cfg.Z_BASE + 0.2
                )

        # Inner floor-plate shelf across X[-379..+379], Y[176.5..184.0], Z[77..82] (strictly Y<=184.0!)
        fx0 = max(x0, cfg.CORNER_LEFT_INNER_X)
        fx1 = min(x1, cfg.CORNER_RIGHT_INNER_X)
        if fx1 > fx0:
            part = part + make_box_bounds(
                fx0,
                fx1,
                cfg.FLOOR_SHELF_Y_MIN,
                cfg.FLOOR_SHELF_Y_MAX,
                cfg.FLOOR_SHELF_Z_MIN,
                cfg.FLOOR_SHELF_Z_MAX,
            )
            # Connect shelf cleanly to Z=87+ beam on Y[183.2..184.0] (behind plates Y<=183.0, inside Крышка Y<=184.0)
            part = part + make_box_bounds(
                fx0,
                fx1,
                183.2,
                cfg.FLOOR_SHELF_Y_MAX + 0.2,
                cfg.Z_RABBET,
                cfg.Z_BASE + 0.5,
            )
            # Note: at Z[82..87], Крышка is ALREADY cut down to Z=82 on Y[20.5..199.0] across X[-401.5..401.5]!
            # So Y[184.0..184.2] at Z[82..87] has ZERO overlap with Крышка!

        # Rear glued glass slot Y[190.65..195.85], Z[103..112], X[-388..+388]
        gx0 = max(x0 - 0.5, cfg.CORNER_LEFT_INNER_X - cfg.GLUED_SLOT_DEPTH)
        gx1 = min(x1 + 0.5, cfg.CORNER_RIGHT_INNER_X + cfg.GLUED_SLOT_DEPTH)
        if gx1 > gx0:
            part = part - make_box_bounds(
                gx0,
                gx1,
                cfg.REAR_GLASS_Y_CENTER - cfg.GLUED_SLOT_W / 2.0,
                cfg.REAR_GLASS_Y_CENTER + cfg.GLUED_SLOT_W / 2.0,
                cfg.Z_BOT_RAIL_TOP - cfg.GLUED_SLOT_DEPTH,
                cfg.Z_BOT_RAIL_TOP + 1.0,
            )

        # Seam tenons/mortises
        if idx < 3:
            part = part + make_chamfered_tenon_x(
                x1, tenon_len, cfg.REAR_GLASS_Y_CENTER, 95.0, 8.0, 9.0, direction=1
            )
        if idx > 0:
            part = part - make_mortise_x(
                x0, tenon_len, cfg.REAR_GLASS_Y_CENTER, 95.0, 8.0, 9.0, direction=1
            )

        # Vertical corner tenons (+Z) & side rail mortise
        if idx == 0:
            part = part + make_chamfered_tenon_z(
                cfg.Z_BOT_RAIL_TOP, 10.0, -396.5, 194.5, 8.0, 8.0, direction=1
            )
            part = part - make_mortise_y(
                cfg.REAR_CORNER_INNER_Y, 8.0, -cfg.SIDE_GLASS_X_CENTER, 93.0, 10.0, 8.0, direction=1
            )
        if idx == 3:
            part = part + make_chamfered_tenon_z(
                cfg.Z_BOT_RAIL_TOP, 10.0, 396.5, 194.5, 8.0, 8.0, direction=1
            )
            part = part - make_mortise_y(
                cfg.REAR_CORNER_INNER_Y, 8.0, cfg.SIDE_GLASS_X_CENTER, 93.0, 10.0, 8.0, direction=1
            )

        specs.append(
            PartSpec(
                name=name,
                part=part,
                category="bottom_rear",
                print_rot=(0.0, 0.0, 0.0),
                notes="Нижняя задняя балка (ступенька Z=82 + полка под пластины + паз 5.2x9 мм)",
            )
        )
    return specs


# ---------------------------------------------------------------------------
# 3. Bottom Side Rails (Left/Right x Front/Rear = 4 segments)
# ---------------------------------------------------------------------------
def build_bottom_side_segments() -> list[PartSpec]:
    specs: list[PartSpec] = []
    for side_label, sign, x0, x1 in (
        ("L", -1, cfg.X_MIN, cfg.SIDE_LEFT_INNER_X),
        ("R", 1, cfg.SIDE_RIGHT_INNER_X, cfg.X_MAX),
    ):
        glass_xc = sign * cfg.SIDE_GLASS_X_CENTER
        for half_label, y0, y1 in (
            ("front", cfg.FRONT_INNER_Y, cfg.SIDE_RAIL_SPLIT_Y),
            ("rear", cfg.SIDE_RAIL_SPLIT_Y, cfg.REAR_CORNER_INNER_Y),
        ):
            name = f"BS_{side_label}_{half_label}"
            part = make_box_bounds(x0, x1, y0, y1, cfg.Z_BASE, cfg.Z_BOT_SIDE_TOP)

            # Rear half: step down into Z=82 rabbet + fill 7.5 mm gap to X=±379 (flush with floor plates)
            if half_label == "rear":
                rx0 = -401.0 if sign < 0 else cfg.SIDE_RIGHT_INNER_X
                rx1 = cfg.SIDE_LEFT_INNER_X if sign < 0 else 401.0
                part = part + make_box_bounds(
                    rx0, rx1, 21.0, y1, cfg.Z_RABBET, cfg.Z_BASE + 0.2
                )
                lx0 = cfg.SIDE_LEFT_INNER_X - 0.2 if sign < 0 else cfg.CORNER_RIGHT_INNER_X
                lx1 = cfg.CORNER_LEFT_INNER_X if sign < 0 else cfg.SIDE_RIGHT_INNER_X + 0.2
                part = part + make_box_bounds(
                    lx0, lx1, 21.0, 176.0, cfg.Z_RABBET, cfg.Z_BASE
                )

            # Side glass slot X[±393.15..±398.35], Z[130..139]
            part = part - make_box_bounds(
                glass_xc - cfg.GLUED_SLOT_W / 2.0,
                glass_xc + cfg.GLUED_SLOT_W / 2.0,
                y0 - 0.5,
                y1 + 0.5,
                cfg.Z_BOT_SIDE_TOP - cfg.GLUED_SLOT_DEPTH,
                cfg.Z_BOT_SIDE_TOP + 1.0,
            )

            # Perforated ventilation band (Z[98..128], slot center Z=113)
            vent_ys = _vent_y_centers(half_label)
            part = part - make_vent_cutter_x(x0, x1, vent_ys, 113.0)

            # Center seam Y=0 & corner tenons
            if half_label == "front":
                part = part + make_chamfered_tenon_y(
                    cfg.SIDE_RAIL_SPLIT_Y, 10.0, glass_xc, 92.5, 8.0, 7.0, direction=1
                )
                part = part + make_chamfered_tenon_y(
                    cfg.SIDE_RAIL_SPLIT_Y, 10.0, glass_xc, 123.0, 8.0, 7.0, direction=1
                )
                part = part + make_chamfered_tenon_y(
                    cfg.FRONT_INNER_Y, 8.0, glass_xc, 93.0, 10.0, 8.0, direction=-1
                )
                part = part + make_chamfered_tenon_y(
                    cfg.FRONT_INNER_Y, 8.0, glass_xc, 121.0, 10.0, 8.0, direction=-1
                )
            else:
                part = part - make_mortise_y(
                    cfg.SIDE_RAIL_SPLIT_Y, 10.0, glass_xc, 92.5, 8.0, 7.0, direction=1
                )
                part = part - make_mortise_y(
                    cfg.SIDE_RAIL_SPLIT_Y, 10.0, glass_xc, 123.0, 8.0, 7.0, direction=1
                )
                part = part + make_chamfered_tenon_y(
                    cfg.REAR_CORNER_INNER_Y, 8.0, glass_xc, 93.0, 10.0, 8.0, direction=1
                )
                part = part + make_chamfered_tenon_y(
                    cfg.REAR_CORNER_INNER_Y, 8.0, glass_xc, 121.0, 10.0, 8.0, direction=1
                )

            specs.append(
                PartSpec(
                    name=name,
                    part=part,
                    category="bottom_side",
                    print_rot=(0.0, 0.0, 0.0),
                    notes="Нижняя боковая балка с вентиляцией (без жалюзи) и пазом 5.2x9 мм",
                )
            )
    return specs


# ---------------------------------------------------------------------------
# 4. Top Front Rail (4 segments, with 10x10 mm tube channel)
# ---------------------------------------------------------------------------
def build_top_front_segments() -> list[PartSpec]:
    specs: list[PartSpec] = []
    splits = cfg.LONG_RAIL_SPLITS_X
    names = ["TF_1_left", "TF_2_midL", "TF_3_midR", "TF_4_right"]
    tenon_len = 8.0

    for idx, name in enumerate(names):
        x0, x1 = splits[idx], splits[idx + 1]
        part = make_box_bounds(
            x0, x1, cfg.Y_MIN, cfg.FRONT_INNER_Y, cfg.Z_TOP_RAIL_BOT, cfg.Z_TOP
        )
        # Inward roof ledge Y[-176.5..-170.5], Z[477..482], X[-380..+380] (0.5 mm clear of Top Side ledge)
        lx0 = max(x0, -380.0)
        lx1 = min(x1, 380.0)
        if lx1 > lx0:
            part = part + make_box_bounds(
                lx0,
                lx1,
                cfg.FRONT_INNER_Y - 0.2,
                cfg.FRONT_INNER_Y + cfg.ROOF_LEDGE_DEPTH,
                cfg.ROOF_LEDGE_Z_MIN,
                cfg.ROOF_LEDGE_Z_MAX,
            )

        # Deep upper sliding tracks (4.8 mm x 18 mm, Z[451..469])
        tx0 = max(x0 - 0.5, cfg.CORNER_LEFT_INNER_X - cfg.SLIDE_POST_BUMPER_DEPTH)
        tx1 = min(x1 + 0.5, cfg.CORNER_RIGHT_INNER_X + cfg.SLIDE_POST_BUMPER_DEPTH)
        if tx1 > tx0:
            for yc in (cfg.SLIDE_FRONT_Y_CENTER, cfg.SLIDE_REAR_Y_CENTER):
                part = part - make_box_bounds(
                    tx0,
                    tx1,
                    yc - cfg.SLIDE_SLOT_W / 2.0,
                    yc + cfg.SLIDE_SLOT_W / 2.0,
                    cfg.Z_TOP_RAIL_BOT - 1.0,
                    cfg.Z_TOP_RAIL_BOT + cfg.SLIDE_TOP_DEPTH,
                )

        # 10.6 x 10.6 mm reinforcement tube channel across X[-393..+393]
        cx0 = max(x0 - 0.5, -cfg.TUBE_CAVITY_X_END)
        cx1 = min(x1 + 0.5, cfg.TUBE_CAVITY_X_END)
        if cx1 > cx0:
            half = cfg.TUBE_CH_SIZE / 2.0
            part = part - make_box_bounds(
                cx0,
                cx1,
                cfg.TUBE_CH_Y_CENTER - half,
                cfg.TUBE_CH_Y_CENTER + half,
                cfg.TUBE_CH_Z_MIN,
                cfg.TUBE_CH_Z_MAX,
            )
            for sy in (-1, 1):
                for sz in (0, 1):
                    ry = cfg.TUBE_CH_Y_CENTER + sy * (half - 0.1)
                    rz = cfg.TUBE_CH_Z_MIN + (0.1 if sz == 0 else cfg.TUBE_CH_SIZE - 0.1)
                    part = part - make_box_bounds(
                        cx0, cx1, ry - 0.55, ry + 0.55, rz - 0.55, rz + 0.55
                    )

        # Dual alignment keys at seams (clear of tube channel and tracks)
        key_ys = (-199.2, -179.8)
        if idx < 3:
            for ky in key_ys:
                part = part + make_chamfered_tenon_x(
                    x1, tenon_len, ky, 477.0, 3.0, 6.0, direction=1
                )
        if idx > 0:
            for ky in key_ys:
                part = part - make_mortise_x(
                    x0, tenon_len, ky, 477.0, 3.0, 6.0, direction=1
                )

        # Bottom corner mortise for Front Corner Post + side rail mortises
        if idx == 0:
            part = part - make_mortise_z(
                cfg.Z_TOP_RAIL_BOT, 10.0, -388.0, -194.0, 8.0, 8.0, direction=1
            )
            part = part - make_mortise_y(
                cfg.FRONT_INNER_Y, 8.0, -397.5, 457.0, 6.0, 8.0, direction=-1
            )
            part = part - make_mortise_y(
                cfg.FRONT_INNER_Y, 8.0, -397.5, 479.0, 6.0, 6.0, direction=-1
            )
        if idx == 3:
            part = part - make_mortise_z(
                cfg.Z_TOP_RAIL_BOT, 10.0, 388.0, -194.0, 8.0, 8.0, direction=1
            )
            part = part - make_mortise_y(
                cfg.FRONT_INNER_Y, 8.0, 397.5, 457.0, 6.0, 8.0, direction=-1
            )
            part = part - make_mortise_y(
                cfg.FRONT_INNER_Y, 8.0, 397.5, 479.0, 6.0, 6.0, direction=-1
            )

        specs.append(
            PartSpec(
                name=name,
                part=part,
                category="top_front",
                print_rot=(180.0, 0.0, 0.0),
                notes="Верхняя передняя балка (пазы 4.8x18 мм + канал под трубу 10x10 мм)",
            )
        )
    return specs


# ---------------------------------------------------------------------------
# 5. Top Rear Rail (4 segments, with 3x Ø10 mm slotted cable ports)
# ---------------------------------------------------------------------------
def build_top_rear_segments() -> list[PartSpec]:
    specs: list[PartSpec] = []
    splits = cfg.LONG_RAIL_SPLITS_X
    names = ["TR_1_left", "TR_2_midL", "TR_3_midR", "TR_4_right"]
    tenon_len = 10.0

    for idx, name in enumerate(names):
        x0, x1 = splits[idx], splits[idx + 1]
        part = make_box_bounds(
            x0, x1, cfg.REAR_CORNER_INNER_Y, cfg.Y_MAX, cfg.Z_TOP_RAIL_BOT, cfg.Z_TOP
        )
        ix0 = max(x0, cfg.CORNER_LEFT_INNER_X)
        ix1 = min(x1, cfg.CORNER_RIGHT_INNER_X)
        if ix1 > ix0:
            part = part + make_box_bounds(
                ix0,
                ix1,
                cfg.REAR_TOP_INNER_Y,
                cfg.REAR_CORNER_INNER_Y + 0.2,
                cfg.Z_TOP_RAIL_BOT,
                cfg.Z_TOP,
            )
            part = part + make_box_bounds(
                ix0,
                ix1,
                cfg.REAR_TOP_INNER_Y - cfg.ROOF_LEDGE_DEPTH,
                cfg.REAR_TOP_INNER_Y + 0.2,
                cfg.ROOF_LEDGE_Z_MIN,
                cfg.ROOF_LEDGE_Z_MAX,
            )

        # Rear glued glass slot Y[190.65..195.85], Z[451..460], X[-388..+388]
        gx0 = max(x0 - 0.5, cfg.CORNER_LEFT_INNER_X - cfg.GLUED_SLOT_DEPTH)
        gx1 = min(x1 + 0.5, cfg.CORNER_RIGHT_INNER_X + cfg.GLUED_SLOT_DEPTH)
        if gx1 > gx0:
            part = part - make_box_bounds(
                gx0,
                gx1,
                cfg.REAR_GLASS_Y_CENTER - cfg.GLUED_SLOT_W / 2.0,
                cfg.REAR_GLASS_Y_CENTER + cfg.GLUED_SLOT_W / 2.0,
                cfg.Z_TOP_RAIL_BOT - 1.0,
                cfg.Z_TOP_RAIL_BOT + cfg.GLUED_SLOT_DEPTH,
            )

        # Ø10.0 mm cable ports + 4.5 mm inner entry slot (at X = -364, 0, +364)
        for px in cfg.CABLE_PORT_XS:
            if x0 - 10.0 <= px <= x1 + 10.0:
                cyl = make_cyl_z(
                    px, cfg.CABLE_PORT_Y, cfg.Z_TOP_RAIL_BOT - 1.0, cfg.CABLE_PORT_DIA / 2.0, cfg.TOP_REAR_H + 2.0
                )
                slot = make_box_bounds(
                    px - cfg.CABLE_ENTRY_SLOT_W / 2.0,
                    px + cfg.CABLE_ENTRY_SLOT_W / 2.0,
                    cfg.REAR_TOP_INNER_Y - cfg.ROOF_LEDGE_DEPTH - 1.0,
                    cfg.CABLE_PORT_Y,
                    cfg.Z_TOP_RAIL_BOT - 1.0,
                    cfg.Z_TOP + 1.0,
                )
                part = part - cyl - slot

        # Seam tenon at Y=195.0, Z=473.0
        if idx < 3:
            part = part + make_chamfered_tenon_x(
                x1, tenon_len, 195.0, 473.0, 9.0, 12.0, direction=1
            )
        if idx > 0:
            part = part - make_mortise_x(
                x0, tenon_len, 195.0, 473.0, 9.0, 12.0, direction=1
            )

        # Corner vertical mortises + side rail mortises
        if idx == 0:
            part = part - make_mortise_z(
                cfg.Z_TOP_RAIL_BOT, 10.0, -396.5, 194.5, 8.0, 8.0, direction=1
            )
            part = part - make_mortise_y(
                cfg.REAR_CORNER_INNER_Y, 8.0, -397.5, 457.0, 6.0, 8.0, direction=1
            )
            part = part - make_mortise_y(
                cfg.REAR_CORNER_INNER_Y, 8.0, -397.5, 479.0, 6.0, 6.0, direction=1
            )
        if idx == 3:
            part = part - make_mortise_z(
                cfg.Z_TOP_RAIL_BOT, 10.0, 396.5, 194.5, 8.0, 8.0, direction=1
            )
            part = part - make_mortise_y(
                cfg.REAR_CORNER_INNER_Y, 8.0, 397.5, 457.0, 6.0, 8.0, direction=1
            )
            part = part - make_mortise_y(
                cfg.REAR_CORNER_INNER_Y, 8.0, 397.5, 479.0, 6.0, 6.0, direction=1
            )

        specs.append(
            PartSpec(
                name=name,
                part=part,
                category="top_rear",
                print_rot=(180.0, 0.0, 0.0),
                notes="Верхняя задняя балка (зона 30 мм под прищепки + порты Ø10 мм + паз 5.2x9 мм)",
            )
        )
    return specs


# ---------------------------------------------------------------------------
# 6. Top Side Rails (Left/Right x Front/Rear = 4 segments)
# ---------------------------------------------------------------------------
def build_top_side_segments() -> list[PartSpec]:
    specs: list[PartSpec] = []
    for side_label, sign, x0, x1 in (
        ("L", -1, cfg.X_MIN, cfg.SIDE_LEFT_INNER_X),
        ("R", 1, cfg.SIDE_RIGHT_INNER_X, cfg.X_MAX),
    ):
        glass_xc = sign * cfg.SIDE_GLASS_X_CENTER
        tenon_xc = sign * 397.5
        for half_label, y0, y1 in (
            ("front", cfg.FRONT_INNER_Y, cfg.SIDE_RAIL_SPLIT_Y),
            ("rear", cfg.SIDE_RAIL_SPLIT_Y, cfg.REAR_CORNER_INNER_Y),
        ):
            name = f"TS_{side_label}_{half_label}"
            part = make_box_bounds(x0, x1, y0, y1, cfg.Z_TOP_SIDE_BOT, cfg.Z_TOP)

            # Inner roof ledge (6 mm wide, Z[477..482], stopping at Y=172.5 on rear half)
            ly1 = y1 if half_label == "front" else cfg.REAR_TOP_INNER_Y
            lx0 = cfg.SIDE_LEFT_INNER_X - 0.2 if sign < 0 else cfg.SIDE_RIGHT_INNER_X - cfg.ROOF_LEDGE_DEPTH
            lx1 = cfg.SIDE_LEFT_INNER_X + cfg.ROOF_LEDGE_DEPTH if sign < 0 else cfg.SIDE_RIGHT_INNER_X + 0.2
            part = part + make_box_bounds(
                lx0, lx1, y0, ly1, cfg.ROOF_LEDGE_Z_MIN, cfg.ROOF_LEDGE_Z_MAX
            )

            # Side glass slot X[±393.15..±398.35], Z[435..444]
            part = part - make_box_bounds(
                glass_xc - cfg.GLUED_SLOT_W / 2.0,
                glass_xc + cfg.GLUED_SLOT_W / 2.0,
                y0 - 0.5,
                y1 + 0.5,
                cfg.Z_TOP_SIDE_BOT - 1.0,
                cfg.Z_TOP_SIDE_BOT + cfg.GLUED_SLOT_DEPTH,
            )

            # Perforated ventilation band (Z[446..476], slot center Z=461)
            vent_ys = _vent_y_centers(half_label)
            part = part - make_vent_cutter_x(x0, x1, vent_ys, 461.0)

            if half_label == "front":
                part = part + make_chamfered_tenon_y(
                    cfg.SIDE_RAIL_SPLIT_Y, 10.0, glass_xc, 452.0, 8.0, 7.0, direction=1
                )
                part = part + make_chamfered_tenon_y(
                    cfg.SIDE_RAIL_SPLIT_Y, 10.0, glass_xc, 481.5, 8.0, 7.0, direction=1
                )
                part = part + make_chamfered_tenon_y(
                    cfg.FRONT_INNER_Y, 8.0, tenon_xc, 457.0, 6.0, 8.0, direction=-1
                )
                part = part + make_chamfered_tenon_y(
                    cfg.FRONT_INNER_Y, 8.0, tenon_xc, 479.0, 6.0, 6.0, direction=-1
                )
            else:
                part = part - make_mortise_y(
                    cfg.SIDE_RAIL_SPLIT_Y, 10.0, glass_xc, 452.0, 8.0, 7.0, direction=1
                )
                part = part - make_mortise_y(
                    cfg.SIDE_RAIL_SPLIT_Y, 10.0, glass_xc, 481.5, 8.0, 7.0, direction=1
                )
                part = part + make_chamfered_tenon_y(
                    cfg.REAR_CORNER_INNER_Y, 8.0, tenon_xc, 457.0, 6.0, 8.0, direction=1
                )
                part = part + make_chamfered_tenon_y(
                    cfg.REAR_CORNER_INNER_Y, 8.0, tenon_xc, 479.0, 6.0, 6.0, direction=1
                )

            specs.append(
                PartSpec(
                    name=name,
                    part=part,
                    category="top_side",
                    print_rot=(180.0, 0.0, 0.0),
                    notes="Верхняя боковая балка с вентиляцией (без жалюзи) и полкой под крышку",
                )
            )
    return specs


# ---------------------------------------------------------------------------
# 7. Corner Posts (4 corners x 2 vertical segments = 8 segments)
# ---------------------------------------------------------------------------
def build_corner_posts() -> list[PartSpec]:
    specs: list[PartSpec] = []
    corners = [
        ("FL", -1, -1, cfg.X_MIN, cfg.CORNER_LEFT_INNER_X, cfg.Y_MIN, cfg.FRONT_INNER_Y, -388.0, -194.0),
        ("FR", 1, -1, cfg.CORNER_RIGHT_INNER_X, cfg.X_MAX, cfg.Y_MIN, cfg.FRONT_INNER_Y, 388.0, -194.0),
        ("RL", -1, 1, cfg.X_MIN, cfg.CORNER_LEFT_INNER_X, cfg.REAR_CORNER_INNER_Y, cfg.Y_MAX, -396.5, 194.5),
        ("RR", 1, 1, cfg.CORNER_RIGHT_INNER_X, cfg.X_MAX, cfg.REAR_CORNER_INNER_Y, cfg.Y_MAX, 396.5, 194.5),
    ]

    for cname, sx, sy, x0, x1, y0, y1, tx, ty in corners:
        side_glass_xc = sx * cfg.SIDE_GLASS_X_CENTER
        for seg_label, z0, z1 in (
            ("lower", cfg.Z_BOT_RAIL_TOP, cfg.POST_SPLIT_Z),
            ("upper", cfg.POST_SPLIT_Z, cfg.Z_TOP_RAIL_BOT),
        ):
            name = f"Post_{cname}_{seg_label}"
            part = make_box_bounds(x0, x1, y0, y1, z0, z1)

            # Side glass slot (Z[130..444], 9 mm deep from inner face Y=±176.5)
            sz0 = max(z0 - 0.5, cfg.Z_BOT_SIDE_TOP - cfg.GLUED_SLOT_DEPTH)
            sz1 = min(z1 + 0.5, cfg.Z_TOP_SIDE_BOT + cfg.GLUED_SLOT_DEPTH)
            if sz1 > sz0:
                sy0 = cfg.FRONT_INNER_Y - cfg.GLUED_SLOT_DEPTH if sy < 0 else cfg.REAR_CORNER_INNER_Y - 0.5
                sy1 = cfg.FRONT_INNER_Y + 0.5 if sy < 0 else cfg.REAR_CORNER_INNER_Y + cfg.GLUED_SLOT_DEPTH
                part = part - make_box_bounds(
                    side_glass_xc - cfg.GLUED_SLOT_W / 2.0,
                    side_glass_xc + cfg.GLUED_SLOT_W / 2.0,
                    sy0,
                    sy1,
                    sz0,
                    sz1,
                )

            if sy < 0:
                # Front bumper grooves for sliding doors (4 mm deep INTO post from X=±379)
                bx0 = cfg.CORNER_LEFT_INNER_X - cfg.SLIDE_POST_BUMPER_DEPTH if sx < 0 else cfg.CORNER_RIGHT_INNER_X - 0.5
                bx1 = cfg.CORNER_LEFT_INNER_X + 0.5 if sx < 0 else cfg.CORNER_RIGHT_INNER_X + cfg.SLIDE_POST_BUMPER_DEPTH
                for yc in (cfg.SLIDE_FRONT_Y_CENTER, cfg.SLIDE_REAR_Y_CENTER):
                    part = part - make_box_bounds(
                        bx0,
                        bx1,
                        yc - cfg.SLIDE_SLOT_W / 2.0,
                        yc + cfg.SLIDE_SLOT_W / 2.0,
                        z0 - 0.5,
                        z1 + 0.5,
                    )
            else:
                # Rear glass slot (9 mm deep INTO post from X=±379)
                rx0 = cfg.CORNER_LEFT_INNER_X - cfg.GLUED_SLOT_DEPTH if sx < 0 else cfg.CORNER_RIGHT_INNER_X - 0.5
                rx1 = cfg.CORNER_LEFT_INNER_X + 0.5 if sx < 0 else cfg.CORNER_RIGHT_INNER_X + cfg.GLUED_SLOT_DEPTH
                part = part - make_box_bounds(
                    rx0,
                    rx1,
                    cfg.REAR_GLASS_Y_CENTER - cfg.GLUED_SLOT_W / 2.0,
                    cfg.REAR_GLASS_Y_CENTER + cfg.GLUED_SLOT_W / 2.0,
                    z0 - 0.5,
                    z1 + 0.5,
                )

            # Vertical mortise at bottom face, vertical tenon sticking UP at top face
            part = part - make_mortise_z(z0, 10.0, tx, ty, 8.0, 8.0, direction=1)
            part = part + make_chamfered_tenon_z(z1, 10.0, tx, ty, 8.0, 8.0, direction=1)

            if seg_label == "lower":
                sy_seam = cfg.FRONT_INNER_Y if sy < 0 else cfg.REAR_CORNER_INNER_Y
                part = part - make_mortise_y(
                    sy_seam, 8.0, side_glass_xc, 121.0, 10.0, 8.0, direction=sy
                )

            specs.append(
                PartSpec(
                    name=name,
                    part=part,
                    category="corner_post",
                    print_rot=(0.0, 0.0, 0.0),
                    notes="Угловая стойка 26x26 мм (печать стоя, плоское дно, без поддержек)",
                )
            )
    return specs


# ---------------------------------------------------------------------------
# 8. Roof Crossbars (with LED cradles) & Longitudinal Divider
# ---------------------------------------------------------------------------
def build_roof_crossbars() -> list[PartSpec]:
    specs: list[PartSpec] = []
    half_bar = cfg.ROOF_BAR_W / 2.0  # 7.0 mm
    ledge_w = 4.0

    for x_pos in cfg.ROOF_CROSSBAR_XS:
        is_led = abs(x_pos) > 10.0
        tag = "L" if x_pos < -10.0 else ("R" if x_pos > 10.0 else "C")

        for half_label, y0, y1 in (
            ("front", cfg.FRONT_INNER_Y, cfg.CROSSBAR_SPLIT_Y),
            ("rear", cfg.CROSSBAR_SPLIT_Y, cfg.REAR_TOP_INNER_Y),
        ):
            name = f"Roof_XBar_{tag}_{half_label}"
            part = make_box_bounds(
                x_pos - half_bar, x_pos + half_bar, y0, y1, cfg.ROOF_LEDGE_Z_MIN, cfg.Z_TOP
            )
            # Side ledges Z[477..482], stopping 7.5 mm from Y=-2.0 (0.5 mm clear of Roof_LBar!)
            ly0 = y0 + 6.5 if half_label == "front" else y0 + 7.5
            ly1 = y1 - 7.5 if half_label == "front" else y1 - 6.5
            part = part + make_box_bounds(
                x_pos - half_bar - ledge_w,
                x_pos + half_bar + ledge_w,
                ly0,
                ly1,
                cfg.ROOF_LEDGE_Z_MIN,
                cfg.ROOF_LEDGE_Z_MAX,
            )

            # Step underneath resting tabs at front (Y[-176.5..-170.5]) or rear (Y[166.5..172.5])
            if half_label == "front":
                part = part - make_box_bounds(
                    x_pos - half_bar - 1.0,
                    x_pos + half_bar + 1.0,
                    cfg.FRONT_INNER_Y - 0.5,
                    cfg.FRONT_INNER_Y + cfg.ROOF_LEDGE_DEPTH + 0.3,
                    cfg.ROOF_LEDGE_Z_MIN - 0.5,
                    cfg.ROOF_LEDGE_Z_MAX,
                )
            else:
                part = part - make_box_bounds(
                    x_pos - half_bar - 1.0,
                    x_pos + half_bar + 1.0,
                    cfg.REAR_TOP_INNER_Y - cfg.ROOF_LEDGE_DEPTH - 0.3,
                    cfg.REAR_TOP_INNER_Y + 0.5,
                    cfg.ROOF_LEDGE_Z_MIN - 0.5,
                    cfg.ROOF_LEDGE_Z_MAX,
                )

            # Integrated open-top U-cradles for 2x 580x25x30 mm LEDs on front X = ±196.75 bars
            if is_led and half_label == "front":
                half_slot = cfg.ROOF_LED_CRADLE_W / 2.0
                wall_y = 4.0
                floor_z = cfg.ROOF_LED_FLOOR_Z - 5.0  # 441.0 mm
                for ly in cfg.ROOF_LED_YS:
                    part = part + make_box_bounds(
                        x_pos - half_bar,
                        x_pos + half_bar,
                        ly - half_slot - wall_y,
                        ly + half_slot + wall_y,
                        floor_z,
                        cfg.Z_TOP,
                    )
                    part = part - make_box_bounds(
                        x_pos - half_bar - ledge_w - 1.0,
                        x_pos + half_bar + ledge_w + 1.0,
                        ly - half_slot,
                        ly + half_slot,
                        cfg.ROOF_LED_FLOOR_Z,
                        cfg.Z_TOP + 1.0,
                    )

            if half_label == "front":
                part = part + make_chamfered_tenon_y(
                    cfg.CROSSBAR_SPLIT_Y, 10.0, x_pos, 479.5, 6.0, 4.0, direction=1
                )
            else:
                part = part - make_mortise_y(
                    cfg.CROSSBAR_SPLIT_Y, 10.0, x_pos, 479.5, 6.0, 4.0, direction=1
                )

            # Pockets on left/right sides at Y = -2.0 for longitudinal divider tabs (Z[482..487])
            for sx in (-1, 1):
                px0 = x_pos + 3.5 if sx > 0 else x_pos - half_bar - ledge_w - 1.0
                px1 = x_pos + half_bar + ledge_w + 1.0 if sx > 0 else x_pos - 3.5
                part = part - make_box_bounds(
                    px0,
                    px1,
                    cfg.ROOF_DIVIDER_Y - half_bar - 0.3,
                    cfg.ROOF_DIVIDER_Y + half_bar + 0.3,
                    cfg.ROOF_LEDGE_Z_MAX - 0.2,
                    cfg.Z_TOP + 1.0,
                )

            specs.append(
                PartSpec(
                    name=name,
                    part=part,
                    category="roof_grid",
                    print_rot=(0.0, 90.0, 0.0),
                    notes="Поперечная верхняя балка (печать плашмя на боковой грани X, без поддержек)"
                    + (" + 2 U-ложемента под LED" if (is_led and half_label == "front") else ""),
                )
            )

    # 4 Longitudinal divider segments at Y = -2.0 (X bays between side ledges and crossbars)
    bay_edges = [
        ("1_L", -380.0, -203.75, True, False),
        ("2_ML", -189.75, -7.0, False, False),
        ("3_MR", 7.0, 189.75, False, False),
        ("4_R", 203.75, 380.0, False, True),
    ]
    for bname, bx0, bx1, touch_left_wall, touch_right_wall in bay_edges:
        tab_l = 5.5 if touch_left_wall else 3.2
        tab_r = 5.5 if touch_right_wall else 3.2
        part = make_box_bounds(
            bx0, bx1, cfg.ROOF_DIVIDER_Y - half_bar, cfg.ROOF_DIVIDER_Y + half_bar, cfg.ROOF_LEDGE_Z_MIN, cfg.Z_TOP
        )
        part = part + make_box_bounds(
            bx0 + (1.0 if touch_left_wall else 6.0),
            bx1 - (1.0 if touch_right_wall else 6.0),
            cfg.ROOF_DIVIDER_Y - half_bar - ledge_w,
            cfg.ROOF_DIVIDER_Y + half_bar + ledge_w,
            cfg.ROOF_LEDGE_Z_MIN,
            cfg.ROOF_LEDGE_Z_MAX,
        )
        part = part + make_box_bounds(
            bx0 - tab_l,
            bx0 + 0.5,
            cfg.ROOF_DIVIDER_Y - half_bar,
            cfg.ROOF_DIVIDER_Y + half_bar,
            cfg.ROOF_LEDGE_Z_MAX,
            cfg.Z_TOP,
        )
        part = part + make_box_bounds(
            bx1 - 0.5,
            bx1 + tab_r,
            cfg.ROOF_DIVIDER_Y - half_bar,
            cfg.ROOF_DIVIDER_Y + half_bar,
            cfg.ROOF_LEDGE_Z_MAX,
            cfg.Z_TOP,
        )

        specs.append(
            PartSpec(
                name=f"Roof_LBar_{bname}",
                part=part,
                category="roof_grid",
                print_rot=(180.0, 0.0, 0.0),
                notes="Продольная перемычка крышки (вкладывается сверху между поперечинами)",
            )
        )
    return specs


# ---------------------------------------------------------------------------
# 9. Cable Port Snap-in C-Plug (3 pcs)
# ---------------------------------------------------------------------------
def build_cable_plug() -> PartSpec:
    with BuildPart() as bp:
        Cylinder(radius=4.8, height=cfg.TOP_REAR_H, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((0.0, 0.0, cfg.TOP_REAR_H)):
            Cylinder(radius=7.0, height=2.5, align=(Align.CENTER, Align.CENTER, Align.MIN))
        Cylinder(
            radius=2.75, height=cfg.TOP_REAR_H + 3.5, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT
        )
        with Locations((0.0, -5.0, -0.5)):
            Box(3.0, 10.0, cfg.TOP_REAR_H + 4.0, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=Mode.SUBTRACT)
    part = Pos(cfg.CABLE_PORT_XS[1], cfg.CABLE_PORT_Y, cfg.Z_TOP_RAIL_BOT) * bp.part
    return PartSpec(
        name="Cable_Plug_10mm",
        part=part,
        qty=3,
        category="accessories",
        print_rot=(0.0, 0.0, 0.0),
        notes="Заглушка-втулка под кабельный порт Ø10 мм (напечатать 3 шт.)",
    )


# ---------------------------------------------------------------------------
# 10. Modular Rear 5 mm Floor Plates (Solid & Slotted)
# ---------------------------------------------------------------------------
def _build_single_floor_plate(slotted: bool, x_center: float) -> Part | Solid:
    w = cfg.FLOOR_PLATE_W
    y0, y1 = cfg.FLOOR_PLATE_Y_MIN, cfg.FLOOR_PLATE_Y_MAX
    z0, z1 = cfg.Z_RABBET, cfg.Z_BASE
    part = make_box_bounds(x_center - w / 2.0, x_center + w / 2.0, y0, y1, z0, z1)
    for rx_off in (-30.0, 30.0):
        part = part + make_box_bounds(
            x_center + rx_off - 2.0,
            x_center + rx_off + 2.0,
            29.0,
            173.0,
            z0 - cfg.FLOOR_PLATE_RIB_H,
            z0 + 0.2,
        )
    part = part - make_cyl_z(x_center, 44.0, z0 - 4.0, 6.0, 12.0)
    if slotted:
        with BuildPart() as cut_bp:
            with BuildSketch(Plane.XY.offset(z0 - 4.0)):
                with Locations(*[(x_center + sx, 112.0) for sx in (-20.0, 0.0, 20.0)]):
                    RectangleRounded(5.5, 92.0, radius=2.5)
            extrude(amount=12.0)
        part = part - cut_bp.part
    return part


def build_floor_plates() -> list[PartSpec]:
    pitch = (758.0 - cfg.FLOOR_PLATE_COUNT * cfg.FLOOR_PLATE_W) / (cfg.FLOOR_PLATE_COUNT + 1)
    xc_0 = cfg.CORNER_LEFT_INNER_X + pitch + cfg.FLOOR_PLATE_W / 2.0
    xc_1 = xc_0 + cfg.FLOOR_PLATE_W + pitch
    return [
        PartSpec(
            name="Floor_Plate_Solid_5mm",
            part=_build_single_floor_plate(slotted=False, x_center=xc_0),
            qty=4,
            category="floor_plate",
            print_rot=(180.0, 0.0, 0.0),
            notes="Глухая модульная пластина 94x162x5 мм в задний паз (печать верхом вниз, рёбра вверх)",
        ),
        PartSpec(
            name="Floor_Plate_Slotted_5mm",
            part=_build_single_floor_plate(slotted=True, x_center=xc_1),
            qty=4,
            category="floor_plate",
            print_rot=(180.0, 0.0, 0.0),
            notes="Перфорированная модульная пластина 94x162x5 мм в задний паз (вентиляция/дренаж)",
        ),
    ]


# ---------------------------------------------------------------------------
# 11. Modular Top Lid Panels (Perforated & Mesh Frame)
# ---------------------------------------------------------------------------
def _build_single_top_lid(kind: str, cx: float, cy: float) -> Part | Solid:
    w = cfg.TOP_LID_W
    d = cfg.TOP_LID_D
    z0, z1 = cfg.ROOF_LEDGE_Z_MAX, cfg.Z_TOP
    part = make_box_bounds(cx - w / 2.0, cx + w / 2.0, cy - d / 2.0, cy + d / 2.0, z0, z1)
    if kind == "perforated":
        part = part - make_cyl_z(cx, cy - d / 2.0 + 18.0, z0 - 1.0, 7.0, 7.0)
        pts = [(cx + ix, cy + iy) for ix in (-60.0, -30.0, 0.0, 30.0, 60.0) for iy in (-25.0, 12.0, 48.0)]
        with BuildPart() as cut_bp:
            with BuildSketch(Plane.XY.offset(z0 - 1.0)):
                with Locations(*pts):
                    RectangleRounded(8.0, 26.0, radius=3.5)
            extrude(amount=7.0)
        part = part - cut_bp.part
    else:
        border = 15.0
        lip = 6.0
        part = part - make_box_bounds(
            cx - w / 2.0 + border,
            cx + w / 2.0 - border,
            cy - d / 2.0 + border,
            cy + d / 2.0 - border,
            z0 - 1.0,
            z1 + 1.0,
        )
        part = part - make_box_bounds(
            cx - w / 2.0 + border - lip,
            cx + w / 2.0 - border + lip,
            cy - d / 2.0 + border - lip,
            cy + d / 2.0 - border + lip,
            z1 - 1.5,
            z1 + 1.0,
        )
    return part


def build_top_lid_panels() -> list[PartSpec]:
    front_cy = (cfg.FRONT_INNER_Y + (cfg.ROOF_DIVIDER_Y - cfg.ROOF_BAR_W / 2.0)) / 2.0
    rear_cy = ((cfg.ROOF_DIVIDER_Y + cfg.ROOF_BAR_W / 2.0) + cfg.REAR_TOP_INNER_Y) / 2.0
    cx_outer_left = (-386.5 + (-196.75 - 7.0)) / 2.0
    cx_inner_left = (-196.75 + 7.0 - 7.0) / 2.0
    return [
        PartSpec(
            name="Top_Lid_Perforated",
            part=_build_single_top_lid("perforated", cx_outer_left, front_cy),
            qty=4,
            category="top_lid",
            print_rot=(0.0, 0.0, 0.0),
            notes="Перфорированная съёмная секция крышки 181.75x166.5x5 мм (передняя зона над LED)",
        ),
        PartSpec(
            name="Top_Lid_Mesh_Frame",
            part=_build_single_top_lid("mesh_frame", cx_inner_left, rear_cy),
            qty=4,
            category="top_lid",
            print_rot=(180.0, 0.0, 0.0),
            notes="Рамка-секция под металлическую сетку 181.75x166.5x5 мм (задняя зона под греющие лампы)",
        ),
    ]


# ---------------------------------------------------------------------------
# 12. Sliding Door Handles (Front Clip + Slim Rear Pad)
# ---------------------------------------------------------------------------
def build_door_handles() -> list[PartSpec]:
    bp_front = make_box_bounds(-10.0, 2.0, -4.0, 3.6, 0.0, 60.0)
    bp_front = bp_front + make_box_bounds(-10.0, 2.0, -13.0, -3.5, 0.0, 60.0)
    bp_front = bp_front - make_box_bounds(-11.0, 0.1, -2.1, 2.1, -1.0, 61.0)
    front_part = Pos(cfg.DOOR_LEFT_X_MAX, cfg.SLIDE_FRONT_Y_CENTER, 255.0) * bp_front

    bp_rear = make_box_bounds(-14.0, 14.0, -4.6, -2.0, 0.0, 60.0)
    for gz in (15.0, 30.0, 45.0):
        bp_rear = bp_rear - make_box_bounds(-10.0, 10.0, -5.0, -3.8, gz - 1.5, gz + 1.5)
    rear_part = Pos(355.0, cfg.SLIDE_REAR_Y_CENTER, 255.0) * bp_rear

    return [
        PartSpec(
            name="Door_Handle_Front_Clip",
            part=front_part,
            qty=1,
            category="accessories",
            print_rot=(0.0, 0.0, 0.0),
            notes="Клипса-ручка на внутренний торец передней раздвижной дверцы (задняя полка 1.5 мм)",
        ),
        PartSpec(
            name="Door_Handle_Rear_Slim",
            part=rear_part,
            qty=1,
            category="accessories",
            print_rot=(90.0, 0.0, 0.0),
            notes="Тонкая накладка-ручка 2.6 мм на заднюю дверцу (проходит в зазоре 4 мм за передним стеклом)",
        ),
    ]


# ---------------------------------------------------------------------------
# 13. Non-Printed Reference Hardware (Glass 4 mm, 10x10 Tube, 2x LED Bars)
# ---------------------------------------------------------------------------
def build_reference_hardware() -> dict[str, Solid]:
    t = cfg.GLASS_THICK
    hw: dict[str, Solid] = {}

    hw["glass_rear"] = make_box_bounds(
        cfg.REAR_GLASS_X_MIN,
        cfg.REAR_GLASS_X_MAX,
        cfg.REAR_GLASS_Y_CENTER - t / 2.0,
        cfg.REAR_GLASS_Y_CENTER + t / 2.0,
        cfg.REAR_GLASS_Z_MIN,
        cfg.REAR_GLASS_Z_MAX,
    )
    hw["glass_side_left"] = make_box_bounds(
        -cfg.SIDE_GLASS_X_CENTER - t / 2.0,
        -cfg.SIDE_GLASS_X_CENTER + t / 2.0,
        cfg.SIDE_GLASS_Y_MIN,
        cfg.SIDE_GLASS_Y_MAX,
        cfg.SIDE_GLASS_Z_MIN,
        cfg.SIDE_GLASS_Z_MAX,
    )
    hw["glass_side_right"] = make_box_bounds(
        cfg.SIDE_GLASS_X_CENTER - t / 2.0,
        cfg.SIDE_GLASS_X_CENTER + t / 2.0,
        cfg.SIDE_GLASS_Y_MIN,
        cfg.SIDE_GLASS_Y_MAX,
        cfg.SIDE_GLASS_Z_MIN,
        cfg.SIDE_GLASS_Z_MAX,
    )
    hw["glass_door_left_front"] = make_box_bounds(
        cfg.DOOR_LEFT_X_MIN,
        cfg.DOOR_LEFT_X_MAX,
        cfg.SLIDE_FRONT_Y_CENTER - t / 2.0,
        cfg.SLIDE_FRONT_Y_CENTER + t / 2.0,
        cfg.DOOR_Z_MIN,
        cfg.DOOR_Z_MAX,
    )
    hw["glass_door_right_rear"] = make_box_bounds(
        cfg.DOOR_RIGHT_X_MIN,
        cfg.DOOR_RIGHT_X_MAX,
        cfg.SLIDE_REAR_Y_CENTER - t / 2.0,
        cfg.SLIDE_REAR_Y_CENTER + t / 2.0,
        cfg.DOOR_Z_MIN,
        cfg.DOOR_Z_MAX,
    )

    tube_half = cfg.TUBE_NOMINAL / 2.0
    tube_zc = (cfg.TUBE_CH_Z_MIN + cfg.TUBE_CH_Z_MAX) / 2.0
    hw["tube_10x10"] = make_box_bounds(
        -cfg.TUBE_CUT_LENGTH / 2.0,
        cfg.TUBE_CUT_LENGTH / 2.0,
        cfg.TUBE_CH_Y_CENTER - tube_half,
        cfg.TUBE_CH_Y_CENTER + tube_half,
        tube_zc - tube_half,
        tube_zc + tube_half,
    )

    for i, ly in enumerate(cfg.ROOF_LED_YS, start=1):
        hw[f"led_bar_{i}"] = make_box_bounds(
            -cfg.ROOF_LED_L / 2.0,
            cfg.ROOF_LED_L / 2.0,
            ly - cfg.ROOF_LED_W / 2.0,
            ly + cfg.ROOF_LED_W / 2.0,
            cfg.ROOF_LED_FLOOR_Z,
            cfg.ROOF_LED_FLOOR_Z + cfg.ROOF_LED_H,
        )
    return hw


def build_all_parts() -> list[PartSpec]:
    all_specs: list[PartSpec] = []
    all_specs.extend(build_bottom_front_segments())
    all_specs.extend(build_bottom_rear_segments())
    all_specs.extend(build_bottom_side_segments())
    all_specs.extend(build_top_front_segments())
    all_specs.extend(build_top_rear_segments())
    all_specs.extend(build_top_side_segments())
    all_specs.extend(build_corner_posts())
    all_specs.extend(build_roof_crossbars())
    all_specs.append(build_cable_plug())
    all_specs.extend(build_floor_plates())
    all_specs.extend(build_top_lid_panels())
    all_specs.extend(build_door_handles())
    return all_specs
