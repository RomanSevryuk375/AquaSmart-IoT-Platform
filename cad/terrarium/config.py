"""Single source of truth for all AquaSmart terrarium dimensions, clearances, and cut sheets.

Coordinate system matches `cad/models/Крышка.FCStd`:
  X: [-405.0 .. +405.0]  (810.0 mm width, left=-X, right=+X)
  Y: [-202.5 .. +202.5]  (405.0 mm depth, front=-Y, rear=+Y)
  Z:   87.0 = flat top surface of Крышка аквариума
       82.0 = floor of 5 mm rear rabbet on Крышка аквариума
      487.0 = top of terrarium frame (TERR_H = 400.0 mm above Z=87.0)
"""

from __future__ import annotations

# --- Printer & Tolerance Baseline (Creality Ender-3 V3 KE, PETG, 0.4 mm nozzle) ---
PRINTER_MAX_X = 218.0
PRINTER_MAX_Y = 218.0
PRINTER_MAX_Z = 238.0
NOZZLE_DIA = 0.4
JOINT_CLEAR = 0.2          # clearance per side on tenon/mortise joints
TENON_CHAMFER = 0.6        # lead-in chamfer on male tenons
PETG_DENSITY_G_CM3 = 1.27

# --- Global Terrarium & Lid Reference Coordinates ---
TOTAL_W = 810.0
TOTAL_D = 405.0
X_MIN, X_MAX = -TOTAL_W / 2.0, TOTAL_W / 2.0        # -405.0 .. +405.0
Y_MIN, Y_MAX = -TOTAL_D / 2.0, TOTAL_D / 2.0        # -202.5 .. +202.5

Z_BASE = 87.0
Z_RABBET = 82.0
TERR_H = 400.0
Z_TOP = Z_BASE + TERR_H                              # 487.0

# Existing Крышка.FCStd parameters
LID_RABBET_X_MIN, LID_RABBET_X_MAX = -401.5, 401.5
LID_RABBET_Y_MIN, LID_RABBET_Y_MAX = 20.5, 199.0
LID_CROSSBAR_Y_MIN, LID_CROSSBAR_Y_MAX = 1.0, 26.0   # Перекладина top=82 on Y[20.5..26.0]
LID_INNER_X_MIN, LID_INNER_X_MAX = -386.5, 386.5
LID_INNER_Y_MIN, LID_INNER_Y_MAX = -184.0, 184.0
# Wire cutouts in rear wall of Крышка.FCStd (X[-373..-288], X[287..372], Z[49..87]) with 2 mm clearance
LID_WIRE_CUTOUTS_X = [(-375.0, -286.0), (285.0, 374.0)]

# --- Frame Cross-Sections ---
CORNER_W = 26.0
FRONT_RAIL_D = 26.0                                  # Y[-202.5 .. -176.5]
SIDE_WALL_W = 18.5                                   # X[-405.0 .. -386.5] and [+386.5 .. +405.0]
REAR_BOTTOM_D = 18.5                                 # Y[184.0 .. 202.5] (corners widen to 26 mm)
REAR_TOP_D = 30.0                                    # Y[172.5 .. 202.5] between corners; 26 mm at corners

FRONT_INNER_Y = Y_MIN + FRONT_RAIL_D                 # -176.5
REAR_CORNER_INNER_Y = Y_MAX - CORNER_W               # +176.5
REAR_TOP_INNER_Y = Y_MAX - REAR_TOP_D                # +172.5
REAR_BOT_INNER_Y = Y_MAX - REAR_BOTTOM_D             # +184.0
SIDE_LEFT_INNER_X = X_MIN + SIDE_WALL_W              # -386.5
SIDE_RIGHT_INNER_X = X_MAX - SIDE_WALL_W             # +386.5
CORNER_LEFT_INNER_X = X_MIN + CORNER_W               # -379.0
CORNER_RIGHT_INNER_X = X_MAX - CORNER_W              # +379.0

BOTTOM_FRONT_H = 25.0                                # Z[87.0 .. 112.0]
BOTTOM_REAR_H = 25.0                                 # Z[87.0 .. 112.0]
TOP_FRONT_H = 36.0                                   # Z[451.0 .. 487.0]
TOP_REAR_H = 36.0                                    # Z[451.0 .. 487.0]
SIDE_RAIL_H = 52.0                                   # Bottom Side Z[87..139], Top Side Z[435..487]

Z_BOT_RAIL_TOP = Z_BASE + BOTTOM_FRONT_H             # 112.0
Z_TOP_RAIL_BOT = Z_TOP - TOP_FRONT_H                 # 451.0
Z_BOT_SIDE_TOP = Z_BASE + SIDE_RAIL_H                # 139.0
Z_TOP_SIDE_BOT = Z_TOP - SIDE_RAIL_H                 # 435.0
Z_POST_MID = (Z_BOT_RAIL_TOP + Z_TOP_RAIL_BOT) / 2.0 # 281.5 (two 169.5 mm segments)

