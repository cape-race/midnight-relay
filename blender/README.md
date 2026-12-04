# Blender 3.6 Asset Workflow (Lightweight GPU Friendly)

1. Open **Blender 3.6**.
2. Keep the viewport in **Solid** shading mode (avoid Cycles rendering and heavy ambient occlusion so fans stay quiet).
3. Model with clean, low-poly early-2000s boxy shapes.
4. Keep scale at `1 Blender unit = 1 meter` (`+Y` or `-Z` forward; apply transforms with `Ctrl/Cmd + A -> All Transforms` before exporting).
5. Export via **File -> Export -> glTF 2.0 (.glb/.gltf)** as **glTF Binary (.glb)** directly into:
   - `../godot_project/assets/models/`
6. For importing real Downtown St. John's road curves later, install the free **Blosm (OpenStreetMap)** add-on in Blender 3.6 and simplify the generated meshes.
