# MultiStartThread — Fusion 360 add-in

Creates a multi-start thread (1–12 starts) on a selected cylindrical face as a single parametric
custom feature. Thread ends fade into the surface like a PET bottle thread (run-out), and the
default thread form is a wide-angle trapezoid that prints well on FDM printers.

![External thread on a 100 mm shaft](docs/external.png)

![Internal thread in a 100 mm hole](docs/internal.png)

![Both parts together, ring shown translucent](docs/mated.png)

The thread is computed directly as a solid (no sketches, sweeps or patterns), so creating or
updating a thread takes a fraction of a second.

## Install

Use **one** of these, not both (registering the folder twice loads the add-in twice):

- In Fusion, open **Utilities > Add-Ins > Scripts and Add-Ins**, click **+**, and pick the
  `MultiStartThread/` folder of this repository.
- Or run `./install.sh`, which symlinks `MultiStartThread/` into
  `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/`.

Then select *MultiStartThread*, click **Run** and check *Run on Startup*.
The command appears at the end of the **Create** menu in the Solid workspace as **Multi-Start Thread**.

## Usage

1. In a design with design history enabled, run **Create > Multi-Start Thread**.
2. Select one cylindrical face. Both kinds of face get **ridges**:
   - An **outer face** gets an **external thread**. The whole face is cut down to the thread root and
     the ridges stand on it. The crest sits at the original face radius minus the radial clearance.
   - A **hole** gets an **internal thread**. Ridges are added inside the hole; the root stays at the
     original hole surface. The ridges are narrowed by the axial clearance.
3. With **Preview** checked the ridges are drawn in orange while you change values (the model itself is not touched until OK).
   The info box shows the thread type, major / pitch / minor diameters, lead, lead angle,
   crest and root flats, and the mating thread's diameters. Red lines block OK.
4. OK adds one feature named `Thread 4-start P3 external` to the timeline.

Model the shaft and the hole at the **same nominal diameter**; the add-in applies the clearances.
Two coaxial parts built with the same parameters and the same start offset mesh without interference.

### Changing a thread later

- Double-click the feature (or right-click > Edit) to change any value or the target face.
- The numeric parameters also appear in **Modify > Change Parameters** and can be driven by
  user parameters; the thread recomputes.
- The thread follows upstream changes such as a new cylinder diameter or length.

### Parameters

All parameters describe the **external** thread. A hole gets the matching internal thread.

| Parameter | Default | Meaning |
|---|---|---|
| Thread form | FDM 70° (3D print) | Preset that fills thread angle, depth and crest flat from the pitch. Editing any of those switches it to *Custom*. |
| Number of starts | 4 | Lead = pitch × starts |
| Pitch | 3 mm | Axial distance between adjacent ridges |
| Thread angle | 70° | Included angle between the flanks |
| Thread depth | 1 mm | Radial height of the thread |
| Crest flat width | 0.6 mm | Flat at the crest of the external thread. Root flat = pitch − crest flat − 2 × depth × tan(angle / 2), shown in the info box, must stay ≥ 0 |
| Crest chamfer | 0 mm | Chamfer on both crest corners |
| Length | All | *All*: thread length = face length − 2 × start offset, and it follows the face when the cylinder gets longer or shorter. *Distance*: use the fixed distance below |
| Distance | 10 mm | Axial thread length including the run-outs, used when Length is *Distance* |
| Start offset | 1 mm | Distance from the face end to the thread start |
| Hand | Right-hand | Right- or left-hand thread |
| Run-out at start / end | on | Fade the ridge into the root surface |
| Run-out angle | 25° | Rotation over which the fade happens |
| Radial clearance (external) | 0.3 mm | External crest and root are this much smaller in radius than the nominal face |
| Axial clearance (internal) | 0.2 mm | Gap on each flank of the internal ridge |
| Start from opposite end | off | Start the thread from the other end of the face |
| Root overlap | 0.2 mm | How far the ridge is embedded below the root surface so the bodies fuse cleanly |
| Segments per turn | 12 | Curve resolution of the helix. 12 is accurate to 0.02 µm on a 100 mm thread |

### Presets

| Preset | Angle | Depth | Crest flat |
|---|---|---|---|
| ISO metric 60° | 60° | 0.5413 P | 0.125 P |
| Trapezoidal 30° (DIN 103) | 30° | 0.5 P | 0.366 P |
| ACME 29° | 29° | 0.5 P | 0.3707 P |
| FDM 70° (3D print) | 70° | P / 3 | 0.2 P |

### Resulting diameters

With nominal face diameter D, depth H and radial clearance c:

| | Major | Minor |
|---|---|---|
| External thread on a shaft of diameter D | D − 2c | D − 2c − 2H |
| Internal thread in a hole of diameter D | D | D − 2H |

The external ridges are rotated by half a thread spacing relative to the internal ridges, so parts
that share an axis, a start offset and the same parameters are in phase. The angular start position
is fixed in model space (the X direction projected onto the plane normal to the axis).

## Internals

The custom feature wraps two features:

1. `Thread tool` — a base feature holding one solid. Each ridge is built as a boundary
   representation from cubic NURBS helices (one per profile corner) with ruled faces between them and
   planar end caps, so every axial section is exact and nothing twists. For an external thread the
   tool is a tube from the root radius to the face radius with the ridges subtracted.
   For an internal thread the ridges are clipped to the hole (its axial range and its radius plus the
   root overlap), so nothing sticks out of the end faces or through a thin wall.
2. `Thread combine` — Cut for an external thread, Join for an internal thread.

When a parameter or the face changes, Fusion fires the custom feature's compute event and the add-in
replaces the tool solid in place. Hand, run-out switches and the preset are stored as named values;
change them in the edit dialog.

Features made with versions before 0.3.0 use a different structure and cannot be edited with this
version. Delete and recreate them.

## Development

```sh
python3 -m unittest tests/test_geometry.py
python3 tools/make_icons.py
```

`lib/geometry.py` and `lib/params.py` are pure Python and are covered by the tests.
`lib/builder.py`, `lib/custom_feature.py` and `lib/command.py` need Fusion.
The custom feature definition id must not contain digits; Fusion rejects the parameters otherwise.