# Rear bottom shelf supporting modular 5 mm floor plates at Z=82..87
FLOOR_SHELF_Y_MIN = 176.5
FLOOR_SHELF_Y_MAX = REAR_BOT_INNER_Y                 # 184.0
FLOOR_SHELF_Z_MIN = 77.0
FLOOR_SHELF_Z_MAX = Z_RABBET                         # 82.0

# --- Side Perforated Ventilation (No Louvers) ---
VENT_BOT_Z_MIN = 98.0                                # inside Z[87..139]: 11 mm lower & upper solid rims
VENT_BOT_Z_MAX = 128.0                               # 30 mm band height
VENT_TOP_Z_MIN = 446.0                               # inside Z[435..487]: 11 mm lower & upper solid rims
VENT_TOP_Z_MAX = 476.0                               # 30 mm band height
VENT_SLOT_W = 4.5
VENT_SLOT_H = 22.0
VENT_PITCH = 9.0
VENT_Y_SAFE_HALF = 160.0                             # leave >= 16.5 mm solid at corner ends & center seam

# --- Glass (4.0 mm) & Grooves ---
GLASS_THICK = 4.0
GLUED_SLOT_W = 5.2                                   # 0.6 mm silicone per face
GLUED_SLOT_DEPTH = 9.0
GLASS_EDGE_CLEAR = 1.5                               # 7.5 mm nominal bite into 9 mm groove

# Rear fixed glass (centered in Y[184.0..202.5])
REAR_GLASS_Y_CENTER = 193.25                         # slot Y[190.65 .. 195.85]
REAR_GLASS_Z_MIN = Z_BOT_RAIL_TOP - GLUED_SLOT_DEPTH + GLASS_EDGE_CLEAR   # 104.5
REAR_GLASS_Z_MAX = Z_TOP_RAIL_BOT + GLUED_SLOT_DEPTH - GLASS_EDGE_CLEAR   # 458.5
REAR_GLASS_X_MIN = CORNER_LEFT_INNER_X - GLUED_SLOT_DEPTH + GLASS_EDGE_CLEAR  # -386.5
REAR_GLASS_X_MAX = CORNER_RIGHT_INNER_X + GLUED_SLOT_DEPTH - GLASS_EDGE_CLEAR # +386.5
# -> 773.0 x 354.0 x 4.0 mm (1 pc)

# Side fixed glass (centered in X wall [±386.5 .. ±405.0])
SIDE_GLASS_X_CENTER = 395.75                         # slot [±393.15 .. ±398.35]
SIDE_GLASS_Z_MIN = Z_BOT_SIDE_TOP - GLUED_SLOT_DEPTH + GLASS_EDGE_CLEAR   # 131.5
SIDE_GLASS_Z_MAX = Z_TOP_SIDE_BOT + GLUED_SLOT_DEPTH - GLASS_EDGE_CLEAR   # 442.5
SIDE_GLASS_Y_MIN = FRONT_INNER_Y - GLUED_SLOT_DEPTH + GLASS_EDGE_CLEAR    # -184.0
SIDE_GLASS_Y_MAX = REAR_CORNER_INNER_Y + GLUED_SLOT_DEPTH - GLASS_EDGE_CLEAR  # +184.0
# -> 368.0 x 311.0 x 4.0 mm (2 pcs)

# Front sliding glass tracks (double track, lift-and-drop)
SLIDE_SLOT_W = 4.8
SLIDE_DIVIDER = 3.2
SLIDE_FRONT_Y_CENTER = -193.5                        # Y[-195.9 .. -191.1]
SLIDE_REAR_Y_CENTER = -185.5                         # Y[-187.9 .. -183.1]
SLIDE_BOT_DEPTH = 6.0                                # Z[106.0 .. 112.0]
SLIDE_TOP_DEPTH = 18.0                               # Z[451.0 .. 469.0]
SLIDE_POST_BUMPER_DEPTH = 4.0                        # side groove in front corner posts X=±383..±379

