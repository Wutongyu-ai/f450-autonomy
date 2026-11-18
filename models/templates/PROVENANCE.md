# Template provenance

The two SDF templates are copied from PX4/PX4-gazebo-models, the PX4 v1.16.2
`Tools/simulation/gz` submodule at commit
`e05f4312d3f28aa621157610584a4870406cb6d3`:

- `models/x500_base/model.sdf` -> `x500_base.sdf`
- `models/x500/model.sdf` -> `x500_motors.sdf`

The original BSD-3-Clause license is preserved in `LICENSE`.
Model metadata credits Benjamin Perseghetti for the upstream X500 base model.
Generated F450-like models replace visuals/collisions with primitives, replace
mass/inertia/rotor locations and motor constants, while retaining upstream sensors
and motor-system configuration. No upstream mesh files are redistributed here.
These derivatives do not represent measured F450 hardware.
