# ClipForge private build · third-party notices

This inventory is for private testing. Public redistribution has not been cleared. The inventory includes lockfile dependencies for other targets. It may include packages that are not linked into this build. Each inventory entry with extracted notices points to its license text. Additional texts ship inside the installed packages, the fonts folder and the models folder.

The app invokes the bundled FFmpeg and FFprobe executables as separate processes. This build identifies as GPL version 3 or later. See the exact configuration in ffmpeg.txt and ffprobe.txt and the [FFmpeg licensing guidance](https://ffmpeg.org/legal.html). A commercial distribution needs review of corresponding source obligations for the exact binaries, their dependencies and any changes. The Python environment includes Mutagen under GPL-2.0-or-later and pycountry under LGPL-2.1-only. Resolve applicable source and notice obligations before redistribution. The app also uses Python, Node, Apple MLX, MLX-VLM, MLX Whisper, OpenCV, Torch, Tauri and React. See inventory.json.

## Downloaded models

Model weights are downloaded from pinned revisions in ai-sidecar/model_manifest.json. They are outside the redistributable application bundle. Review upstream notices and dataset terms for each deployment.

- [OpenAI Whisper](https://github.com/openai/whisper) and [Large V3 Turbo](https://huggingface.co/openai/whisper-large-v3-turbo) use the MIT license. Conversions are from [MLX Community](https://huggingface.co/mlx-community/whisper-large-v3-turbo).
- Qwen [3.5 4B](https://huggingface.co/Qwen/Qwen3.5-4B), [3.5 9B](https://huggingface.co/Qwen/Qwen3.5-9B), [3-VL 8B](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) and [3.6 35B-A3B](https://huggingface.co/Qwen/Qwen3.6-35B-A3B) list Apache 2.0. ClipForge uses the MLX Community 4-bit conversions.
- Audio event detection uses [PANNs CNN6](https://huggingface.co/nicofarr/panns_Cnn6), converted to SafeTensors by nicofarr, whose card identifies Apache 2.0. The original [PANNs implementation](https://github.com/qiuqiangkong/audioset_tagging_cnn) by Qiuqiang Kong and collaborators is MIT. Credit for the [pretrained PANNs weights](https://doi.org/10.5281/zenodo.3987831) goes to the original authors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). ClipForge implements its own inference and groups selected AudioSet tags. The model is unchanged after downloading the conversion. Confirm conversion provenance and preserve original attribution.
- YuNet and both fonts ship with their respective license files.

No model license confers rights to the source footage, the people depicted or the destination platform. Obtain the permissions required for your content and account.
