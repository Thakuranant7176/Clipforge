# Automatic camera/gameplay framing — 0.2.2

User request: automatically choose facecam/gameplay areas and adapt when a stream has no camera.

Implemented automatic, explicit no-camera, and manual modes. New sources default to automatic. Preview shows a provisional single-frame suggestion; each finalized candidate is independently sampled at five points. A single face at a consistent peripheral screen position triggers a padded head/shoulders crop and a large gameplay region excluding it where practical. No stable face, ambiguous multiple faces, insufficient frames or a detector failure keeps the complete source in the existing blurred-fit vertical layout, with no separate camera panel. Automatic detection does not crop the recorded original. Clip Editor remains available for correction. Existing session checkpoints without the new mode retain their previous behavior.

Uses the 232,589-byte OpenCV Zoo YuNet ONNX detector locally on CPU. Downloaded from the official opencv/opencv_zoo face_detection_yunet repository; its MIT licence is included in ai-sidecar/models/YUNET-LICENSE. No Qwen weights or training were changed. Setup copies the detector and licence into the managed sidecar.

Verification: 81 tests passed (0.693 seconds); frontend build passed. Real gaming footage produced a stable facecam across 5/5 samples in approximately 0.52 seconds. A gameplay-only crop of the same recording produced no facecam selection. Its automatic split render produced a 1080×1920, 13.305-second MP4 in 4.62 seconds and passed the renderer's duration/A/V checks. Test files are isolated in work/auto-framing.

Limits: this is face-based framing, not a trained detector of exact webcam-pane borders. Crops approximate head/shoulders. Game characters, pictures, dark/occluded faces and unusual layouts can cause false positives or missed cameras. Manual and No camera overrides remain available. It checks each clip, not every frame, and does not animate layout changes within a clip. Only new sources in Automatic mode use the new behavior. Quality Control's explicit full-frame setting takes precedence.

Installed 0.2.2; signature verified, native app reopened, backend ready. Installed local-video preview returned automatic framing successfully; test preview closed afterward.
