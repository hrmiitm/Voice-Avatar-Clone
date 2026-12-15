#!/usr/bin/env bash
# Installs the MuseTalk 1.5 lip-sync service: Python environment, the pinned MuseTalk source and the model weights.
# Safe to run again: finished downloads are kept, partial ones resume. Usage: setup.sh [--weights-only]
set -euo pipefail
cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")"
mkdir -p models engine run
exec 9>run/setup.lock
flock -n 9 || { echo "MuseTalk setup is already running." >&2; exit 1; }
for command in uv curl git ffmpeg sha256sum; do
    command -v "$command" >/dev/null || { echo "Install $command before setup." >&2; exit 1; }
done

# ---- model weights (MuseTalk 1.5 only; the v1.0 UNet and the training-only SyncNet are not needed)
HF=https://huggingface.co
export UV_HTTP_TIMEOUT=${UV_HTTP_TIMEOUT:-600}   # big wheels over a slow link: uv's 30 s default gives up
fetch() {  # url file: resumable download into models/
    local url=$1 file=models/$2
    mkdir -p "$(dirname "$file")"
    if [[ -s $file && ! -f $file.part ]]; then return; fi
    echo "Downloading $2"
    curl -fL --retry 5 --retry-delay 3 --connect-timeout 20 -C - -o "$file.part" "$url" || curl -fL --retry 5 -o "$file.part" "$url"
    mv -f -- "$file.part" "$file"
}
fetch "$HF/TMElyralab/MuseTalk/resolve/main/musetalkV15/musetalk.json" musetalkV15/musetalk.json
fetch "$HF/TMElyralab/MuseTalk/resolve/main/musetalkV15/unet.pth" musetalkV15/unet.pth
fetch "$HF/stabilityai/sd-vae-ft-mse/resolve/main/config.json" sd-vae/config.json
fetch "$HF/stabilityai/sd-vae-ft-mse/resolve/main/diffusion_pytorch_model.bin" sd-vae/diffusion_pytorch_model.bin
for f in config.json pytorch_model.bin preprocessor_config.json; do
    fetch "$HF/openai/whisper-tiny/resolve/main/$f" "whisper/$f"
done
fetch "$HF/yzd-v/DWPose/resolve/main/dw-ll_ucoco_384.pth" dwpose/dw-ll_ucoco_384.pth
fetch "https://download.pytorch.org/models/resnet18-5c106cde.pth" face-parse-bisent/resnet18-5c106cde.pth
# the face detector MuseTalk loads through torch.hub (kept here via TORCH_HOME)
fetch "$HF/ByteDance/LatentSync-1.5/resolve/main/auxiliary/s3fd-619a316812.pth" torch/hub/checkpoints/s3fd-619a316812.pth
if [[ ! -s models/face-parse-bisent/79999_iter.pth ]]; then   # face parsing, published on Google Drive
    [[ -x .venv/bin/gdown ]] || { echo "face-parse weights need the Python environment: run setup.sh again after it." >&2; }
    [[ -x .venv/bin/gdown ]] && .venv/bin/gdown 154JgKpzCPW82qINcVieuPH3fZ2e0P812 -O models/face-parse-bisent/79999_iter.pth
fi
[[ ${1:-} == --weights-only ]] && { echo "Weights done."; exit 0; }

# ---- MuseTalk source, pinned to engine/REVISION (a GitHub snapshot; resumable, unlike a clone over a slow link)
REVISION=$(cat engine/REVISION)
if [[ ! -f engine/MuseTalk/.revision-$REVISION ]]; then
    curl -fL --retry 5 -C - -o engine/musetalk.tar.gz "https://codeload.github.com/TMElyralab/MuseTalk/tar.gz/$REVISION"
    rm -rf engine/MuseTalk && mkdir -p engine/MuseTalk
    tar xf engine/musetalk.tar.gz --strip-components=1 -C engine/MuseTalk
    touch engine/MuseTalk/.revision-$REVISION
fi
ln -sfn ../../models engine/MuseTalk/models          # MuseTalk reads ./models/... relative to its own folder

# ---- Python 3.10 environment: PyTorch 2.0.1 + CUDA 11.8 and OpenMMLab, the versions MuseTalk is tested with
[[ -x .venv/bin/python ]] || uv venv --python 3.10 .venv
# a torch wheel fetched beforehand into run/wheels (curl -C - resumes where uv cannot) is used instead of downloading
for w in run/wheels/torch-2.0.1+cu118-*.whl; do if [[ -s $w ]]; then uv pip install --python .venv/bin/python "$w"; fi; done
uv pip install --python .venv/bin/python torch==2.0.1 torchvision==0.15.2 torchaudio==2.0.2 \
    --index-url https://download.pytorch.org/whl/cu118
uv pip install --python .venv/bin/python -r requirements.txt
uv pip install --python .venv/bin/python "mmcv==2.0.1" \
    -f https://download.openmmlab.com/mmcv/dist/cu118/torch2.0/index.html
# mmpose needs chumpy, an old sdist whose setup.py imports pip: build it in the environment, not in isolation
uv pip install --python .venv/bin/python pip "setuptools<70" wheel
uv pip install --python .venv/bin/python --no-build-isolation "chumpy==0.70"
uv pip install --python .venv/bin/python "mmdet==3.1.0" "mmpose==1.1.0" "mmengine>=0.8,<0.11"
if [[ ! -s models/face-parse-bisent/79999_iter.pth ]]; then
    .venv/bin/gdown 154JgKpzCPW82qINcVieuPH3fZ2e0P812 -O models/face-parse-bisent/79999_iter.pth
fi
# face restoration for scripts/enhance_video.py: GFPGAN 1.4 and its face detector and parser (about 540 MB)
fetch https://github.com/TencentARC/GFPGAN/releases/download/v1.3.0/GFPGANv1.4.pth gfpgan/weights/GFPGANv1.4.pth
fetch https://github.com/xinntao/facexlib/releases/download/v0.1.0/detection_Resnet50_Final.pth \
    gfpgan/weights/detection_Resnet50_Final.pth
fetch https://github.com/xinntao/facexlib/releases/download/v0.2.2/parsing_parsenet.pth gfpgan/weights/parsing_parsenet.pth
uv pip install --python .venv/bin/python addict lmdb "scikit-image<0.23" yapf filterpy
# basicsr's metadata pulls in tb-nightly and a build of its own; nothing here needs them
uv pip install --python .venv/bin/python --no-deps --no-build-isolation basicsr==1.4.2 facexlib==0.3.0 gfpgan==1.3.8
( cd models && find . -type f ! -name '*.part' -print0 | sort -z | xargs -0 sha256sum ) > run/models.sha256
echo "Setup complete. Start with $PWD/start.sh"
