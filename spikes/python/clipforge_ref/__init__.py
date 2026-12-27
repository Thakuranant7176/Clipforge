"""ClipForge reference implementations (executable spec, NOT the product).

These Python modules exist because the Linux build sandbox this project was
started in cannot compile Tauri/Rust or run macOS-only tooling. They validate
algorithms and FFmpeg/ASS/FCPXML approaches and produce golden vectors that the
Rust implementation in the real app must match.
See CHECKLIST/04_TECHNICAL_DECISIONS.md (D-002).
"""