# Sliding doors (2 halves, 20 mm overlap at center, 3 mm side bite into 4 mm post groove)
DOOR_Z_MIN = Z_BOT_RAIL_TOP - SLIDE_BOT_DEPTH + 1.0  # 107.0 (5 mm bite in 6 mm bot groove)
DOOR_Z_MAX = Z_TOP_RAIL_BOT + 9.0                    # 460.0 (9 mm bite in 18 mm top groove; lift=9 mm clears Z=112 by 4 mm)
DOOR_H = DOOR_Z_MAX - DOOR_Z_MIN                     # 353.0 mm
DOOR_OVERLAP = 20.0
DOOR_SIDE_BITE = 3.0
DOOR_LEFT_X_MIN = CORNER_LEFT_INNER_X - DOOR_SIDE_BITE   # -382.0
DOOR_LEFT_X_MAX = DOOR_OVERLAP / 2.0                     # +10.0  -> 392.0 mm
DOOR_RIGHT_X_MIN = -DOOR_OVERLAP / 2.0                   # -10.0
DOOR_RIGHT_X_MAX = CORNER_RIGHT_INNER_X + DOOR_SIDE_BITE # +382.0 -> 392.0 mm
# -> 392.0 x 353.0 x 4.0 mm (2 pcs)

# --- Reinforcement Steel/Aluminum Square Tube (10x10 mm, Top Front Rail ONLY) ---
TUBE_NOMINAL = 10.0
TUBE_CH_SIZE = 10.6                                  # 0.3 mm clearance per side for easy slide & glue
TUBE_CH_Y_CENTER = -190.5                            # 6.7 mm front wall, 14.0 mm rear wall above tracks
TUBE_CH_Z_MIN = 472.0                                # 3.0 mm solid web above 469.0 track ceiling
TUBE_CH_Z_MAX = TUBE_CH_Z_MIN + TUBE_CH_SIZE         # 482.6 (4.4 mm top wall below 487.0)
TUBE_CAVITY_X_END = 393.0                            # 12 mm solid end caps at X=±405.0
TUBE_CUT_LENGTH = 2.0 * TUBE_CAVITY_X_END - 2.0      # 784.0 mm (1 mm clearance per end)

# --- Cable Ports (Ø10.0 mm, Top Rear Rail) ---
CABLE_PORT_XS = (-364.0, 0.0, 364.0)
CABLE_PORT_Y = 183.0                                 # 2.65 mm clear of rear glass slot at 190.65
CABLE_PORT_DIA = 10.0
CABLE_ENTRY_SLOT_W = 4.5                             # side entry from Y=172.5

# --- Top Roof Grid, LED Mounts (580x25x30 mm) & Modular Top Lid Panels ---
ROOF_LED_L = 580.0
ROOF_LED_W = 25.0
ROOF_LED_H = 30.0
ROOF_LED_CRADLE_W = 26.0                             # 0.5 mm clearance per side
ROOF_LED_CRADLE_H = 31.0
ROOF_LED_YS = (-135.0, -42.0)                        # 93 mm pitch above front plant zone
ROOF_LED_FLOOR_Z = 446.0                             # LED occupies Z[446..476], cradle walls Z[442..487]

ROOF_BAR_W = 14.0
# Equal 4-bay layout across X[-386.5 .. +386.5]: each bay = 182.75 mm
ROOF_CROSSBAR_XS = (-196.75, 0.0, 196.75)
ROOF_LED_CROSSBAR_XS = (-196.75, 196.75)
ROOF_DIVIDER_Y = -2.0                                # equal front [-176.5..-9.0]=167.5 & rear [+5..+172.5]=167.5
ROOF_LEDGE_Z_MIN = 477.0
ROOF_LEDGE_Z_MAX = 482.0                             # 5 mm lid panels sit flush Z[482..487]
ROOF_LEDGE_DEPTH = 6.0

ROOF_BAY_W = 182.75
ROOF_BAY_D = 167.5
TOP_LID_W = ROOF_BAY_W - 1.0                         # 181.75 mm (0.5 mm clearance per side)
TOP_LID_D = ROOF_BAY_D - 1.0                         # 166.5 mm
TOP_LID_THICK = 5.0

# --- Modular Rear 5 mm Floor Plates (8 across X[-379..+379]) ---
FLOOR_PLATE_COUNT = 8
FLOOR_PLATE_W = 94.0                                 # 8 * 94 = 752 mm across 758 mm clear (~0.67 mm gap)
FLOOR_PLATE_Y_MIN = 21.0
FLOOR_PLATE_Y_MAX = 183.0                            # 162.0 mm depth, resting on Z=82..87 ledges
FLOOR_PLATE_D = FLOOR_PLATE_Y_MAX - FLOOR_PLATE_Y_MIN  # 162.0 mm
FLOOR_PLATE_THICK = 5.0
FLOOR_PLATE_RIB_H = 3.0                              # underside stiffening ribs on Y[29..173] -> Z[79..82]

# --- Segment Split Coordinates (all pieces <= 212.5 mm) ---
LONG_RAIL_SPLITS_X = (-405.0, -202.5, 0.0, 202.5, 405.0)
SIDE_RAIL_SPLIT_Y = 0.0
POST_SPLIT_Z = Z_POST_MID                            # 281.5
CROSSBAR_SPLIT_Y = ROOF_DIVIDER_Y                    # -2.0
